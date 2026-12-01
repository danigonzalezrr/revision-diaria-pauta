"""Pruebas de resistencia: se inyecta una falla en una copia de los datos y se exige que el sistema
la nombre con una alerta (o que avise que no pudo correr). Cada caso es un problema real de operación:
export duplicado, día faltante, columna renombrada, fuente nueva en GA4, campaña pausada, UTM rota, etc.

Regla: ante una falla, el sistema nunca debe (a) caerse en silencio ni (b) entregar cifras erróneas sin avisar.
"""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
import yaml

import revisar

BASE = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((BASE / "config" / "raiz_capilar.yaml").read_text(encoding="utf-8"))
G, M, A = "google_ads_diario.csv", "meta_ads_diario.csv", "ga4_compras_por_fuente.csv"
GASTO_REAL, VENTAS_REAL = 6_510_864, 127


def preparar(tmp_path, cambios=None, config=None):
    """Copia los datos del caso a una carpeta temporal, aplica cambios {archivo: función(df) -> df} y devuelve la config."""
    carpeta = tmp_path / "datos"
    shutil.copytree(BASE / "datos" / "raiz_capilar", carpeta)
    for nombre, f in (cambios or {}).items():
        df = f(pd.read_csv(carpeta / nombre))
        df.to_csv(carpeta / nombre, index=False)
    cfg = yaml.safe_load(yaml.safe_dump(CFG))
    cfg["carpeta_datos"] = str(carpeta)
    if config:
        config(cfg)
    return cfg


def correr(tmp_path, cambios=None, config=None, hoy=None):
    r = revisar.ejecutar(preparar(tmp_path, cambios, config), hoy=hoy, historial=False)
    return r, {a["id"]: a for a in r["alertas"]}


def con(ids, prefijo, nivel=None):
    hallados = [a for k, a in ids.items() if k.startswith(prefijo)]
    assert hallados, f"Falta una alerta que empiece con '{prefijo}'. Alertas: {sorted(ids)}"
    if nivel:
        assert hallados[0]["nivel"] in (nivel if isinstance(nivel, tuple) else (nivel,)), hallados[0]
    return hallados[0]


# ---------- Problemas del export ----------
def test_filas_repetidas_se_eliminan_y_se_avisa(tmp_path):
    r, ids = correr(tmp_path, {M: lambda df: pd.concat([df, df[df.fecha >= "2026-11-18"]])})
    con(ids, "calidad_filas_repetidas_eliminadas", "alta")
    assert r["metricas"]["pacing"]["total"]["gastado"] == GASTO_REAL   # las cifras no se inflan


def test_filas_en_conflicto_es_critico(tmp_path):
    def f(df):
        x = df[df.fecha == "2026-11-18"].copy(); x["importe_gastado_clp"] += 1000
        return pd.concat([df, x])
    _, ids = correr(tmp_path, {M: f})
    con(ids, "calidad_filas_en_conflicto", "critica")


def test_dia_faltante_en_medio(tmp_path):
    _, ids = correr(tmp_path, {A: lambda df: df[df.fecha != "2026-11-15"]})
    a = con(ids, "calidad_dias_faltantes", "alta")
    assert "15/11" in a["detalle"]


def test_un_archivo_llega_atrasado(tmp_path):
    r, ids = correr(tmp_path, {A: lambda df: df[df.fecha != "2026-11-20"]})
    a = con(ids, "calidad_archivo_atrasado", "alta")
    assert A in a["detalle"] and r["metricas"]["fecha_corte"] == "2026-11-19"


def test_datos_atrasados_respecto_de_hoy(tmp_path):
    _, ids = correr(tmp_path, hoy="2026-11-25")
    a = con(ids, "calidad_datos_atrasados", "critica")
    assert "4 días" in a["detalle"]
    from revision.salidas import slack
    r, _ = correr(tmp_path / "c", hoy="2026-11-25")
    titulo = slack(r["config"], r["metricas"], r["alertas"])["blocks"][0]["text"]["text"]
    assert "25/11/2026" in titulo   # el mensaje lleva la fecha real de la revisión, no la del último dato
    from revision.salidas import _todos_los_bloques
    grandes = [b["text"]["text"] for b in _todos_los_bloques(slack(r["config"], r["metricas"], r["alertas"])) if b["type"] == "header"]
    assert "Todos" not in grandes   # "todos" es el archivo por defecto, no un dato: no va como cifra destacada
    _, ids = correr(tmp_path / "b", hoy="2026-11-21")
    assert not [k for k in ids if k.startswith("calidad_datos_atrasados")]   # al día: sin alerta


def test_fechas_en_otro_formato_se_convierten(tmp_path):
    def f(df):
        df["fecha"] = pd.to_datetime(df.fecha).dt.strftime("%d/%m/%Y"); return df
    r, ids = correr(tmp_path, {M: f})
    con(ids, "calidad_formato_de_fecha_distinto")
    assert r["metricas"]["pacing"]["total"]["gastado"] == GASTO_REAL


def test_valores_no_numericos(tmp_path):
    def f(df):
        df["costo_clp"] = df["costo_clp"].astype(object); df.loc[df.index[:3], "costo_clp"] = "N/A"; return df
    _, ids = correr(tmp_path, {G: f})
    con(ids, "calidad_numeros_invalidos", "alta")


# ---------- La revisión no puede correr: avisa, no calla ----------
@pytest.mark.parametrize("romper", ["columna", "archivo", "vacio"])
def test_si_no_puede_correr_avisa_por_slack(tmp_path, romper):
    cfg = preparar(tmp_path)
    carpeta = Path(cfg["carpeta_datos"])
    if romper == "columna":
        pd.read_csv(carpeta / G).rename(columns={"costo_clp": "cost"}).to_csv(carpeta / G, index=False)
    elif romper == "archivo":
        (carpeta / M).unlink()
    else:
        pd.read_csv(carpeta / A).head(0).to_csv(carpeta / A, index=False)
    ruta = tmp_path / "cfg.yaml"
    ruta.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    codigo = revisar.main(["--config", str(ruta), "--salida", str(tmp_path / "out"), "--silencioso", "--hoy", "2026-11-21"])
    assert codigo == 2
    aviso = json.loads((tmp_path / "out" / "_no_corrio" / "slack.json").read_text(encoding="utf-8"))
    assert "NO se pudo completar" in aviso["text"]


# ---------- Cambios en la cuenta ----------
def test_fuente_de_pago_nueva_en_ga4(tmp_path):
    def f(df):
        x = df[df.fuente_medio == "facebook / paid"].copy(); x["fuente_medio"] = "instagram / paid"; x["compras"] = 1
        return pd.concat([df, x])
    r, ids = correr(tmp_path, {A: f})
    a = con(ids, "calidad_fuente_de_pago_sin_clasificar", "alta")
    assert "instagram / paid" in a["detalle"]
    # El aviso de datos, arriba del mensaje de Slack, nombra la fuente: es lo primero que se lee
    from revision.salidas import slack, slack_texto
    arriba = slack_texto(slack(r["config"], r["metricas"], r["alertas"], r["novedades"])).split("Qué hay que hacer")[0]
    assert "instagram / paid" in arriba


def test_fuente_configurada_que_ga4_no_trae(tmp_path):
    _, ids = correr(tmp_path, config=lambda c: c["fuentes_pagadas"].update(meta=["meta / paid"]))
    con(ids, "calidad_fuente_configurada_ausente", "critica")


def test_campana_pausada(tmp_path):
    def f(df):
        df.loc[(df["campaña"] == "Retargeting | 7 días") & (df.fecha >= "2026-11-19"), ["importe_gastado_clp", "impresiones", "alcance", "clics_enlace", "compras", "valor_compras_clp"]] = 0
        return df
    _, ids = correr(tmp_path, {M: f})
    a = con(ids, "sin_gasto_Retargeting", "alta")
    assert "19/11" in a["titulo"]


def test_campana_que_desaparece_del_export(tmp_path):
    _, ids = correr(tmp_path, {G: lambda df: df[~((df["campaña"] == "Search | Marca") & (df.fecha >= "2026-11-18"))]})
    con(ids, "calidad_deja_de_aparecer", "alta")


def test_caida_de_gasto(tmp_path):
    def f(df):
        m = (df["campaña"] == "Search | Genéricas") & (df.fecha >= "2026-11-17")
        df["costo_clp"] = df["costo_clp"].astype(float); df.loc[m, "costo_clp"] = (df.loc[m, "costo_clp"] * 0.3).round()
        return df
    _, ids = correr(tmp_path, {G: f})
    con(ids, "caida_gasto_Search | Genéricas")


def test_campana_nueva(tmp_path):
    def f(df):
        x = df[(df["campaña"] == "Search | Marca") & (df.fecha >= "2026-11-18")].copy(); x["campaña"] = "Search | Competidores"
        return pd.concat([df, x])
    _, ids = correr(tmp_path, {G: f})
    a = con(ids, "calidad_aparece_a_mitad_de_periodo")
    assert "Search | Competidores" in a["detalle"]
    assert not [k for k in ids if k.startswith("calidad_dias_faltantes")]   # no se confunde con días faltantes


def test_cambio_registrado_no_alerta(tmp_path):
    """Una pausa anotada en la configuración se informa, pero no como alerta."""
    def f(df):
        df.loc[(df["campaña"] == "Retargeting | 7 días") & (df.fecha >= "2026-11-19"), ["importe_gastado_clp", "impresiones", "alcance", "clics_enlace", "compras", "valor_compras_clp"]] = 0
        return df
    reg = lambda c: c.update(cambios_registrados=[{"campana": "Retargeting | 7 días", "desde": "2026-11-19", "nota": "Pausa acordada con el cliente"}])
    _, ids = correr(tmp_path, {M: f}, reg)
    a = con(ids, "sin_gasto_Retargeting", "info")
    assert "Pausa acordada" in a["detalle"]


def test_presupuesto_ya_sobrepasado(tmp_path):
    _, ids = correr(tmp_path, config=lambda c: c["presupuesto"].update(total=6_000_000))
    assert ids["pacing"]["nivel"] == "critica" and "ya se sobrepasó" in ids["pacing"]["titulo"]


def test_subejecucion(tmp_path):
    _, ids = correr(tmp_path, config=lambda c: (c["presupuesto"].update(total=14_000_000), c["presupuesto"]["plataformas"].update(google=7_700_000, meta=6_300_000)))
    assert "menos que el plan" in ids["pacing"]["titulo"]


# ---------- Medición ----------
def test_utm_rota(tmp_path):
    def f(df):
        df.loc[(df.fuente_medio == "facebook / paid") & (df.fecha == "2026-11-20"), "sesiones"] = 40; return df
    _, ids = correr(tmp_path, {A: f})
    con(ids, "medicion_meta", "critica")


def test_evento_de_compra_caido(tmp_path):
    def f(df):
        df.loc[df.fecha >= "2026-11-19", ["compras", "ingresos_clp"]] = 0; return df
    _, ids = correr(tmp_path, {A: f})
    con(ids, "sin_compras_ga4", "critica")


def test_plataforma_cuenta_doble(tmp_path):
    def f(df):
        df.loc[df.fecha >= "2026-11-14", "conversiones_compra"] *= 2; return df
    _, ids = correr(tmp_path, {G: f})
    con(ids, "cuadre_google")


# ---------- Lectura por campaña: el total de la plataforma no decide solo ----------
ADV = "Advantage+ | Shopping"


def test_subida_sin_ventas_propias_sigue_siendo_critica(tmp_path):
    """Si la campaña que subió su gasto NO vende más por sí sola, la recomendación sigue siendo volver al nivel previo."""
    def f(df):
        sel = (df["campaña"] == ADV) & (df.fecha >= "2026-11-12")
        df.loc[sel, "compras"] = [1, 0, 1, 0, 1, 0, 1, 1, 1]   # mismo ritmo que antes del alza
        return df
    _, ids = correr(tmp_path, {M: f})
    a = ids[f"cambio_nivel_{ADV}"]
    assert a["nivel"] == "critica" and "sin más ventas" in a["titulo"] and a["accion"].startswith("Volver")
    assert "cuadre_meta" not in ids   # sin el conteo doble, Meta cuadra con GA4


def test_sin_conteo_doble_la_campana_que_vende_no_se_recorta(tmp_path):
    """Con las compras de Advantage+ contadas una sola vez, Meta cuadra y la lectura es la misma: sus ventas propias subieron."""
    def f(df):
        sel = (df["campaña"] == ADV) & (df.fecha >= "2026-11-12")
        df.loc[sel, "compras"] = df.loc[sel, "compras"] / 2
        return df
    _, ids = correr(tmp_path, {M: f})
    a = ids[f"cambio_nivel_{ADV}"]
    assert "cuadre_meta" not in ids
    assert a["nivel"] == "alta" and a["accion"].startswith("No recortar")
    assert a["cifras"]["ga4_minimo_campana"] == 18 and a["cifras"]["campana_que_cae"] == "Prospección | Broad"


def test_exceso_sin_patron_de_conteo_doble_no_se_inventa(tmp_path):
    """Si las cifras no son todas pares, se nombra la campaña donde está el exceso pero no se afirma el conteo doble."""
    def f(df):
        df.loc[(df["campaña"] == ADV) & (df.fecha == "2026-11-13"), "compras"] = 3
        return df
    _, ids = correr(tmp_path, {M: f})
    q = con(ids, "cuadre_meta", "critica")
    assert q["cifras"]["campana_foco"] == ADV and q["cifras"]["foco_doble_conteo"] is False
    assert "dos veces" not in q["detalle"] and "dos veces" not in q["accion"]


# ---------- Sin falsos positivos y novedades ----------
def test_datos_limpios_no_generan_alertas_de_datos_graves():
    r = revisar.ejecutar(str(BASE / "config" / "raiz_capilar.yaml"), hoy="2026-11-21")
    graves = [a for a in r["alertas"] if a["id"].startswith("calidad_") and a["nivel"] in ("critica", "alta")]
    assert not graves, graves
    assert r["metricas"]["pacing"]["total"]["gastado"] == GASTO_REAL and r["metricas"]["ventas"]["ventas_ga4"] == VENTAS_REAL


def test_novedades_y_antiguedad():
    """Con corte al 12/11: el salto de Advantage+ y el descuadre de Meta son nuevos ese día; el alza de PMax ya llevaba días."""
    r = revisar.ejecutar(str(BASE / "config" / "raiz_capilar.yaml"), "2026-11-12")
    por_id = {a["id"]: a for a in r["alertas"]}
    assert por_id["salto_Advantage+ | Shopping"]["dias_activa"] == 1
    assert por_id["cuadre_meta"]["dias_activa"] == 1
    assert por_id["cambio_nivel_PMax | Catálogo"]["dias_activa"] == 4   # salto el 09/11, mismo problema en dos etapas
    assert any("Advantage+" in t for t in r["novedades"]["nuevas"])


def test_mensaje_de_slack_respeta_limites():
    """Slack rechaza bloques de más de 3.000 caracteres y mensajes de más de 50 bloques."""
    from revision.salidas import slack
    r = revisar.ejecutar(str(BASE / "config" / "raiz_capilar.yaml"), hoy="2026-11-21")
    payload = slack(r["config"], r["metricas"], r["alertas"], r["novedades"])
    from revision.salidas import _texto_celda, _todos_los_bloques
    assert len(_todos_los_bloques(payload)) <= 50
    assert all(len(b["text"]["text"]) <= 3000 for b in _todos_los_bloques(payload) if b["type"] == "section" and "text" in b)
    tablas = [b for b in _todos_los_bloques(payload) if b["type"] == "table"]
    assert all(len(t["rows"]) <= 100 and all(len(fila) <= 20 for fila in t["rows"]) for t in tablas)
    assert sum(len(_texto_celda(c)) for t in tablas for fila in t["rows"] for c in fila) <= 10000
    # Slack responde 400 invalid_blocks con celdas vacías o null en column_settings (webhook real, 30/11/2026)
    assert all(e.get("text", "x").strip() for t in tablas for fila in t["rows"] for c in fila for s in c["elements"] for e in s["elements"])
    assert all(None not in t.get("column_settings", []) for t in tablas)
    assert all(len(b["text"]["text"]) <= 150 for b in _todos_los_bloques(payload) if b["type"] == "header")
