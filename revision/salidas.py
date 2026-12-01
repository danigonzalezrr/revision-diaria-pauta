"""Salidas: JSON (para otros sistemas o un LLM), reporte Markdown y mensaje de Slack (Block Kit)."""
from __future__ import annotations

import json
import math
import urllib.request

import pandas as pd

from .analisis import _clp, _num, _pct

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
ICONO = {"critica": ":red_circle:", "alta": ":large_orange_circle:", "media": ":large_yellow_circle:", "info": ":large_blue_circle:"}
NOMBRE = {"critica": "Crítica", "alta": "Alta", "media": "Media", "info": "Info"}
# Barra lateral de cada tarjeta de Slack, con la paleta del reporte visual (revision/reporte.py, MARCA)
COLOR_SLACK = {"resumen": "#CCFF3D", "critica": "#E5401C", "alta": "#F2A600", "media": "#B5B5AF", "neutro": "#DCDBD5"}


def _fecha_larga(ts):
    ts = pd.Timestamp(ts)
    return f"{DIAS[ts.weekday()]} {ts.strftime('%d/%m/%Y')}"


def _limpio(o):
    if isinstance(o, dict):
        return {k: _limpio(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_limpio(v) for v in o]
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    if isinstance(o, float) and (math.isinf(o) or math.isnan(o)):
        return None
    if hasattr(o, "item"):
        return o.item()
    return o


def _edad(a) -> str:
    """Texto corto con la antigüedad de la alerta: nueva hoy, día N o más de N días."""
    n = a.get("dias_activa")
    if n is None:
        return ""
    if n == 1:
        return " (nueva hoy)"
    return f" (hace más de {n - 1} días)" if a.get("mas_de") else f" (día {n})"


def _orden(alertas):
    """Dentro de cada nivel, primero los problemas de datos: condicionan cómo leer todo lo demás."""
    from .analisis import NIVELES
    return sorted(alertas, key=lambda a: (NIVELES[a["nivel"]], 0 if a["id"].startswith("calidad_") else 1))


def a_json(config, m, alertas, novedades=None) -> str:
    return json.dumps(_limpio({"cliente": config["cliente"], "metricas": m, "novedades": novedades or {}, "alertas": alertas}), ensure_ascii=False, indent=2)


def rango_presupuesto(pr) -> tuple[float, float]:
    """Mínimo y máximo de los escenarios que respetan el presupuesto (el orden depende de los datos)."""
    v = [pr[k]["ventas"] for k in ("presupuesto_cpa_7d", "presupuesto_cpa_mes", "presupuesto_cpa_inicio")]
    return min(v), max(v)


def resumen(config, m) -> list[str]:
    p, vm = m["pacing"]["total"], m["ventas"]
    pr = vm["proyecciones"]
    rango = rango_presupuesto(pr)
    return [
        f"Ventas pagadas (GA4): {_num(vm['ventas_ga4'], 0)} de {vm['objetivo']} (esperado a hoy: {_num(vm['esperadas_a_hoy'], 0)})",
        f"Gasto: {_clp(p['gastado'])} de {_clp(p['presupuesto'])} ({_pct(p['pct_presupuesto'])} del presupuesto con {_pct(m['dias_transcurridos'] / m['dias_mes'])} del mes)",
        f"Costo por venta GA4: {_clp(vm['cpa_7d'])} últimos 7 días, {_clp(vm['cpa_mes'])} en el mes (objetivo {_clp(vm['cpa_objetivo'])})",
        f"Cierre respetando presupuesto: {_num(rango[0], 0)} a {_num(rango[1], 0)} ventas. Sin tocar nada: {_num(pr['sin_tocar']['ventas'], 0)} ventas y {_clp(pr['sin_tocar']['gasto'])} de gasto",
    ]


def _texto_novedades(nov) -> list[str]:
    if not nov or not nov.get("comparado_con"):
        return []
    ayer = pd.Timestamp(nov["comparado_con"]).strftime("%d/%m")
    out = []
    if nov["nuevas"]:
        out.append(f"Nuevas desde la revisión con datos al {ayer} ({len(nov['nuevas'])}): " + "; ".join(nov["nuevas"]))
    if nov["resueltas"]:
        out.append(f"Resueltas desde entonces ({len(nov['resueltas'])}): " + "; ".join(nov["resueltas"]))
    if not out:
        out.append(f"Sin alertas nuevas ni resueltas desde la revisión con datos al {ayer}.")
    return out


def markdown(config, m, alertas, novedades=None) -> str:
    alertas = _orden(alertas)
    corte = pd.Timestamp(m["fecha_corte"])
    hoy = pd.Timestamp(m.get("fecha_revision") or corte + pd.Timedelta(days=1))
    out = [f"# Revisión diaria {config['cliente']}", "",
           f"Revisión del {_fecha_larga(hoy)} con datos al {corte.strftime('%d/%m/%Y')} (día {m['dias_transcurridos']} de {m['dias_mes']}). Fuente oficial de ventas: GA4.", "",
           "## Resumen", ""] + [f"- {x}" for x in resumen(config, m)]
    nov = _texto_novedades(novedades)
    if nov:
        out += ["", "## Qué cambió desde la revisión anterior", ""] + [f"- {x}" for x in nov]
    out += ["", "## Pacing por plataforma", "",
            "| Alcance | Presupuesto | Gastado | % presupuesto | Esperado a hoy | Desvío | Ritmo 7 días | Se agota | Cierre sin tocar | Diario permitido |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for k, x in m["pacing"].items():
        agota = pd.Timestamp(x["fecha_agota"]).strftime("%d/%m") if x["fecha_agota"] is not None else "no"
        out.append(f"| {k.capitalize()} | {_clp(x['presupuesto'])} | {_clp(x['gastado'])} | {_pct(x['pct_presupuesto'])} | {_clp(x['esperado'])} | {'+' if x['desvio'] > 0 else ''}{_pct(x['desvio'])} | {_clp(x['ritmo_diario_7d'])} | {agota} | {_clp(x['proyeccion_cierre_sin_tocar'])} | {_clp(x['diario_permitido'])} |")
    r = m["reparto_evento"]
    if r and m["pacing"]["total"]["restante"] > 0:
        if r.get("diario_previo") is not None and r["dias_previos"]:
            out += ["", f"Reparto del restante ({_clp(m['pacing']['total']['restante'])}) con {r['evento']}, según las ventas del mismo evento del año anterior: {_clp(r['diario_previo'])}/día en los {r['dias_previos']} días previos "
                    f"({_clp(r['total_previo'])}) y {_clp(r['diario_evento'])}/día en los {r['dias_evento']} días del evento ({_clp(r['total_evento'])})."]
        elif r["dias_previos"]:
            out += ["", f"{r['evento']} cae en {r['dias_evento']} de los días que quedan. No se propone un reparto del restante entre los días previos y el evento: falta el año anterior (ver la alerta)."]
    out += ["", "## Proyección de ventas al cierre (GA4)", "", "| Escenario | Gasto al cierre | Ventas | Supuesto |", "|---|---|---|---|"]
    nombres = {"sin_tocar": "Sin tocar nada", "presupuesto_cpa_7d": "Presupuesto, CPA últimos 7 días", "presupuesto_cpa_mes": "Presupuesto, CPA del mes", "presupuesto_cpa_inicio": "Presupuesto, CPA primeros 7 días"}
    for k, x in m["ventas"]["proyecciones"].items():
        out.append(f"| {nombres[k]} | {_clp(x['gasto'])} | {_num(x['ventas'], 0)} | {x['supuesto']} |")
    out += ["", f"## Alertas ({len(alertas)})", ""]
    for a in alertas:
        out += [f"### [{NOMBRE[a['nivel']]}] {a['titulo']}{_edad(a)}", "", a["detalle"], "", f"**Acción:** {a['accion']}", "", f"_Archivo: {a['archivo']}_", ""]
    return "\n".join(out)


def _kpis(m) -> list[tuple[str, str, str]]:
    """Los mismos cuatro indicadores del resumen y del reporte visual, como cuadrícula de Slack."""
    p, vm = m["pacing"]["total"], m["ventas"]
    pr = vm["proyecciones"]
    rango = rango_presupuesto(pr)
    return [  # (cifra, etiqueta, apoyo): la cifra primero, como en las tarjetas del reporte
        (f"{_num(vm['ventas_ga4'], 0)} de {vm['objetivo']}", "Ventas pagadas (GA4)", f"Esperadas a hoy: {_num(vm['esperadas_a_hoy'], 0)}"),
        (_pct(p['pct_presupuesto']), "Gasto del mes", f"{_clp(p['gastado'])} de {_clp(p['presupuesto'])}, con {_pct(m['dias_transcurridos'] / m['dias_mes'])} del mes"),
        (_clp(vm['cpa_7d']), "Costo por venta, últimos 7 días", f"Objetivo {_clp(vm['cpa_objetivo'])}; mes {_clp(vm['cpa_mes'])}"),
        (f"{_num(rango[0], 0)} a {_num(rango[1], 0)}", "Ventas al cierre, respetando presupuesto", f"Sin cambios: {_num(pr['sin_tocar']['ventas'], 0)} ventas y {_clp(pr['sin_tocar']['gasto'])}"),
    ]


def _tabla_kpis(m) -> dict:
    """Los cuatro indicadores en una grilla de 2x2: la tabla es lo único de Slack que dibuja un recuadro por dato."""
    def celda(cifra, etiqueta, apoyo):
        return {"type": "rich_text", "elements": [{"type": "rich_text_section", "elements": [
            {"type": "text", "text": f"{cifra}\n", "style": {"bold": True}},
            {"type": "text", "text": f"{etiqueta}\n"},
            {"type": "text", "text": apoyo, "style": {"italic": True}}]}]}
    k = [celda(*x) for x in _kpis(m)]
    return {"type": "table", "column_settings": [{"is_wrapped": True}, {"is_wrapped": True}], "rows": [k[:2], k[2:]]}


def _dato(a) -> str:
    """Dato corto de la alerta; vacío si solo repite el archivo (por ejemplo "todos" en los datos atrasados)."""
    corto = (a.get("corto") or "").strip()
    return "" if corto == a.get("archivo") else corto


def _rotulo(texto: str) -> dict:
    """Etiqueta de grupo chica y gris, como las del reporte visual (sin código: Slack lo pinta en rojo)."""
    return {"type": "context", "elements": [{"type": "mrkdwn", "text": f"*{texto.upper()}*"}]}


def _celda(texto: str, negrita=False, emoji=None) -> dict:
    """Celda de tabla. Slack rechaza (invalid_blocks) un texto vacío o de solo espacios: se usa "-"."""
    texto = texto.strip() or "-"
    elementos = [{"type": "emoji", "name": emoji}] if emoji else []
    elementos.append({"type": "text", "text": f" {texto}" if emoji else texto, **({"style": {"bold": True}} if negrita else {})})
    return {"type": "rich_text", "elements": [{"type": "rich_text_section", "elements": elementos}]}


def _tabla_alertas(alertas) -> dict:
    """Alertas de un mismo nivel en una tabla de Slack: alerta, dato clave y desde cuándo (el nivel lo dice el rótulo)."""
    filas = [[_celda(t, negrita=True) for t in ("Alerta", "Dato", "Desde")]]
    for a in alertas:
        filas.append([_celda(a["titulo"], emoji=ICONO[a["nivel"]].strip(":")), _celda(_dato(a)), _celda(_edad(a).strip(" ()"))])
    # Slack rechaza null en column_settings aunque su documentación lo admite (probado con el webhook real el 30/11/2026)
    return {"type": "table", "column_settings": [{"is_wrapped": True}, {"is_wrapped": True}, {"align": "left"}], "rows": filas}


def slack(config, m, alertas, novedades=None, max_alertas=12, url_reporte=None) -> dict:
    alertas = _orden(alertas)
    corte = pd.Timestamp(m["fecha_corte"])
    hoy = pd.Timestamp(m.get("fecha_revision") or corte + pd.Timedelta(days=1))
    criticas = sum(a["nivel"] == "critica" for a in alertas)
    altas = sum(a["nivel"] == "alta" for a in alertas)
    estado = ":rotating_light:" if criticas else (":warning:" if altas else ":white_check_mark:")
    titulo = f"{config['cliente']}: revisión diaria del {_fecha_larga(hoy)}"
    bloques = [
        {"type": "header", "text": {"type": "plain_text", "text": titulo[:150]}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Datos al {corte.strftime('%d/%m')} (día {m['dias_transcurridos']} de {m['dias_mes']}). Ventas según GA4. *{criticas} críticas, {altas} altas.*"}]},
    ]
    # Cada grupo va como tarjeta con la barra lateral en el color del reporte (lo único que Slack deja pintar)
    tarjetas = []
    resumen_b = []
    datos_malos = [a for a in alertas if a["id"].startswith("calidad_") and a["nivel"] in ("critica", "alta")]
    if datos_malos:
        resumen_b.append({"type": "section", "text": {"type": "mrkdwn", "text": ":warning: *Antes de leer las cifras: hay problemas en los datos de hoy* (" + "; ".join(a["titulo"].replace("Datos: ", "") + (f": {_dato(a)}" if _dato(a) else "") for a in datos_malos) + "). El detalle está en las alertas."}})
    resumen_b.append(_tabla_kpis(m))
    nov = _texto_novedades(novedades)
    if nov:
        resumen_b.append({"type": "context", "elements": [{"type": "mrkdwn", "text": ("\n".join(f":new: {x}" if x.startswith("Nuevas") else (f":white_check_mark: {x}" if x.startswith("Resueltas") else x) for x in nov))[:2990]}]})
    tarjetas.append((COLOR_SLACK["resumen"], resumen_b))
    # 04 / Alertas, con la misma composición del reporte visual: conteos, tarjetas para las críticas, grupos rotulados
    por_nivel = {n: [a for a in alertas if a["nivel"] == n] for n in ("critica", "alta", "media")}
    nuevas = sum(1 for a in alertas if a.get("dias_activa") == 1 and a["nivel"] != "info")
    chips = [f"{ICONO[n]} *{len(por_nivel[n])}* {t}" for n, t in (("critica", "críticas"), ("alta", "altas"), ("media", "medias")) if por_nivel[n]]
    if nuevas:
        chips.append(f":new: *{nuevas}* {'nueva' if nuevas == 1 else 'nuevas'} hoy")
    criticas_l = por_nivel["critica"]
    otras = [a for a in alertas if a["nivel"] in ("alta", "media") and a["id"] != "proyeccion"]
    if chips:
        tarjetas.append((COLOR_SLACK["neutro"], [{"type": "section", "text": {"type": "mrkdwn", "text": "*Qué hay que hacer*\n" + "      ".join(chips)}}]
                         + ([_rotulo("Críticas: actuar hoy")] if criticas_l else [])))
    for a in criticas_l:
        edad = _edad(a).strip(" ()")
        b = [{"type": "context", "elements": [{"type": "mrkdwn", "text": f"{ICONO['critica']} *CRÍTICA*" + (f"   {edad.upper()}" if edad else "")}]},
             {"type": "section", "text": {"type": "mrkdwn", "text": f"*{a['titulo']}*"[:2990]}}]
        dato = _dato(a)
        if dato:
            b.append({"type": "header", "text": {"type": "plain_text", "text": f"{dato[:1].upper()}{dato[1:]}"[:150]}})
        b.append({"type": "section", "text": {"type": "mrkdwn", "text": f">*Qué hacer:* {a['accion']}"[:2990]}})
        tarjetas.append((COLOR_SLACK["critica"], b))
    if not criticas_l and not otras:
        tarjetas.append((COLOR_SLACK["resumen"], [{"type": "section", "text": {"type": "mrkdwn", "text": ":white_check_mark: Sin alertas hoy. La revisión corrió completa."}}]))
    mostradas = otras[:max_alertas]
    altas_l = [a for a in mostradas if a["nivel"] == "alta"]
    medias_l = [a for a in mostradas if a["nivel"] == "media"]
    if altas_l:
        tarjetas.append((COLOR_SLACK["alta"], [_rotulo("Altas: resolver esta semana"), _tabla_alertas(altas_l)]))
    if medias_l:
        tarjetas.append((COLOR_SLACK["media"], [_rotulo("Medias: tener a la vista"), {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(
            f"{ICONO['media']} *{a['titulo']}*" + (f": {_dato(a)}" if _dato(a) else "") for a in medias_l)[:2990]}}]))
    resto = len(otras) - len(mostradas)
    pie = (f"{resto} {'alerta' if resto == 1 else 'alertas'} más en el reporte completo. " if resto > 0 else "") + "La acción de cada alerta, el detalle y los gráficos están en el reporte."
    cierre = [{"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "Ver detalle y cifras"}, "url": url_reporte}]}] if url_reporte else []
    tarjetas.append((COLOR_SLACK["neutro"], cierre + [{"type": "context", "elements": [{"type": "mrkdwn", "text": pie}]}]))
    texto = f"{estado} {titulo}: {criticas} alertas críticas y {altas} altas."
    return {"text": texto, "blocks": bloques, "attachments": [{"color": c, "blocks": b} for c, b in tarjetas]}


def _todos_los_bloques(payload: dict) -> list:
    """Bloques del mensaje en orden de lectura: los de arriba y después los de cada tarjeta."""
    return payload["blocks"] + [b for t in payload.get("attachments", []) for b in t["blocks"]]


def slack_error(cliente: str, motivo: str) -> dict:
    """Mensaje cuando la revisión no pudo correr."""
    titulo = f"{cliente}: la revisión diaria NO se pudo completar"
    return {"text": f":x: {titulo}", "blocks": [
        {"type": "header", "text": {"type": "plain_text", "text": titulo[:150]}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f":x: *Motivo:* {motivo[:2500]}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Qué significa:* hoy no hay cifras ni alertas. Que no lleguen alertas no quiere decir que todo esté bien.\n*Qué hacer:* corregir la carga de datos o la configuración y volver a correr la revisión."}},
    ]}


def _texto_celda(c: dict) -> str:
    """Texto de una celda de tabla; los emojis quedan como :nombre:, igual que en el resto del texto."""
    return "".join(f":{e['name']}:" if e["type"] == "emoji" else e.get("text", "")
                   for s in c["elements"] for e in s["elements"])


def slack_texto(payload: dict) -> str:
    """Vista en texto plano del mensaje, para revisar sin abrir Slack."""
    def plano(t):
        lineas = [ln[1:] if ln.startswith(">") else ln for ln in t.split("\n")]
        lineas = [ln[1:-1] if len(ln) > 1 and ln[0] == ln[-1] == "_" else ln for ln in lineas]  # cursiva de línea completa
        return "\n".join(lineas).replace("*", "").replace("`", "")
    out = []
    secuencia = payload["blocks"] + [b for t in payload.get("attachments", []) for b in [{"type": "divider"}] + t["blocks"]]
    for i, b in enumerate(secuencia):
        if b["type"] == "header":
            out.append(b["text"]["text"].upper() if i == 0 else b["text"]["text"])
        elif b["type"] == "section":
            out.append(plano(b["text"]["text"]))
        elif b["type"] == "table":
            celdas = [[_texto_celda(c) for c in fila] for fila in b["rows"]]
            if any("\n" in t for fila in celdas for t in fila):  # grilla de recuadros: uno por línea
                out.append("\n".join(t.replace("\n", "  ") for fila in celdas for t in fila))
            else:
                out.append("\n".join(" | ".join(fila) for fila in celdas))
        elif b["type"] == "actions":
            out.append(" ".join(f"[{e['text']['text']}]" for e in b["elements"]))
        elif b["type"] == "context":
            out.append("  " + plano(" ".join(e["text"] for e in b["elements"])))
        elif b["type"] == "divider":
            out.append("-" * 60)
        out.append("")
    return "\n".join(out)


def enviar_slack(payload: dict, webhook: str) -> int:
    req = urllib.request.Request(webhook, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status


def slack_html(payload: dict) -> str:
    """Vista previa aproximada del mensaje de Slack en HTML, para mostrarlo sin una cuenta de Slack."""
    import html
    import re
    emojis = {":red_circle:": "&#128308;", ":large_orange_circle:": "&#128992;", ":large_yellow_circle:": "&#128993;",
              ":large_blue_circle:": "&#128309;", ":rotating_light:": "&#128680;", ":warning:": "&#9888;&#65039;", ":white_check_mark:": "&#9989;", ":new:": "&#127381;", ":x:": "&#10060;"}

    def md(t):
        t = html.escape(t)
        for k, v in emojis.items():
            t = t.replace(k, v)
        t = re.sub(r"\*(.+?)\*", r"<b>\1</b>", t)
        t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
        t = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", t)
        lineas = t.split("\n")
        if lineas and all(ln.startswith("&gt;") for ln in lineas):
            return '<blockquote>' + "<br>".join(ln[4:] for ln in lineas) + '</blockquote>'
        return "<br>".join(lineas)
    def bloque(b):
        if b["type"] == "header":
            return f'<div class="h">{md(b["text"]["text"])}</div>'
        if b["type"] == "section":
            return f'<div class="s">{md(b["text"]["text"])}</div>'
        if b["type"] == "table":  # negrita y cursiva salen del estilo de cada texto, igual que en Slack
            def celda(c):
                out = ""
                for e in (e for s in c["elements"] for e in s["elements"]):
                    t = emojis.get(f":{e['name']}:", "") if e["type"] == "emoji" else html.escape(e.get("text", "")).replace("\n", "<br>")
                    st = e.get("style", {})
                    out += f"<b>{t}</b>" if st.get("bold") else (f"<i>{t}</i>" if st.get("italic") else t)
                return f"<td>{out}</td>"
            return "<table>" + "".join("<tr>" + "".join(celda(c) for c in fila) + "</tr>" for fila in b["rows"]) + "</table>"
        if b["type"] == "context":
            return f'<div class="c">{md(" ".join(e["text"] for e in b["elements"]))}</div>'
        if b["type"] == "actions":
            return "".join(f'<a class="btn" href="{html.escape(e["url"])}">{html.escape(e["text"]["text"])}</a>' for e in b["elements"])
        return '<hr>' if b["type"] == "divider" else ""
    partes = [bloque(b) for b in payload["blocks"]]
    partes += [f'<div class="att" style="border-left-color:{html.escape(t.get("color", "#DDDDDD"))}">' + "".join(bloque(b) for b in t["blocks"]) + '</div>'
               for t in payload.get("attachments", [])]
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Vista previa Slack</title>
<style>body{{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:#f8f8f8;margin:0;padding:32px}}
.msg{{max-width:820px;margin:auto;background:#fff;border:1px solid #ddd;border-radius:8px;padding:20px 24px;display:flex;gap:14px}}
.av{{width:40px;height:40px;border-radius:6px;background:#1d1c1d;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}}
.who{{font-weight:700;color:#1d1c1d}} .who span{{font-weight:400;color:#616061;font-size:12px;margin-left:6px}}
.h{{font-size:18px;font-weight:800;margin:8px 0}} .s{{font-size:15px;line-height:1.5;color:#1d1c1d;margin:10px 0}}
.c{{font-size:13px;color:#616061;margin:6px 0}} hr{{border:none;border-top:1px solid #e8e8e8;margin:12px 0}}
table{{border-collapse:collapse;font-size:14px;color:#1d1c1d;margin:10px 0}} td{{border:1px solid #e8e8e8;padding:6px 8px;text-align:left;vertical-align:top}}
code{{font-family:Menlo,Consolas,monospace;font-size:12px;background:#f4f4f4;border:1px solid #e0e0e0;border-radius:3px;padding:1px 4px;color:#c01343}}
.att{{border-left:4px solid #ddd;padding:2px 0 2px 14px;margin:10px 0}}
blockquote{{margin:6px 0;padding:2px 12px;border-left:4px solid #dddddd}} .btn{{display:inline-block;border:1px solid #bbb;border-radius:4px;padding:4px 12px;color:#1d1c1d;text-decoration:none;font-weight:700;margin:6px 0}}</style></head>
<body><p style="max-width:820px;margin:0 auto 10px;font-size:12px;color:#616061">Vista previa del mensaje que el sistema envía a Slack (generada a partir de slack.json). En Slack se muestra con el formato propio de Slack.</p><div class="msg"><div class="av">RD</div><div><div class="who">Revisión diaria de pauta <span>APP</span></div>{''.join(partes)}</div></div></body></html>"""
