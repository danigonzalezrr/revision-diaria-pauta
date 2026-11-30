"""Reporte visual de la revisión: un HTML autocontenido (sin dependencias externas) que se abre en
cualquier navegador, se publica como página o se adjunta. Es el lugar donde se VE la revisión;
Slack es donde se AVISA.

Gráficos en SVG generados aquí mismo. Paleta: azul y naranja validados para daltonismo en claro y
oscuro; los colores de estado van siempre con etiqueta de texto, nunca solos. Estilo visual: marca de la agencia (ver MARCA).
"""
from __future__ import annotations

import base64
import html
import json
import math
from pathlib import Path

import pandas as pd

from .analisis import _clp, _num, _pct
from .salidas import NOMBRE, _edad, _fecha_larga, _orden, _texto_novedades, rango_presupuesto, resumen

# Estilo de marca de la agencia (Grupo CopyLab / Copywriters, tomado de copywriters.cl), en su versión clara: fondo blanco, tinta negra,
# paneles hueso y lima solo como relleno o resaltado (sobre blanco no se lee como texto ni como línea). Inter Tight, Instrument Serif en
# cursiva para la palabra de acento e IBM Plex Mono en mayúsculas para las etiquetas; esquinas rectas y líneas finas.
# El coral es el color funcional de alerta (no es de la marca). Para otra agencia basta cambiar este bloque.
MARCA = {"fondo": "#FFFFFF", "panel": "#F4F3EE", "linea": "#DCDBD5", "texto": "#0D0D0D", "texto2": "#4F4F4A", "acento": "#CCFF3D", "alerta": "#E5401C",
         "referencia": "#B5B5AF", "ambar": "#F2A600"}
FUENTES = [("Inter Tight", 400, "normal", "inter-tight-latin-400-normal.woff2"), ("Inter Tight", 700, "normal", "inter-tight-latin-700-normal.woff2"),
           ("Instrument Serif", 400, "italic", "instrument-serif-latin-400-italic.woff2"), ("IBM Plex Mono", 400, "normal", "ibm-plex-mono-latin-400-normal.woff2")]


def _fuentes_css() -> str:
    """Incrusta las tipografías en el HTML (base64) para que el reporte sea autocontenido."""
    carpeta = Path(__file__).parent / "fuentes"
    out = []
    for familia, peso, estilo, archivo in FUENTES:
        ruta = carpeta / archivo
        if ruta.exists():
            b64 = base64.b64encode(ruta.read_bytes()).decode("ascii")
            out.append(f"@font-face{{font-family:'{familia}';font-weight:{peso};font-style:{estilo};src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return "".join(out)


CSS = """
:root{color-scheme:light}
.viz-root{--surface:%(fondo)s;--surface-2:%(panel)s;--text:%(texto)s;--text-2:%(texto2)s;--grid:%(linea)s;--s1:%(texto)s;--s2:%(alerta)s;--ref:%(referencia)s;
--critical:%(alerta)s;--serious:%(ambar)s;--warning:%(referencia)s;--neutral:%(linea)s;--band:%(panel)s;--accent:%(acento)s;
font-family:"Inter Tight","Arial Narrow",Arial,sans-serif;background:var(--surface);color:var(--text);margin:0;padding:28px 32px 56px;max-width:1080px;margin:auto}
body{margin:0;background:%(fondo)s}
.mono,.eyebrow{font-family:"IBM Plex Mono",ui-monospace,Menlo,monospace;text-transform:uppercase}
.eyebrow{font-size:11px;letter-spacing:2px;color:var(--text-2);margin:0 0 8px} .eyebrow::before{content:"";display:inline-block;width:9px;height:9px;background:var(--accent);border:1px solid var(--text);margin-right:8px}
h1{font-size:34px;line-height:1.1;font-weight:700;letter-spacing:-.01em;margin:0 0 8px} h1 em{font-family:"Instrument Serif",Georgia,serif;font-weight:400;font-style:italic;background:var(--accent);padding:0 .12em}
h2{font-size:19px;font-weight:700;margin:0 0 12px} section{margin-top:38px} .sub{color:var(--text-2);font-size:14px;margin:0 0 20px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0;border:1px solid var(--text)}
.tile{padding:16px 18px;border-right:1px solid var(--grid)} .tile:last-child{border-right:none}
.tile .l{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10.5px;letter-spacing:1.5px;text-transform:uppercase;color:var(--text-2)} .tile .v{font-size:30px;font-weight:700;margin:8px 0 4px} .tile .d{font-size:12.5px;color:var(--text-2)}
.aviso{border:2px solid var(--critical);padding:12px 16px;margin:16px 0;font-size:14px}
.nov{background:var(--surface-2);padding:12px 16px;margin:16px 0;font-size:13.5px} .nov p{margin:4px 0;color:var(--text-2)}
.chart{position:relative;margin:6px 0 4px} .chart svg{width:100%%;height:auto;display:block} .chart text{font-size:11px;fill:var(--text-2);font-family:"Inter Tight",Arial,sans-serif} .chart .lbl{fill:var(--text);font-size:12px}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:12.5px;color:var(--text);margin:2px 0 8px} .legend i{display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle}
.tip{position:absolute;pointer-events:none;background:var(--surface);border:1px solid var(--text);padding:8px 10px;font-size:12px;display:none;white-space:nowrap;z-index:2}
.tip b{display:block;margin-bottom:4px} .tip i{display:inline-block;width:8px;height:8px;margin-right:6px}
.multi{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:22px} .multi h3{font-size:14px;margin:0 0 4px}
table{border-collapse:collapse;width:100%%;font-size:13px} th,td{text-align:left;padding:8px 8px;border-bottom:1px solid var(--grid)}
th{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10.5px;letter-spacing:1px;text-transform:uppercase;color:var(--text-2);font-weight:400} td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
details{margin:8px 0 0;font-size:12px;color:var(--text-2)} details table{font-size:12px;margin-top:6px} summary{cursor:pointer}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 18px} .chip{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10.5px;letter-spacing:1px;text-transform:uppercase;border:1px solid var(--grid);padding:4px 8px;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.chip i{width:9px;height:9px;display:inline-block} .chip.nueva{background:var(--accent);border-color:var(--text)}
.grupo{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:11px;letter-spacing:2px;text-transform:uppercase;color:var(--text-2);margin:26px 0 10px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(430px,1fr));gap:14px}
.card{border:1px solid var(--text);padding:16px 18px 12px;display:flex;flex-direction:column;gap:10px}
.card .top,.fila .top{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.card h3{font-size:16px;line-height:1.25;margin:0;font-weight:700} .card .clave{font-size:21px;font-weight:700;line-height:1.2;margin:0}
.hacer{background:var(--accent);padding:10px 12px;font-size:13.5px;line-height:1.4;margin:0} .hacer span{display:block;font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;margin-bottom:3px}
.det summary{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10.5px;letter-spacing:1px;text-transform:uppercase} .det p{font-size:13px;line-height:1.5;color:var(--text-2);margin:8px 0 4px} .det .arch{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:11px}
.fila{border-top:1px solid var(--grid);padding:12px 0;display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:6px 24px;align-items:start}
.fila h3{font-size:14.5px;line-height:1.3;margin:6px 0 2px;font-weight:700} .fila .clave{font-size:13px;color:var(--text-2);margin:0}
.fila .accion{font-size:13.5px;line-height:1.4;margin:0;padding-left:12px;border-left:3px solid var(--accent)} .fila .accion span{display:block;font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:var(--text-2);margin-bottom:2px}
.fila .det{grid-column:1 / -1;margin:0}
@media (max-width:760px){.fila{grid-template-columns:1fr}}
.pie{font-family:"IBM Plex Mono",ui-monospace,monospace;color:var(--text-2);font-size:11px;margin-top:36px;border-top:1px solid var(--grid);padding-top:14px}
""" % MARCA

JS = """
document.querySelectorAll('.chart[data-chart]').forEach(function(box){
  var d=JSON.parse(box.dataset.chart),svg=box.querySelector('svg'),tip=box.querySelector('.tip'),line=svg.querySelector('.cross');
  svg.addEventListener('mousemove',function(e){
    var r=svg.getBoundingClientRect(),k=d.w/r.width,x=(e.clientX-r.left)*k,i=Math.round((x-d.x0)/d.dx);
    if(i<0||i>=d.labels.length){tip.style.display='none';line.style.display='none';return}
    var px=d.x0+i*d.dx;line.setAttribute('x1',px);line.setAttribute('x2',px);line.style.display='';
    var h='<b>'+d.labels[i]+'</b>';
    d.series.forEach(function(s){if(s.t[i]!==null)h+='<div><i style="background:'+s.c+'"></i>'+s.n+': '+s.t[i]+'</div>'});
    tip.innerHTML=h;tip.style.display='block';
    var left=px/k+14;if(left+tip.offsetWidth>r.width)left=px/k-tip.offsetWidth-14;tip.style.left=left+'px';tip.style.top='12px';
  });
  svg.addEventListener('mouseleave',function(){tip.style.display='none';line.style.display='none'});
});
"""

COLOR_NIVEL = {"critica": "var(--critical)", "alta": "var(--serious)", "media": "var(--warning)", "info": "var(--neutral)"}
SIMBOLO = {"critica": "", "alta": "", "media": "", "info": ""}


def _techo(x: float) -> float:
    """Máximo 'redondo' para el eje."""
    if x <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(x))
    for k in (1, 1.2, 1.6, 2, 2.4, 3.2, 4, 6, 8, 10):   # valores cuyo cuarto es un número limpio
        if x <= k * e:
            return k * e
    return 10 * e


def _lineas(series, etiquetas, fmt_eje, fmt_valor, ancho=760, alto=250, banda=None, cada=None, margen_der=150):
    """series: [{nombre, valores (None donde no hay dato), color}]. Devuelve el bloque HTML del gráfico."""
    n = len(etiquetas)
    ml, mt, mb = 46, 12, 26
    w, h = ancho - ml - margen_der, alto - mt - mb
    maximo = _techo(max(v for s in series for v in s["valores"] if v is not None))
    dx = w / max(1, n - 1)
    X = lambda i: ml + i * dx
    Y = lambda v: mt + h - v / maximo * h
    p = [f'<svg viewBox="0 0 {ancho} {alto}" role="img" aria-label="{html.escape(", ".join(s["nombre"] for s in series))}">']
    if banda:
        i0, i1, texto = banda
        p.append(f'<rect x="{X(i0) - dx / 2:.1f}" y="{mt}" width="{(i1 - i0 + 1) * dx:.1f}" height="{h}" fill="var(--band)"/>')
        p.append(f'<text x="{X(i0) - dx / 2 + 4:.1f}" y="{mt + 12}">{html.escape(texto)}</text>')
    for k in range(5):
        v = maximo * k / 4
        p.append(f'<line x1="{ml}" x2="{ml + w}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--grid)" stroke-width="1"/>')
        p.append(f'<text x="{ml - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{fmt_eje(v)}</text>')
    cada = cada or max(1, n // 10)
    for i, e in enumerate(etiquetas):
        if (i % cada == 0 and (n - 1 - i) >= cada / 2) or i == n - 1:
            p.append(f'<text x="{X(i):.1f}" y="{alto - 8}" text-anchor="middle">{html.escape(e)}</text>')
    finales = []
    for s in series:
        pts = [(X(i), Y(v)) for i, v in enumerate(s["valores"]) if v is not None]
        d = " ".join(f"{'M' if j == 0 else 'L'}{x:.1f},{y:.1f}" for j, (x, y) in enumerate(pts))
        p.append(f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        finales.append([pts[-1][0], pts[-1][1], s])
    # Etiquetas directas al final de cada línea, separadas si chocan
    finales.sort(key=lambda t: t[1])
    ys = [t[1] for t in finales]
    al_borde = [k for k, t in enumerate(finales) if t[0] >= ml + w - 30]
    for a, b in zip(al_borde, al_borde[1:]):
        if ys[b] - ys[a] < 15:
            ys[b] = ys[a] + 15
    for (x, y, s), ye in zip(finales, ys):
        p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{s["color"]}" stroke="var(--surface)" stroke-width="2"/>')
        if x < ml + w - 30:   # la línea termina antes del borde: la etiqueta va junto a su último punto
            p.append(f'<text class="lbl" x="{x - 8:.1f}" y="{y - 10:.1f}" text-anchor="end">{html.escape(s["nombre"])}</text>')
        else:
            p.append(f'<text class="lbl" x="{ml + w + 10}" y="{ye + 4:.1f}">{html.escape(s["nombre"])}</text>')
    p.append(f'<line class="cross" x1="0" x2="0" y1="{mt}" y2="{mt + h}" stroke="var(--text-2)" stroke-width="1" style="display:none"/>')
    p.append("</svg>")
    datos = {"w": ancho, "x0": ml, "dx": dx, "labels": etiquetas,
             "series": [{"n": s["nombre"], "c": s["color"], "t": [None if v is None else fmt_valor(v) for v in s["valores"]]} for s in series]}
    leyenda = '<div class="legend">' + "".join(f'<span><i style="background:{s["color"]}"></i>{html.escape(s["nombre"])}</span>' for s in series) + "</div>"
    filas = "".join("<tr><td>" + html.escape(e) + "</td>" + "".join(f'<td class="n">{"" if s["valores"][i] is None else fmt_valor(s["valores"][i])}</td>' for s in series) + "</tr>" for i, e in enumerate(etiquetas))
    tabla = ("<details><summary>Ver datos del gráfico</summary><table><tr><th>Día</th>" + "".join(f'<th class="n">{html.escape(s["nombre"])}</th>' for s in series) + f"</tr>{filas}</table></details>")
    return f"{leyenda}<div class=\"chart\" data-chart='{html.escape(json.dumps(datos, ensure_ascii=False), quote=True)}'>{''.join(p)}<div class=\"tip\"></div></div>{tabla}"


def reporte_html(config, m, alertas, novedades, s) -> str:
    alertas = _orden(alertas)
    corte = pd.Timestamp(m["fecha_corte"])
    inicio, fin = pd.Timestamp(config["periodo"]["inicio"]), pd.Timestamp(config["periodo"]["fin"])
    dias_mes = pd.date_range(inicio, fin, freq="D")
    etq = [d.strftime("%d/%m") for d in dias_mes]
    p, vm = m["pacing"]["total"], m["ventas"]
    dt, n = m["dias_transcurridos"], m["dias_mes"]
    e = html.escape

    # Gráfico 1: gasto acumulado contra el plan y proyección si no se cambia nada
    acum = list(s["gasto"].sum(axis=1).cumsum())
    real = acum + [None] * (n - dt)
    plan = [p["presupuesto"] * (i + 1) / n for i in range(n)]
    sin = [None] * (dt - 1) + [acum[-1] + p["ritmo_diario_7d"] * i for i in range(n - dt + 1)]
    series1 = [{"nombre": "Gasto real acumulado", "valores": real, "color": "var(--s1)"}]
    if n > dt:
        series1.append({"nombre": "Si no se cambia nada", "valores": sin, "color": "var(--s2)"})
    series1.append({"nombre": "Plan (gasto parejo)", "valores": plan, "color": "var(--ref)"})
    banda = None
    r = m["reparto_evento"]
    if r:
        banda = ((pd.Timestamp(r["inicio_evento"]) - inicio).days, (pd.Timestamp(r["fin_evento"]) - inicio).days, r["evento"])
    g1 = _lineas(series1, etq, lambda v: f"{v / 1e6:.1f}".replace(".", ",") + " M", _clp, banda=banda, cada=3)

    # Gráfico 2: ventas según cada plataforma contra GA4 (un panel por plataforma, mismos colores)
    etq_d = [d.strftime("%d/%m") for d in s["dias"]]
    paneles = []
    for plat in s["conv_plat"].columns:
        ser = [{"nombre": "Según la plataforma", "valores": [float(x) for x in s["conv_plat"][plat]], "color": "var(--s2)"},
               {"nombre": "Según GA4", "valores": [float(x) for x in s["ga4_ventas"][plat]], "color": "var(--s1)"}]
        tot_p, tot_g = int(s["conv_plat"][plat].sum()), int(s["ga4_ventas"][plat].sum())
        paneles.append(f"<div><h3>{e(plat.capitalize())}: {tot_p} según la plataforma, {tot_g} según GA4</h3>"
                       + _lineas(ser, etq_d, lambda v: f"{v:.0f}", lambda v: f"{v:.0f}", ancho=520, alto=220, cada=max(1, len(etq_d) // 6), margen_der=135) + "</div>")

    rango = rango_presupuesto(vm["proyecciones"])
    crit = sum(a["nivel"] == "critica" for a in alertas)
    altas = sum(a["nivel"] == "alta" for a in alertas)
    tiles = [
        ("Ventas pagadas (GA4)", f"{_num(vm['ventas_ga4'], 0)} de {vm['objetivo']}", f"Esperadas a hoy: {_num(vm['esperadas_a_hoy'], 0)}"),
        ("Gasto del mes", _pct(p["pct_presupuesto"]), f"{_clp(p['gastado'])} de {_clp(p['presupuesto'])}, con {_pct(dt / n)} del mes"),
        ("Costo por venta, últimos 7 días", _clp(vm["cpa_7d"]), f"Objetivo {_clp(vm['cpa_objetivo'])}; mes {_clp(vm['cpa_mes'])}"),
        ("Ventas al cierre, respetando presupuesto", f"{_num(rango[0], 0)} a {_num(rango[1], 0)}", f"Sin cambios: {_num(vm['proyecciones']['sin_tocar']['ventas'], 0)} ventas y {_clp(vm['proyecciones']['sin_tocar']['gasto'])}"),
    ]
    datos_malos = [a for a in alertas if a["id"].startswith("calidad_") and a["nivel"] in ("critica", "alta")]
    out = ["<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
           f"<title>Revisión diaria {e(config['cliente'])}, datos al {corte.strftime('%d/%m/%Y')}</title><style>{_fuentes_css()}{CSS}</style></head><body><div class=\"viz-root\">",
           f"<p class=\"eyebrow\">Google Ads / Meta Ads / GA4 / datos al {corte.strftime('%d/%m/%Y')}</p>",
           f"<h1>{e(config['cliente'])}: revisión diaria de la <em>pauta.</em></h1>",
           f"<p class=\"sub\">Revisión del {_fecha_larga(m.get('fecha_revision') or corte + pd.Timedelta(days=1))} con datos al {corte.strftime('%d/%m/%Y')} (día {dt} de {n}). Ventas según GA4. {crit} alertas críticas y {altas} altas.</p>"]
    if datos_malos:
        out.append("<div class=\"aviso\"><b>Antes de leer las cifras: hay problemas en los datos de hoy.</b> " + e("; ".join(a["titulo"].replace("Datos: ", "") for a in datos_malos)) + ". El detalle está en las alertas.</div>")
    out.append("<div class=\"tiles\">" + "".join(f"<div class=\"tile\"><div class=\"l\">{e(l)}</div><div class=\"v\">{e(v)}</div><div class=\"d\">{e(d)}</div></div>" for l, v, d in tiles) + "</div>")
    nov = _texto_novedades(novedades)
    if nov:
        out.append("<div class=\"nov\"><b>Qué cambió desde la revisión anterior</b>" + "".join(f"<p>{e(x)}</p>" for x in nov) + "</div>")
    out.append("<section><p class=\"eyebrow\">01 / Pacing</p><h2>Gasto acumulado contra el plan</h2>" + g1 + "</section>")
    out.append("<section><p class=\"eyebrow\">02 / Cuadre contra GA4</p><h2>Ventas por día: lo que dice cada plataforma y lo que registra GA4</h2><div class=\"multi\">" + "".join(paneles) + "</div></section>")
    out.append("<section><p class=\"eyebrow\">03 / Presupuesto</p><h2>Pacing por plataforma</h2><table><tr><th></th><th class=\"n\">Presupuesto</th><th class=\"n\">Gastado</th><th class=\"n\">% del presupuesto</th><th class=\"n\">Desvío vs plan</th><th class=\"n\">Ritmo 7 días</th><th>Se agota</th><th class=\"n\">Cierre sin cambios</th><th class=\"n\">Diario permitido</th></tr>")
    for k, x in m["pacing"].items():
        agota = pd.Timestamp(x["fecha_agota"]).strftime("%d/%m") if x["fecha_agota"] is not None else "no"
        out.append(f"<tr><td>{e(k.capitalize())}</td><td class=\"n\">{_clp(x['presupuesto'])}</td><td class=\"n\">{_clp(x['gastado'])}</td><td class=\"n\">{_pct(x['pct_presupuesto'])}</td>"
                   f"<td class=\"n\">{'+' if x['desvio'] > 0 else ''}{_pct(x['desvio'])}</td><td class=\"n\">{_clp(x['ritmo_diario_7d'])}</td><td>{agota}</td><td class=\"n\">{_clp(x['proyeccion_cierre_sin_tocar'])}</td><td class=\"n\">{_clp(x['diario_permitido'])}</td></tr>")
    out.append("</table></section>")
    # Alertas: pensadas para leer en diagonal. Cada una muestra título corto, cifra clave y qué hacer; el detalle queda plegado.
    def chip_nivel(a):
        return f"<span class=\"chip\"><i style=\"background:{COLOR_NIVEL[a['nivel']]}\"></i>{e(NOMBRE[a['nivel']])}</span>"

    def chip_edad(a):
        t = _edad(a).strip(" ()")
        return f"<span class=\"chip{' nueva' if t == 'nueva hoy' else ''}\">{e(t)}</span>" if t else ""

    def clave(a):
        c = a.get("corto") or ""
        return c[:1].upper() + c[1:]

    def detalle(a):
        return (f"<details class=\"det\"><summary>Ver detalle y cifras</summary><p>{e(a['detalle'])}</p><p class=\"arch\">Archivo: {e(a['archivo'])}</p></details>")

    por_nivel = {n: [a for a in alertas if a["nivel"] == n] for n in ("critica", "alta", "media", "info")}
    nuevas = sum(1 for a in alertas if a.get("dias_activa") == 1 and a["nivel"] != "info")
    out.append(f"<section><p class=\"eyebrow\">04 / Alertas</p><h2>Qué hay que hacer</h2><div class=\"chips\">"
               + "".join(f"<span class=\"chip\"><i style=\"background:{COLOR_NIVEL[n]}\"></i>{len(por_nivel[n])} {t}</span>" for n, t in (("critica", "críticas"), ("alta", "altas"), ("media", "medias")) if por_nivel[n])
               + (f"<span class=\"chip nueva\">{nuevas} {'nueva' if nuevas == 1 else 'nuevas'} hoy</span>" if nuevas else "") + "</div>")
    if not (por_nivel["critica"] or por_nivel["alta"] or por_nivel["media"]):
        out.append("<p>Sin alertas hoy. La revisión corrió completa.</p>")
    if por_nivel["critica"]:
        out.append("<p class=\"grupo\">Críticas: actuar hoy</p><div class=\"cards\">")
        for a in por_nivel["critica"]:
            out.append(f"<div class=\"card\"><div class=\"top\">{chip_nivel(a)}{chip_edad(a)}</div><h3>{e(a['titulo'])}</h3>"
                       + (f"<p class=\"clave\">{e(clave(a))}</p>" if clave(a) else "")
                       + f"<p class=\"hacer\"><span>Qué hacer</span>{e(a['accion'])}</p>{detalle(a)}</div>")
        out.append("</div>")
    for n, rotulo in (("alta", "Altas: resolver esta semana"), ("media", "Medias: tener a la vista")):
        if por_nivel[n]:
            out.append(f"<p class=\"grupo\">{rotulo}</p>")
            for a in por_nivel[n]:
                out.append(f"<div class=\"fila\"><div><div class=\"top\">{chip_nivel(a)}{chip_edad(a)}</div><h3>{e(a['titulo'])}</h3>"
                           + (f"<p class=\"clave\">{e(clave(a))}</p>" if clave(a) else "")
                           + f"</div><p class=\"accion\"><span>Qué hacer</span>{e(a['accion'])}</p>{detalle(a)}</div>")
    if por_nivel["info"]:
        out.append(f"<details class=\"det\" style=\"margin-top:22px\"><summary>Informativas ({len(por_nivel['info'])})</summary>"
                   + "".join(f"<p><b>{e(a['titulo'])}.</b> {e(a['detalle'])}</p>" for a in por_nivel["info"]) + "</details>")
    out.append("</section>")
    out.append("<p class=\"pie\">Generado por revisar.py. Las cifras salen de los exports; ninguna fue escrita a mano. Las ventas son las de GA4.</p>")
    out.append(f"</div><script>{JS}</script></body></html>")
    return "".join(out)
