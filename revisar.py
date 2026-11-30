"""Revisión diaria de pauta (Google Ads + Meta Ads) contra GA4.

Uso:
    python revisar.py --config config/raiz_capilar.yaml --hoy 2026-11-21
    python revisar.py --config config/raiz_capilar.yaml --hasta 2026-11-09    # simula la revisión de un día pasado
    python revisar.py --config config/raiz_capilar.yaml --enviar               # envía a Slack (requiere SLACK_WEBHOOK_URL)

--hoy es la fecha en que se corre (por defecto, la fecha del sistema): sirve para avisar si los datos no llegan hasta ayer.
Salidas en salidas/<fecha de corte>/: revision.json, revision.md, reporte.html, slack.json, slack.txt y slack_preview.html
Códigos de salida: 0 sin alertas críticas, 1 con alertas críticas, 2 la revisión NO pudo correr (también se avisa por Slack).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

import pandas as pd
import yaml

from revision.analisis import metricas, reglas, series
from revision.datos import ErrorDatos, cargar, controles_calidad
from revision.reporte import reporte_html
from revision.salidas import a_json, enviar_slack, markdown, slack, slack_error, slack_html, slack_texto

BASE = Path(__file__).resolve().parent
DIAS_HISTORIAL = 7
# Alertas que dependen de reportes sin fecha o de la fecha de ejecución: no se pueden comparar con días anteriores
SIN_HISTORIAL = ("terminos_", "marca_en_pmax", "calidad_reportes_no_cuadran", "calidad_reporte_sin_fecha", "calidad_datos_atrasados",
                 "calidad_archivo_atrasado", "calidad_campana_desconocida")


def _clave(id_: str) -> str:
    """Un salto de gasto reciente y el cambio de nivel posterior son la misma alerta en dos etapas."""
    for pref in ("salto_", "cambio_nivel_"):
        if id_.startswith(pref):
            return "gasto_sube_" + id_[len(pref):]
    return id_


def _correr(config: dict, hasta: str | None, hoy: str | None) -> dict:
    datos = cargar(config, BASE, hasta, hoy)
    calidad = controles_calidad(datos, config)
    s = series(datos, config)
    m = metricas(datos, config, s)
    # Fecha en que se hace la revisión: la real si se conoce; si no, el día siguiente al último con datos
    m["fecha_revision"] = str(pd.Timestamp(hoy).date()) if hoy else str((datos.fecha_corte + pd.Timedelta(days=1)).date())
    alertas = reglas(datos, config, s, m, calidad)
    return {"config": config, "datos": datos, "series": s, "metricas": m, "alertas": alertas}


def ejecutar(ruta_config, hasta: str | None = None, hoy: str | None = None, historial: bool = True) -> dict:
    """ruta_config: ruta al YAML o un dict ya cargado."""
    config = ruta_config if isinstance(ruta_config, dict) else yaml.safe_load(Path(ruta_config).read_text(encoding="utf-8"))
    r = _correr(config, hasta, hoy)
    r["novedades"] = {"nuevas": [], "resueltas": [], "comparado_con": None}
    if not historial:
        return r
    # Historial: se vuelve a correr la revisión con corte en cada uno de los días previos (el motor es determinista),
    # para saber qué alertas son nuevas hoy, hace cuántos días está activa cada una y cuáles se resolvieron.
    corte = r["datos"].fecha_corte
    inicio = pd.Timestamp(config["periodo"]["inicio"])
    previos = []
    for i in range(1, DIAS_HISTORIAL + 1):
        dia = corte - pd.Timedelta(days=i)
        if dia < inicio:
            break
        try:
            previos.append({_clave(a["id"]): a for a in _correr(config, str(dia.date()), None)["alertas"]})
        except ErrorDatos:
            break
    if not previos:
        return r
    for a in r["alertas"]:
        if a["id"].startswith(SIN_HISTORIAL):
            a["dias_activa"] = None
            continue
        n = 1
        for prev in previos:
            if _clave(a["id"]) in prev:
                n += 1
            else:
                break
        a["dias_activa"] = n
        a["mas_de"] = n > len(previos)
        if n == 1 and a["nivel"] != "info":
            r["novedades"]["nuevas"].append(a["titulo"])
    hoy_ids = {_clave(a["id"]) for a in r["alertas"]}
    r["novedades"]["resueltas"] = [a["titulo"] for k, a in previos[0].items()
                                   if k not in hoy_ids and not a["id"].startswith(SIN_HISTORIAL) and a["nivel"] != "info"]
    r["novedades"]["comparado_con"] = str((corte - pd.Timedelta(days=1)).date())
    return r


def _fallo(carpeta_salida: Path, cliente: str, motivo: str, enviar: bool, silencioso: bool) -> int:
    """La revisión no pudo correr: se deja constancia y se avisa por Slack. El silencio nunca significa 'todo bien'."""
    payload = slack_error(cliente, motivo)
    carpeta = carpeta_salida / "_no_corrio"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "slack.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (carpeta / "slack.txt").write_text(slack_texto(payload), encoding="utf-8")
    if not silencioso:
        print(slack_texto(payload), file=sys.stderr)
    if enviar and os.environ.get("SLACK_WEBHOOK_URL"):
        try:
            enviar_slack(payload, os.environ["SLACK_WEBHOOK_URL"])
        except Exception as e:  # si Slack tampoco responde, el código de salida 2 hace fallar el flujo programado
            print(f"No se pudo avisar por Slack: {e}", file=sys.stderr)
    return 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--hasta", help="Fecha de corte AAAA-MM-DD para simular un día pasado (por defecto, el último día con datos)")
    ap.add_argument("--hoy", help="Fecha en que se corre la revisión AAAA-MM-DD (por defecto, la fecha del sistema)")
    ap.add_argument("--salida", default=str(BASE / "salidas"))
    ap.add_argument("--enviar", action="store_true", help="Enviar a Slack usando la variable SLACK_WEBHOOK_URL")
    ap.add_argument("--silencioso", action="store_true")
    args = ap.parse_args(argv)
    salida = Path(args.salida)
    cliente = Path(args.config).stem
    try:
        config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
        cliente = config.get("cliente", cliente)
        hoy = None if args.hasta else (args.hoy or str(dt.date.today()))
        r = ejecutar(config, args.hasta, hoy)
    except ErrorDatos as e:
        return _fallo(salida, cliente, str(e), args.enviar, args.silencioso)
    except Exception as e:  # error no previsto: se avisa igual, con el detalle técnico para quien mantiene el sistema
        detalle = f"Error no previsto ({type(e).__name__}: {e}). Última línea: {traceback.format_exc().strip().splitlines()[-3].strip()}"
        return _fallo(salida, cliente, detalle, args.enviar, args.silencioso)

    m, alertas, nov = r["metricas"], r["alertas"], r["novedades"]
    carpeta = salida / m["fecha_corte"]
    carpeta.mkdir(parents=True, exist_ok=True)
    payload = slack(config, m, alertas, nov, url_reporte=os.environ.get("REPORTE_URL"))
    (carpeta / "revision.json").write_text(a_json(config, m, alertas, nov), encoding="utf-8")
    (carpeta / "revision.md").write_text(markdown(config, m, alertas, nov), encoding="utf-8")
    (carpeta / "reporte.html").write_text(reporte_html(config, m, alertas, nov, r["series"]), encoding="utf-8")
    (carpeta / "slack.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (carpeta / "slack.txt").write_text(slack_texto(payload), encoding="utf-8")
    (carpeta / "slack_preview.html").write_text(slack_html(payload), encoding="utf-8")
    if not args.silencioso:
        print(slack_texto(payload))
        print(f"Archivos en {carpeta}")
    if args.enviar:
        url = os.environ.get("SLACK_WEBHOOK_URL")
        if not url:
            print("Falta SLACK_WEBHOOK_URL; no se envió nada.", file=sys.stderr)
            return 2
        try:
            print("Slack respondió", enviar_slack(payload, url))
        except Exception as e:
            print(f"No se pudo enviar a Slack: {e}", file=sys.stderr)
            return 2
    return 1 if any(a["nivel"] == "critica" for a in alertas) else 0


if __name__ == "__main__":
    sys.exit(main())
