"""Métricas y reglas de alerta.

Principio: la fuente oficial (GA4) manda. Las cifras de plataforma solo se usan para explicar
lo que pasa dentro de cada plataforma, y siempre se cuadran contra GA4 antes de creerlas.
"""
from __future__ import annotations

import math

import pandas as pd

from .datos import Datos, normalizar

NIVELES = {"critica": 0, "alta": 1, "media": 2, "info": 3}


def _alerta(id_, nivel, titulo, detalle, accion, archivo, cifras=None, corto=""):
    """corto: cifra clave en una línea, para el mensaje de Slack."""
    return {"id": id_, "nivel": nivel, "titulo": titulo, "corto": corto, "detalle": detalle, "accion": accion,
            "archivo": archivo, "cifras": cifras or {}}


def _clp(x):
    return "$" + f"{x:,.0f}".replace(",", ".")


def _pct(x, dec=1):
    return f"{x * 100:.{dec}f}%".replace(".", ",")


def _pcts(x, dec=0):
    """Porcentaje con signo explícito."""
    return ("+" if x > 0 else "") + _pct(x, dec)


def _num(x, dec=1):
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _f(ts):
    return pd.Timestamp(ts).strftime("%d/%m")


# ----------------------------------------------------------------------------------------------
# Series base
# ----------------------------------------------------------------------------------------------
def series(d: Datos, config: dict) -> dict:
    inicio = pd.Timestamp(config["periodo"]["inicio"])
    dias = pd.date_range(inicio, d.fecha_corte, freq="D")
    gasto = pd.DataFrame({
        "google": d.google.groupby("fecha").costo_clp.sum(),
        "meta": d.meta.groupby("fecha").importe_gastado_clp.sum(),
    }).reindex(dias, fill_value=0)
    conv_plat = pd.DataFrame({
        "google": d.google.groupby("fecha").conversiones_compra.sum(),
        "meta": d.meta.groupby("fecha").compras.sum(),
    }).reindex(dias, fill_value=0)
    clics = pd.DataFrame({
        "google": d.google.groupby("fecha").clics.sum(),
        "meta": d.meta.groupby("fecha").clics_enlace.sum(),
    }).reindex(dias, fill_value=0)
    ga4_ventas, ga4_ses, ga4_ing = {}, {}, {}
    for plat, fuentes in config["fuentes_pagadas"].items():
        sub = d.ga4[d.ga4.fuente_medio.isin(fuentes)]
        ga4_ventas[plat] = sub.groupby("fecha").compras.sum()
        ga4_ses[plat] = sub.groupby("fecha").sesiones.sum()
        ga4_ing[plat] = sub.groupby("fecha").ingresos_clp.sum()
    pagadas = [f for fs in config["fuentes_pagadas"].values() for f in fs]
    no_pag = d.ga4[~d.ga4.fuente_medio.isin(pagadas)]
    return {
        "dias": dias,
        "gasto": gasto,
        "conv_plat": conv_plat,
        "clics": clics,
        "ga4_ventas": pd.DataFrame(ga4_ventas).reindex(dias, fill_value=0),
        "ga4_sesiones": pd.DataFrame(ga4_ses).reindex(dias, fill_value=0),
        "ga4_ingresos": pd.DataFrame(ga4_ing).reindex(dias, fill_value=0),
        "ga4_total_sitio": d.ga4.groupby("fecha").compras.sum().reindex(dias, fill_value=0),
        "ga4_sesiones_sitio": d.ga4.groupby("fecha").sesiones.sum().reindex(dias, fill_value=0),
        "ga4_no_pagado_ventas": no_pag.groupby("fecha").compras.sum().reindex(dias, fill_value=0),
        "ga4_no_pagado_sesiones": no_pag.groupby("fecha").sesiones.sum().reindex(dias, fill_value=0),
    }


def _dias_evento(config, desde, hasta):
    """Días entre desde y hasta (inclusive) que caen dentro de algún evento."""
    out = []
    for ev in config.get("eventos", []):
        r = pd.date_range(max(pd.Timestamp(ev["inicio"]), desde), min(pd.Timestamp(ev["fin"]), hasta), freq="D")
        out += [(ev, x) for x in r]
    return out


def evento_anio_anterior(d: Datos, config: dict, ev: dict, corte, fin_periodo) -> dict | None:
    """Qué pasó con las ventas pagadas en el mismo evento del año anterior.

    Se alinea por día del evento, no por fecha de calendario: el evento cae en fechas distintas cada año
    (por defecto se retroceden 52 semanas, que conserva el día de la semana; la configuración puede fijar las fechas).
    Responde cuatro preguntas: cuánto subieron las ventas, qué día partió el alza (adelanto), qué pasó en la
    semana previa (pausa) y si el alza siguió después del último día.
    """
    a = d.ga4_anio_anterior
    if a is None:
        return None
    ini, fin = pd.Timestamp(ev["inicio"]), pd.Timestamp(ev["fin"])
    aa = ev.get("anio_anterior") or {}
    ini_aa = pd.Timestamp(aa["inicio"]) if aa.get("inicio") else ini - pd.Timedelta(days=364)
    n_ev = (fin - ini).days + 1
    fin_aa = ini_aa + pd.Timedelta(days=n_ev - 1)
    pagadas = [f for fs in config["fuentes_pagadas"].values() for f in fs]
    serie = a[a.fuente_medio.isin(pagadas)].groupby("fecha").compras.sum()
    dias_con_datos = set(a.fecha.unique())

    def tramo(lo, hi):
        """Ventas pagadas por día entre los días relativos lo y hi (0 = primer día del evento). NaN si ese día no está en el archivo."""
        fechas = pd.date_range(ini_aa + pd.Timedelta(days=lo), ini_aa + pd.Timedelta(days=hi), freq="D")
        return pd.Series([float(serie.get(f, 0.0)) if f in dias_con_datos else float("nan") for f in fechas], index=fechas)

    base, previa, evento, cola = tramo(-21, -8), tramo(-7, -1), tramo(0, n_ev - 1), tramo(n_ev, n_ev + 2)
    out = {"inicio": str(ini_aa.date()), "fin": str(fin_aa.date()), "pedir_desde": str((ini_aa - pd.Timedelta(days=21)).date()),
           "pedir_hasta": str((fin_aa + pd.Timedelta(days=2)).date()), "completo": False}
    if base.notna().sum() < 10 or previa.isna().any() or evento.isna().any() or not base.mean() > 0:
        return out
    b = float(base.mean())
    umbral = config["umbrales"].get("evento_alza", 0.50)          # alza: ventas del día sobre la base en este porcentaje
    margen = config["umbrales"].get("evento_semana_previa", 0.15)  # pausa o adelanto: semana previa bajo o sobre la base
    todo = pd.concat([previa, evento])
    inicio_alza = None
    for i, (f, v) in enumerate(todo.items()):
        sig = todo.iloc[i + 1] if i + 1 < len(todo) else v
        if v >= b * (1 + umbral) and sig >= b * (1 + umbral):
            inicio_alza = f
            break
    r_previa = float(previa.mean()) / b
    lectura = "pausa" if r_previa < 1 - margen else ("adelanto" if r_previa > 1 + margen else "sin cambio")
    out.update({
        "completo": True, "base_dia": b, "base_desde": str(base.index[0].date()), "base_hasta": str(base.index[-1].date()),
        "previa_dia": float(previa.mean()), "previa_ratio": r_previa, "previa_lectura": lectura,
        "evento_dia": float(evento.mean()), "factor": float(evento.mean()) / b, "factores_por_dia": [round(float(v) / b, 2) for v in evento],
        "inicio_alza": None if inicio_alza is None else str(inicio_alza.date()),
        "adelanto_dias": None if inicio_alza is None else max(0, (ini_aa - inicio_alza).days),
        "cola_dia": None if cola.isna().all() else float(cola.dropna().mean()),
        "cola_ratio": None if cola.isna().all() else float(cola.dropna().mean()) / b,
    })
    # Reparto del saldo: parte de las ventas del año anterior que cayó en el evento, dentro de los mismos días que quedan este año
    resto = tramo((corte + pd.Timedelta(days=1) - ini).days, (fin_periodo - ini).days)
    if resto.notna().all() and resto.sum() > 0:
        en_evento = resto[(resto.index >= ini_aa) & (resto.index <= fin_aa)].sum()
        out["peso_sugerido"] = float(en_evento / resto.sum())
    # La semana que acaba de pasar, en el año anterior: ¿también cayó?
    k = config["umbrales"]["dias_ventana"]
    rel = (corte - ini).days
    sem, ant = tramo(rel - k + 1, rel), tramo(rel - 2 * k + 1, rel - k)
    if sem.notna().all() and ant.notna().all() and ant.sum() > 0:
        out["misma_semana_ratio"] = float(sem.sum() / ant.sum())
        out["misma_semana"] = (str(sem.index[0].date()), str(sem.index[-1].date()))
    return out


# ----------------------------------------------------------------------------------------------
# Métricas de resumen
# ----------------------------------------------------------------------------------------------
def metricas(d: Datos, config: dict, s: dict) -> dict:
    inicio = pd.Timestamp(config["periodo"]["inicio"])
    fin = pd.Timestamp(config["periodo"]["fin"])
    corte = d.fecha_corte
    dias_mes = (fin - inicio).days + 1
    dt = (corte - inicio).days + 1
    dr = (fin - corte).days
    v = config["umbrales"]["dias_ventana"]
    ppto = config["presupuesto"]

    pacing = {}
    alcances = {**{k: s["gasto"][k] for k in s["gasto"].columns}, "total": s["gasto"].sum(axis=1)}
    for nombre, serie in alcances.items():
        presupuesto = ppto["total"] if nombre == "total" else ppto["plataformas"][nombre]
        gastado = float(serie.sum())
        esperado = presupuesto * dt / dias_mes
        ritmo = float(serie.tail(v).mean())
        restante = presupuesto - gastado
        dias_agota = max(0.0, restante / ritmo) if ritmo > 0 else math.inf
        pacing[nombre] = {
            "presupuesto": presupuesto, "gastado": gastado, "esperado": esperado,
            "desvio": gastado / esperado - 1, "pct_presupuesto": gastado / presupuesto,
            "ritmo_diario_7d": ritmo, "ritmo_plan": presupuesto / dias_mes,
            "restante": restante, "dias_hasta_agotar": dias_agota,
            "fecha_agota": None if math.isinf(dias_agota) or dias_agota >= dr else (corte + pd.Timedelta(days=math.ceil(dias_agota))),
            "proyeccion_cierre_sin_tocar": gastado + ritmo * dr,
            "sobregasto_sin_tocar": gastado + ritmo * dr - presupuesto,
            "diario_permitido": max(0.0, restante / dr) if dr else 0.0,
        }

    # Reparto del restante con evento
    ev_dias = _dias_evento(config, corte + pd.Timedelta(days=1), fin)
    reparto = None
    if ev_dias and dr:
        ev = ev_dias[0][0]
        n_ev = len(ev_dias)
        n_prev = dr - n_ev
        ant = evento_anio_anterior(d, config, ev, corte, fin)
        con_historia = bool(ant and ant.get("completo") and ant.get("peso_sugerido") is not None)
        peso = (ant["peso_sugerido"] if con_historia else None) if n_prev else 1.0   # sin año anterior no se reparte: no hay dato para hacerlo
        r = pacing["total"]["restante"]
        reparto = {
            "evento": ev["nombre"], "inicio_evento": str(pd.Timestamp(ev["inicio"]).date()), "fin_evento": str(pd.Timestamp(ev["fin"]).date()),
            "fuente": ev.get("fuente", ""), "origen_peso": "año anterior" if con_historia else ("sin datos" if n_prev else "solo quedan días del evento"), "anio_anterior": ant,
            "dias_previos": n_prev, "dias_evento": n_ev, "peso_evento": peso,
            "diario_previo": None if peso is None else (r * (1 - peso) / n_prev if n_prev else 0.0),
            "diario_evento": None if peso is None else r * peso / n_ev,
            "total_previo": None if peso is None else r * (1 - peso), "total_evento": None if peso is None else r * peso,
        }

    ventas = s["ga4_ventas"].sum(axis=1)
    ingresos = s["ga4_ingresos"].sum(axis=1)
    gasto_total = s["gasto"].sum(axis=1)
    vt = float(ventas.sum())
    obj = config["objetivo"]["ventas"]
    cpa_obj = ppto["total"] / obj

    def cpa(gs, vs):
        return float(gs.sum() / vs.sum()) if vs.sum() else math.inf

    cpa_mes, cpa_7d, cpa_ini = cpa(gasto_total, ventas), cpa(gasto_total.tail(v), ventas.tail(v)), cpa(gasto_total.head(v), ventas.head(v))
    restante = pacing["total"]["restante"]
    faltan = max(0.0, obj - vt)
    vdia7 = float(ventas.tail(v).mean())
    ventas_m = {
        "ventas_ga4": vt, "esperadas_a_hoy": obj * dt / dias_mes, "objetivo": obj,
        "por_plataforma": {k: float(s["ga4_ventas"][k].sum()) for k in s["ga4_ventas"].columns},
        "ventas_dia_mes": vt / dt, "ventas_dia_7d": vdia7, "ventas_dia_inicio": float(ventas.head(v).mean()),
        "cpa_objetivo": cpa_obj, "cpa_mes": cpa_mes, "cpa_7d": cpa_7d, "cpa_inicio": cpa_ini,
        "ingresos": float(ingresos.sum()), "ticket_real": float(ingresos.sum() / vt) if vt else 0.0,
        "ticket_plan": config["objetivo"]["ticket"], "roas": float(ingresos.sum() / gasto_total.sum()) if gasto_total.sum() else 0.0,
        "ventas_faltantes": faltan, "cpa_maximo_para_objetivo": restante / faltan if faltan else None,
        "proyecciones": {
            "sin_tocar": {"gasto": pacing["total"]["proyeccion_cierre_sin_tocar"], "ventas": vt + vdia7 * dr,
                          "supuesto": f"Se mantiene el ritmo de los últimos {v} días en gasto y ventas"},
            "presupuesto_cpa_7d": {"gasto": ppto["total"], "ventas": vt + (restante / cpa_7d if restante > 0 and cpa_7d < math.inf else 0),
                                   "supuesto": f"Se respeta el presupuesto y el CPA sigue como en los últimos {v} días ({_clp(cpa_7d)})"},
            "presupuesto_cpa_mes": {"gasto": ppto["total"], "ventas": vt + (restante / cpa_mes if restante > 0 and cpa_mes < math.inf else 0),
                                    "supuesto": f"Se respeta el presupuesto y el CPA vuelve al promedio del mes ({_clp(cpa_mes)})"},
            "presupuesto_cpa_inicio": {"gasto": ppto["total"], "ventas": vt + (restante / cpa_ini if restante > 0 and cpa_ini < math.inf else 0),
                                       "supuesto": f"Se respeta el presupuesto y el CPA vuelve al de los primeros {v} días ({_clp(cpa_ini)})"},
        },
    }
    return {"fecha_corte": str(corte.date()), "dias_mes": dias_mes, "dias_transcurridos": dt, "dias_restantes": dr,
            "pacing": pacing, "reparto_evento": reparto, "ventas": ventas_m}


# ----------------------------------------------------------------------------------------------
# Reglas
# ----------------------------------------------------------------------------------------------
TITULOS_CALIDAD = {
    "filas_repetidas_eliminadas": "filas repetidas en el export (se eliminaron)",
    "filas_en_conflicto": "filas en conflicto, totales no confiables",
    "formato_de_fecha_distinto": "formato de fecha distinto (se convirtió)",
    "fechas_invalidas": "fechas ilegibles",
    "numeros_invalidos": "valores no numéricos",
    "valores_negativos": "valores negativos",
    "archivo_atrasado": "un archivo llega atrasado",
    "datos_atrasados": "los datos no están al día",
    "aparece_a_mitad_de_periodo": "campaña o fuente nueva",
    "deja_de_aparecer": "campaña o fuente que deja de aparecer",
    "dias_faltantes": "faltan días",
    "filas_imposibles": "filas con valores imposibles",
    "fuente_configurada_ausente": "GA4 no trae la fuente configurada",
    "fuente_de_pago_sin_clasificar": "fuente de pago sin clasificar en GA4",
    "reportes_no_cuadran": "un reporte no cuadra con el diario",
    "reporte_sin_fecha_omitido": "reporte sin fecha omitido",
    "campana_desconocida": "campaña desconocida en un reporte",
}
ACCIONES_CALIDAD = {
    "datos_atrasados": "Revisar por qué no llegó el export de ayer antes de tomar decisiones con este mensaje.",
    "archivo_atrasado": "Revisar la carga del archivo atrasado; la revisión queda un día atrás hasta que llegue.",
    "fuente_configurada_ausente": "Corregir fuentes_pagadas en la configuración o revisar las UTM de la plataforma. Hasta entonces, las ventas y el costo por venta de este mensaje están mal.",
    "fuente_de_pago_sin_clasificar": "Decidir si esa fuente es pauta; si lo es, agregarla a fuentes_pagadas en la configuración (y revisar por qué cambió la UTM).",
    "aparece_a_mitad_de_periodo": "Si es un cambio planificado, anotarlo en cambios_registrados de la configuración.",
    "deja_de_aparecer": "Confirmar si fue pausada a propósito; si fue renombrada, sus datos siguen bajo el nombre nuevo.",
    "filas_en_conflicto": "Corregir el export y volver a correr. No usar las cifras de ese archivo mientras tanto.",
    "fechas_invalidas": "Corregir el export y volver a correr. Los totales de ese archivo están incompletos.",
    "reporte_sin_fecha_omitido": "Sin acción.",
}


def _cambio_registrado(config: dict, camp: str, fecha) -> str | None:
    """Devuelve la nota si el cambio de esa campaña cerca de esa fecha (más o menos 1 día) fue anotado en la configuración."""
    for c in config.get("cambios_registrados") or []:
        if c.get("campana") == camp and abs((pd.Timestamp(c["desde"]) - pd.Timestamp(fecha)).days) <= 1:
            return str(c.get("nota") or "sin nota")
    return None


def _quiebre(serie: pd.Series, base: float, umbral: float):
    """Primer día desde el cual la serie se mantiene sobre base*(1+umbral) hasta el final."""
    sobre = serie > base * (1 + umbral)
    if not sobre.iloc[-1]:
        return None
    i = len(sobre) - 1
    while i > 0 and sobre.iloc[i - 1]:
        i -= 1
    return sobre.index[i]


def por_campana(d: Datos, s: dict, plat: str, desde, tolerancia: float) -> dict:
    """Qué pasó dentro de la plataforma desde una fecha, campaña por campaña.

    GA4 no separa campañas. Si la plataforma cuadra con GA4 en el tramo, sus conversiones por campaña se
    usan tal cual. Si no cuadra, se acota: las ventas GA4 de una campaña son al menos las ventas GA4 de la
    plataforma menos lo que reportan las demás campañas (vale mientras las demás no estén subcontadas).
    """
    df, col = (d.google, "conversiones_compra") if plat == "google" else (d.meta, "compras")
    piv = df.pivot_table(index="fecha", columns="campaña", values=col, aggfunc="sum").reindex(s["dias"], fill_value=0)
    ga = s["ga4_ventas"][plat]
    antes, desp = piv[piv.index < desde], piv[piv.index >= desde]
    ga_a, ga_d = float(ga[ga.index < desde].sum()), float(ga[ga.index >= desde].sum())
    n = len(desp)
    cuadra = lambda plataforma, ga4: plataforma <= max(ga4 * tolerancia, ga4 + 2)
    cuadra_antes, cuadra_desp = cuadra(float(antes.sum().sum()), ga_a), cuadra(float(desp.sum().sum()), ga_d)
    out = {"dias": n, "cuadra_antes": cuadra_antes, "cuadra_despues": cuadra_desp, "ga4_despues": ga_d, "campanas": {}}
    for camp in piv.columns:
        rep = float(desp[camp].sum())
        otras = float(desp.drop(columns=camp).sum().sum())
        minimo = rep if cuadra_desp else max(0.0, min(rep, ga_d - otras))
        dia_antes = float(antes[camp].mean()) if len(antes) else 0.0
        diarias = desp[camp]
        # Patrón de doble conteo: todas las cifras diarias pares y la mitad cuadra con GA4
        doble = (not cuadra_desp) and (diarias > 0).sum() >= 4 and bool((diarias % 2 == 0).all()) and cuadra(otras + rep / 2, ga_d)
        out["campanas"][camp] = {
            "reportadas": rep, "ga4_minimo": minimo, "dia_antes": dia_antes, "dia_despues_minimo": minimo / n if n else 0.0,
            "extra_minimo": (minimo / n - dia_antes) * n if n else 0.0, "variacion_reportada": (rep / n - dia_antes) * n if n else 0.0,
            "doble_conteo": doble, "mitad": rep / 2,
        }
    return out


def reglas(d: Datos, config: dict, s: dict, m: dict, calidad: list[dict]) -> list[dict]:
    u = config["umbrales"]
    v = u["dias_ventana"]
    arch = config["archivos"]
    corte = d.fecha_corte
    al: list[dict] = []
    cpa_obj = m["ventas"]["cpa_objetivo"]

    # 0. Calidad de datos (el nivel de cada problema lo define el control; ver datos.py)
    for q in calidad:
        titulo = TITULOS_CALIDAD.get(q["tipo"], q["tipo"].replace("_", " "))
        al.append(_alerta(f"calidad_{q['tipo']}_{q['clave']}", q.get("nivel", "media"), f"Datos: {titulo}", q["detalle"],
                          ACCIONES_CALIDAD.get(q["tipo"], "Revisar el export antes de usar esas cifras; las conclusiones se apoyan solo en lo que cuadra."),
                          q["archivo"], corto=q["clave"]))

    # 1. Pacing
    p = m["pacing"]["total"]
    rep = m["reparto_evento"]
    lineas = [f"{k.capitalize()}: {_clp(x['gastado'])} de {_clp(x['presupuesto'])} ({_pct(x['pct_presupuesto'])}), {_pcts(x['desvio'])} vs lo esperado"
              for k, x in m["pacing"].items() if k != "total"]
    dr = m["dias_restantes"]
    agotado = p["restante"] <= 0
    # Se agota "de verdad" solo si el margen es mayor que la tolerancia (evita falsos positivos por ir 1% sobre el plan)
    agota_relevante = (not agotado) and p["fecha_agota"] is not None and (
        p["dias_hasta_agotar"] < dr * (1 - u["pacing_desvio"])
        or (rep is not None and p["fecha_agota"] < pd.Timestamp(rep["inicio_evento"])))
    if agotado:
        al.append(_alerta("pacing", "critica", "Pacing: el presupuesto del mes ya se sobrepasó",
                          f"Gastado {_clp(p['gastado'])} de {_clp(p['presupuesto'])} ({_pct(p['pct_presupuesto'])}): {_clp(-p['restante'])} sobre lo acordado, con {dr} días por delante. "
                          f"Al ritmo de los últimos {v} días ({_clp(p['ritmo_diario_7d'])}/día) el mes cierra en {_clp(p['proyeccion_cierre_sin_tocar'])}. " + "; ".join(lineas) + ".",
                          "Pausar la pauta o pedir hoy la aprobación del cliente para un presupuesto adicional.",
                          f"{arch['google_diario']}, {arch['meta_diario']}", {k: round(x["gastado"]) for k, x in m["pacing"].items()},
                          corto=f"{_clp(-p['restante'])} sobre el presupuesto"))
    elif abs(p["desvio"]) > u["pacing_desvio"] or agota_relevante:
        nivel = "critica" if agota_relevante else "alta"
        agota = f" Al ritmo de los últimos {v} días ({_clp(p['ritmo_diario_7d'])}/día) el presupuesto se agota el {_f(p['fecha_agota'])}" if agota_relevante else ""
        if rep and agota_relevante and p["fecha_agota"] < pd.Timestamp(rep["inicio_evento"]):
            agota += f", antes de {rep['evento']} ({_f(rep['inicio_evento'])})"
        elif rep and agota_relevante and p["fecha_agota"] <= pd.Timestamp(rep["fin_evento"]):
            agota += f", en pleno {rep['evento']}"
        detalle = (f"Gastado {_clp(p['gastado'])} de {_clp(p['presupuesto'])} ({_pct(p['pct_presupuesto'])}) con el "
                   f"{_pct(m['dias_transcurridos'] / m['dias_mes'])} del mes. Esperado a hoy: {_clp(p['esperado'])} ({_pcts(p['desvio'])}).{agota}. "
                   f"Sin cambios, el mes cierra en {_clp(p['proyeccion_cierre_sin_tocar'])} ({'+' if p['sobregasto_sin_tocar'] > 0 else ''}{_clp(p['sobregasto_sin_tocar'])}). " + "; ".join(lineas) + ".")
        if p["desvio"] > 0:
            accion = f"Bajar a {_clp(p['diario_permitido'])}/día para cerrar en presupuesto"
            if rep and rep["diario_previo"] is not None and rep["dias_previos"]:
                accion += (f" (o {_clp(rep['diario_previo'])}/día hasta el {_f(pd.Timestamp(rep['inicio_evento']) - pd.Timedelta(days=1))} y {_clp(rep['diario_evento'])}/día durante {rep['evento']}, "
                           "según cómo se repartieron las ventas en el mismo evento del año anterior)")
            elif rep and rep["dias_previos"]:
                accion += f". Para repartir ese saldo entre los días previos y {rep['evento']} falta el año anterior: sin ese dato no se propone un reparto"
        else:
            accion = f"Hay espacio para subir hasta {_clp(p['diario_permitido'])}/día; revisar campañas limitadas, pausadas o con anuncios rechazados"
        al.append(_alerta("pacing", nivel, "Pacing: gasto fuera de ritmo" if p["desvio"] > 0 else "Pacing: se está gastando menos que el plan", detalle, accion + ".",
                          f"{arch['google_diario']}, {arch['meta_diario']}", {k: round(x["gastado"]) for k, x in m["pacing"].items()},
                          corto=(f"el presupuesto se agota el {_f(p['fecha_agota'])}" if agota_relevante else f"{_pcts(p['desvio'])} vs el plan")))

    # 2. Cambios de nivel de gasto por campaña (subidas, caídas y campañas sin gasto) y su efecto en GA4
    for plat, df, col in (("google", d.google, "costo_clp"), ("meta", d.meta, "importe_gastado_clp")):
        piv = df.pivot_table(index="fecha", columns="campaña", values=col, aggfunc="sum").reindex(s["dias"], fill_value=0)
        for camp in piv.columns:
            serie = piv[camp]
            # Campaña sin gasto (aplica desde el primer día)
            if serie.iloc[-1] == 0 and serie.sum() > 0:
                ceros = (serie[::-1] == 0).cumprod().sum()
                desde0 = serie.index[-int(ceros)]
                nota = _cambio_registrado(config, camp, desde0)
                previo = serie[serie.index < desde0].tail(v).mean()
                al.append(_alerta(f"sin_gasto_{camp}", "info" if nota else "alta",
                                  f"{camp} no registra gasto desde el {_f(desde0)}" + (" (cambio registrado)" if nota else ""),
                                  f"{int(ceros)} {'día' if ceros == 1 else 'días'} sin gasto; venía en {_clp(previo)} por día." + (f" Cambio registrado: {nota}." if nota else ""),
                                  "Sin acción: cambio planificado." if nota else "Confirmar si fue una pausa intencional. Si no, revisar presupuesto, medio de pago, anuncios rechazados o fecha de término de la campaña.",
                                  arch[f"{plat}_diario"], corto=f"{int(ceros)} {'día' if ceros == 1 else 'días'} en $0"))
                continue
            if len(serie) <= v:
                continue
            base = float(serie.head(v).mean())
            q = _quiebre(serie, base, u["cambio_nivel_gasto"])
            # Salto reciente (1 o 2 días): se avisa de inmediato; el efecto en ventas se evalúa desde el 3er día
            if q is not None and (serie.index[-1] - q).days < 2:
                nota = _cambio_registrado(config, camp, q)
                prev = serie[serie.index < q].tail(v).median()
                al.append(_alerta(f"salto_{camp}", "info" if nota else "alta", f"Salto de gasto desde el {_f(q)}: {camp}" + (" (cambio registrado)" if nota else ""),
                                  f"Gastó {_clp(serie.iloc[-1])} el {_f(serie.index[-1])}, {_pcts(serie.iloc[-1] / prev - 1)} sobre la mediana de los {v} días previos al cambio ({_clp(prev)})."
                                  + (f" Cambio registrado: {nota}." if nota else ""),
                                  "Seguir el retorno en GA4 los próximos días." if nota else "Confirmar en el historial de cambios quién y por qué cambió el presupuesto; si no fue intencional, revertir hoy.",
                                  arch[f"{plat}_diario"], corto=f"{_clp(prev)} a {_clp(serie.iloc[-1])} por día"))
            elif q is not None:
                nota = _cambio_registrado(config, camp, q)
                antes, despues = serie[serie.index < q], serie[serie.index >= q]
                gp = s["gasto"][plat]
                vg = s["ga4_ventas"][plat]
                g_antes, g_desp = gp[gp.index < q].mean(), gp[gp.index >= q].mean()
                v_antes, v_desp = vg[vg.index < q].mean(), vg[vg.index >= q].mean()
                n = len(despues)
                extra_camp = (despues.mean() - antes.mean()) * n
                extra_gasto = (g_desp - g_antes) * n
                extra_ventas = (v_desp - v_antes) * n
                marginal = extra_gasto / extra_ventas if extra_ventas > 0.5 else None
                tope = cpa_obj * u["cpa_vs_objetivo"]
                con_retorno = marginal is not None and marginal <= tope
                # Dentro de la plataforma: qué ganó esta campaña por sí sola y qué perdieron las demás
                pc = por_campana(d, s, plat, q, u["cuadre_plataforma_ga4"])
                yo = pc["campanas"][camp]
                propias = yo["extra_minimo"]
                costo_propio = extra_camp / propias if propias > 0.5 else None
                retorno_propio = costo_propio is not None and costo_propio <= tope
                otras = {c: x["variacion_reportada"] for c, x in pc["campanas"].items() if c != camp}
                peor = min(otras, key=otras.get) if otras else None
                perdida = -otras[peor] if peor is not None and otras[peor] <= -1 else 0.0
                como = ("dato de la plataforma, que cuadra con GA4" if pc["cuadra_despues"]
                        else f"cota inferior: GA4 respalda al menos {_num(yo['ga4_minimo'], 0)} de las {_num(yo['reportadas'], 0)} compras que reporta la campaña")
                texto_propio = (f" Dentro de {plat.capitalize()}: {camp} pasó de {_num(yo['dia_antes'], 2)} a {_num(yo['dia_despues_minimo'], 2)} ventas por día "
                                f"({'+' if propias > 0 else ''}{_num(propias, 1)} ventas; {como})"
                                + (f", a {_clp(costo_propio)} por venta adicional" if costo_propio else "")
                                + (f"; en el mismo período {peor} perdió {_num(perdida, 1)}." if perdida else "."))
                texto_marg = f"costo por venta adicional {_clp(marginal)}" if marginal else "sin ventas adicionales en GA4"
                cifras = {"fecha_quiebre": str(q.date()), "gasto_dia_antes": round(antes.mean()), "gasto_dia_despues": round(despues.mean()),
                          "gasto_extra": round(extra_gasto), "gasto_extra_campana": round(extra_camp), "ventas_extra_ga4": round(extra_ventas, 1),
                          "ventas_propias_extra": round(propias, 1), "costo_venta_adicional_propia": round(costo_propio) if costo_propio else None,
                          "ga4_minimo_campana": round(yo["ga4_minimo"]), "reportadas_campana": round(yo["reportadas"]),
                          "campana_que_cae": peor if perdida else None, "ventas_perdidas_otra": round(perdida, 1)}
                detalle = (f"Gasto diario {_clp(antes.mean())} antes del {_f(q)} y {_clp(despues.mean())} desde entonces ({_pcts(despues.mean() / antes.mean() - 1)}): "
                           f"la campaña gastó {_clp(extra_camp)} más que a su nivel previo en {n} días. "
                           f"A nivel de {plat.capitalize()} (GA4 no separa campañas) el gasto subió {_clp(extra_gasto)} y las ventas GA4 pasaron de {_num(v_antes, 2)} a {_num(v_desp, 2)} por día "
                           f"({'+' if extra_ventas > 0 else ''}{_num(extra_ventas, 1)} ventas), {texto_marg}.{texto_propio}" + (f" Cambio registrado: {nota}." if nota else ""))
                if con_retorno:
                    nivel, titulo = ("info" if nota else "media"), f"{camp}: más gasto desde el {_f(q)}, por ahora con retorno en GA4"
                    accion = "Mantener mientras el costo por venta adicional siga bajo el objetivo."
                    corto = f"{_clp(extra_camp)} de gasto extra y +{_num(extra_ventas, 1)} ventas en GA4"
                elif retorno_propio and perdida:
                    # La campaña sí vendió más; el total de la plataforma no subió porque otra campaña cayó
                    nivel = "info" if nota else "alta"
                    titulo = f"{camp}: su gasto extra sí vendió, pero {peor} cayó y {plat.capitalize()} no vende más en GA4"
                    accion = (f"No recortar {camp} por el total de la plataforma: con la cota de GA4, su venta adicional cuesta {_clp(costo_propio)}. "
                              f"Revisar {peor} y financiar {camp} con ese presupuesto, sin subir el total de {plat.capitalize()}.")
                    corto = f"+{_num(propias, 1)} ventas propias a {_clp(costo_propio)} cada una; {peor} perdió {_num(perdida, 1)}"
                else:
                    nivel = "critica" if (marginal is None or marginal > 3 * cpa_obj) else "alta"
                    titulo = f"{camp}: más gasto desde el {_f(q)} sin más ventas en GA4"
                    accion = (f"Volver {camp} a su nivel previo (~{_clp(antes.mean())}/día) salvo que GA4 muestre retorno."
                              + (f" Revisar si le está quitando ventas a {peor}." if perdida else ""))
                    corto = (f"{_clp(extra_camp)} de gasto extra y {'+' if extra_ventas > 0 else ''}{_num(extra_ventas, 1)} ventas en GA4"
                             + (f"; lo que ganó lo perdió {peor}" if perdida and propias > 0 else ""))
                al.append(_alerta(f"cambio_nivel_{camp}", nivel, titulo + (" (cambio registrado)" if nota else ""), detalle, accion,
                                  f"{arch[f'{plat}_diario']}, {arch['ga4']}", cifras, corto=corto))
            else:
                # Mismo detector con el signo invertido: gasto sostenido bajo base * (1 - umbral) hasta hoy
                qb = _quiebre(-serie, -base, -u.get("caida_nivel_gasto", 0.40))
                if qb is not None:
                    nota = _cambio_registrado(config, camp, qb)
                    antes, despues = serie[serie.index < qb], serie[serie.index >= qb]
                    al.append(_alerta(f"caida_gasto_{camp}", "info" if nota else "media", f"{camp} bajó su gasto desde el {_f(qb)}" + (" (cambio registrado)" if nota else ""),
                                      f"Gasto diario {_clp(antes.mean())} antes del {_f(qb)} y {_clp(despues.mean())} desde entonces ({_pcts(despues.mean() / antes.mean() - 1)})."
                                      + (f" Cambio registrado: {nota}." if nota else ""),
                                      "Sin acción: cambio planificado." if nota else "Si no fue una decisión, revisar presupuesto, pujas, anuncios rechazados o si otra campaña le está quitando impresiones.",
                                      arch[f"{plat}_diario"], {"fecha_quiebre": str(qb.date())}, corto=f"{_clp(antes.mean())} a {_clp(despues.mean())} por día"))

    # 3. Cuadre plataforma vs GA4
    for plat in s["conv_plat"].columns:
        cp, cg = s["conv_plat"][plat], s["ga4_ventas"][plat]
        r7 = cp.tail(v).sum() / cg.tail(v).sum() if cg.tail(v).sum() else math.inf
        r_ini = cp.head(v).sum() / cg.head(v).sum() if cg.head(v).sum() else math.inf
        veces = lambda r: "sin ventas en GA4" if math.isinf(r) else f"{_num(r, 2)}x"
        imposibles = [x for x in s["dias"] if cp[x] > s["ga4_total_sitio"][x]]
        if (r7 > u["cuadre_plataforma_ga4"] and cp.tail(v).sum() >= 3) or imposibles:
            # desde cuándo diverge: primer día desde el cual la plataforma reporta más que GA4 todos los días
            dif = (cp - cg)
            desde = None
            for x in s["dias"]:
                if (dif[dif.index >= x] > 0).all():
                    desde = x
                    break
            desde_txt = f" Desde el {_f(desde)}, la plataforma reporta más que GA4 todos los días." if desde is not None else ""
            imp_txt = (f" El {', '.join(_f(x) for x in imposibles)} la plataforma reportó más compras ({', '.join(str(int(cp[x])) for x in imposibles)}) que las que GA4 registró ese día en TODO el sitio, "
                       f"sumando todas las fuentes ({', '.join(str(int(s['ga4_total_sitio'][x])) for x in imposibles)}). "
                       "La comparación de un día puntual es indicativa (las plataformas fechan la compra el día del clic o la visualización); la prueba es la diferencia acumulada.") if imposibles else ""
            # dónde se concentra el exceso: la campaña cuyas compras reportadas más subieron desde que no cuadra
            ini_tramo = desde if desde is not None and desde > s["dias"][0] else s["dias"][-min(v, len(s["dias"]))]
            pc = por_campana(d, s, plat, ini_tramo, u["cuadre_plataforma_ga4"])
            foco = max(pc["campanas"], key=lambda c: pc["campanas"][c]["variacion_reportada"]) if pc["campanas"] else None
            foco_txt, accion_foco, cif_foco = "", "", {}
            if foco is not None and not pc["cuadra_despues"] and pc["campanas"][foco]["variacion_reportada"] > 0:
                x = pc["campanas"][foco]
                foco_txt = (f" El exceso se concentra en {foco}: reporta {_num(x['reportadas'], 0)} compras desde el {_f(ini_tramo)} y GA4 respalda al menos {_num(x['ga4_minimo'], 0)} "
                            f"(las {_num(pc['ga4_despues'], 0)} ventas GA4 de {plat.capitalize()} menos las compras de las demás campañas).")
                cif_foco = {"campana_foco": foco, "foco_reportadas": round(x["reportadas"]), "foco_ga4_minimo": round(x["ga4_minimo"]), "foco_doble_conteo": x["doble_conteo"]}
                if x["doble_conteo"]:
                    foco_txt += (f" Todas sus cifras diarias desde esa fecha son pares y, contando la mitad ({_num(x['mitad'], 0)}), {plat.capitalize()} vuelve a cuadrar con GA4: "
                                 "el patrón es el de una compra registrada dos veces.")
                    accion_foco = f" En {foco}, revisar primero si el evento de compra se registra dos veces (píxel y API de conversiones sin deduplicar, o evento duplicado)."
            al.append(_alerta(f"cuadre_{plat}", "critica" if imposibles else "alta",
                              f"{plat.capitalize()} reporta más ventas que GA4",
                              f"Últimos {v} días: {int(cp.tail(v).sum())} en plataforma vs {int(cg.tail(v).sum())} en GA4 ({veces(r7)}). Primeros {v} días: {veces(r_ini)}.{desde_txt}{foco_txt}{imp_txt}",
                              "Decidir presupuesto con GA4, no con la plataforma. Revisar ventana de atribución, conversiones por visualización y si se cuentan clientes que ya compraban." + accion_foco,
                              f"{arch[f'{plat}_diario']}, {arch['ga4']}",
                              {"plataforma_7d": int(cp.tail(v).sum()), "ga4_7d": int(cg.tail(v).sum()), "ratio_7d": None if math.isinf(r7) else round(r7, 2), **cif_foco},
                              corto=f"{int(cp.tail(v).sum())} compras según la plataforma, {int(cg.tail(v).sum())} según GA4 (últimos {v} días)"))
    # campaña individual mayor que su plataforma en GA4
    for plat, df, col in (("meta", d.meta, "compras"), ("google", d.google, "conversiones_compra")):
        piv = df.pivot_table(index="fecha", columns="campaña", values=col, aggfunc="sum").reindex(s["dias"], fill_value=0)
        for camp in piv.columns:
            dias_mayor = [x for x in s["dias"] if piv.loc[x, camp] > s["ga4_ventas"][plat][x]]
            if len(dias_mayor) >= 3:
                al.append(_alerta(f"campana_mayor_ga4_{camp}", "alta", f"{camp} reporta más ventas que todo {plat.capitalize()} en GA4",
                                  f"Ocurre en {len(dias_mayor)} días (campaña vs GA4 de toda la plataforma): "
                                  + ", ".join(f"{_f(x)} ({int(piv.loc[x, camp])} vs {int(s['ga4_ventas'][plat][x])})" for x in dias_mayor) + ".",
                                  "No usar las compras de esta campaña para decidir presupuesto hasta cuadrar la atribución.",
                                  f"{arch[f'{plat}_diario']}, {arch['ga4']}", corto=f"pasa en {len(dias_mayor)} días"))

    # 4. Medición: sesiones GA4 por clic (UTM rotas) y evento de compra caído
    for plat in s["clics"].columns:
        ratio = (s["ga4_sesiones"][plat] / s["clics"][plat].replace(0, pd.NA)).astype(float)
        med = ratio.iloc[:-1].median() if len(ratio) > 1 else ratio.median()
        hoy = ratio.iloc[-1]
        if pd.notna(hoy) and pd.notna(med) and med and hoy < med * (1 - u["sesiones_por_clic_desvio"]):
            al.append(_alerta(f"medicion_{plat}", "critica", f"Posible quiebre de medición en {plat.capitalize()}",
                              f"Sesiones GA4 por clic el {_f(ratio.index[-1])}: {_num(hoy, 2)} vs mediana de los días previos {_num(med, 2)}. Los clics llegan a la plataforma pero GA4 no los ve como sesiones de esa fuente.",
                              "Revisar UTM y etiquetado antes de tomar decisiones con GA4; las ventas pueden estar cayendo en otra fuente.", f"{arch[f'{plat}_diario']}, {arch['ga4']}",
                              corto=f"{_num(hoy, 2)} sesiones por clic vs {_num(med, 2)}"))
    n_sin = u.get("dias_sin_compras_sitio", 2)
    tot, ses = s["ga4_total_sitio"], s["ga4_sesiones_sitio"]
    if len(tot) >= n_sin + 3 and tot.tail(n_sin).sum() == 0 and ses.tail(n_sin).sum() > 0 and tot.iloc[:-n_sin].tail(v).mean() >= 2:
        ceros = int((tot[::-1] == 0).cumprod().sum())
        al.append(_alerta("sin_compras_ga4", "critica", f"GA4 no registra compras en todo el sitio hace {ceros} días",
                          f"Desde el {_f(tot.index[-ceros])} GA4 marca 0 compras en todas las fuentes, con {_num(ses.tail(n_sin).mean(), 0)} sesiones por día. Antes venía en {_num(tot.iloc[:-ceros].tail(v).mean(), 1)} compras por día.",
                          "Revisar hoy el evento de compra en GA4, el checkout y el medio de pago del sitio. Mientras tanto, las ventas de GA4 no sirven para decidir.",
                          arch["ga4"], corto=f"{ceros} días en 0"))

    # 5. CPA GA4 vs objetivo y proyección
    vm = m["ventas"]
    # Con pocos días de datos un costo por venta alto no dice nada: se espera a tener una base mínima
    base_suficiente = m["dias_transcurridos"] >= u.get("dias_minimos_para_evaluar", 5)
    if base_suficiente and vm["cpa_7d"] > cpa_obj * u["cpa_vs_objetivo"]:
        al.append(_alerta("cpa", "alta", "Costo por venta (GA4) sobre el objetivo",
                          f"Últimos {v} días: {_clp(vm['cpa_7d'])} por venta vs {_clp(cpa_obj)} objetivo ({_pcts(vm['cpa_7d'] / cpa_obj - 1)}). Mes: {_clp(vm['cpa_mes'])}. Primeros {v} días: {_clp(vm['cpa_inicio'])}.",
                          "Mover presupuesto desde lo que no vende en GA4 hacia marca y retargeting.", arch["ga4"],
                          corto=f"{_clp(vm['cpa_7d'])} en 7 días vs {_clp(cpa_obj)}"))
    pr = vm["proyecciones"]
    esc = [pr[k]["ventas"] for k in ("presupuesto_cpa_7d", "presupuesto_cpa_mes", "presupuesto_cpa_inicio")]
    nivel = "alta" if (base_suficiente and pr["presupuesto_cpa_7d"]["ventas"] < vm["objetivo"]) else "info"
    falt = (f" Faltan {_num(vm['ventas_faltantes'], 0)} ventas con {_clp(m['pacing']['total']['restante'])}: el costo por venta no puede superar {_clp(vm['cpa_maximo_para_objetivo'])}."
            if vm["ventas_faltantes"] and vm["cpa_maximo_para_objetivo"] and vm["cpa_maximo_para_objetivo"] > 0 else "")
    al.append(_alerta("proyeccion", nivel, "Proyección de ventas al cierre (GA4)",
                      f"Van {_num(vm['ventas_ga4'], 0)} ventas pagadas (esperado a hoy {_num(vm['esperadas_a_hoy'], 0)}, objetivo {vm['objetivo']}). "
                      f"Sin tocar nada: ~{_num(pr['sin_tocar']['ventas'], 0)} ventas gastando {_clp(pr['sin_tocar']['gasto'])}. "
                      f"Respetando presupuesto: entre ~{_num(min(esc), 0)} y ~{_num(max(esc), 0)} (con el CPA de los últimos {v} días: ~{_num(pr['presupuesto_cpa_7d']['ventas'], 0)}).{falt}",
                      "Usar el rango respetando presupuesto como compromiso; no proyectar efecto de eventos sin datos del año anterior.", arch["ga4"],
                      corto=f"{_num(min(esc), 0)} a {_num(max(esc), 0)} ventas respetando el presupuesto (objetivo {vm['objetivo']})"))

    # 6. CPA de plataforma por campaña (últimos días)
    hay_cuadre_malo = {a["id"].split("_")[1] for a in al if a["id"].startswith("cuadre_")}
    for plat, df, gcol, ccol in (("google", d.google, "costo_clp", "conversiones_compra"), ("meta", d.meta, "importe_gastado_clp", "compras")):
        ult = df[df.fecha > corte - pd.Timedelta(days=v)]
        agg = ult.groupby("campaña")[[gcol, ccol]].sum()
        for camp, r in agg.iterrows():
            cpa_c = r[gcol] / r[ccol] if r[ccol] else math.inf
            # Solo se evalúa si la campaña ya gastó lo suficiente como para esperar ventas
            if cpa_c > cpa_obj * u["cpa_campana_vs_objetivo"] and r[gcol] >= cpa_obj * u["cpa_campana_vs_objetivo"]:
                aviso = " Ojo: dato de plataforma, que en esta plataforma no cuadra con GA4." if plat in hay_cuadre_malo else " La plataforma cuadra con GA4, el dato es confiable."
                al.append(_alerta(f"cpa_campana_{camp}", "alta", f"{camp}: costo por venta muy sobre el objetivo",
                                  f"Últimos {v} días: {_clp(r[gcol])} gastados, {int(r[ccol])} conversiones" + (f", {_clp(cpa_c)} por venta ({_num(cpa_c / cpa_obj, 1)}x el objetivo)." if r[ccol] else ".") + aviso,
                                  ("Bajar su presupuesto y revisar los términos de búsqueda que gastan sin vender." if plat == "google"
                                   else "Bajar su presupuesto hasta renovar creatividades o audiencia."), arch[f"{plat}_diario"],
                                  corto=(f"{_clp(cpa_c)} por venta en 7 días" if r[ccol] else f"0 ventas con {_clp(r[gcol])} en 7 días") + (", dato de plataforma" if plat in hay_cuadre_malo else "")))

    # 7. Fatiga en prospección (Meta)
    patron = config.get("patron_retargeting", "retargeting").lower()
    for camp, sub in d.meta.groupby("campaña"):
        if patron in camp.lower() or len(sub) <= v:
            continue
        sub = sub.sort_values("fecha")
        ini, fin_ = sub.head(v), sub.tail(v)
        frec = fin_.frecuencia.mean()
        ctr_i = ini.clics_enlace.sum() / ini.impresiones.sum()
        ctr_f = fin_.clics_enlace.sum() / fin_.impresiones.sum()
        cpm_i = ini.importe_gastado_clp.sum() / ini.impresiones.sum() * 1000
        cpm_f = fin_.importe_gastado_clp.sum() / fin_.impresiones.sum() * 1000
        if frec > u["frecuencia_prospeccion"] and ctr_f < ctr_i * (1 - u["caida_ctr"]):
            al.append(_alerta(f"fatiga_{camp}", "alta", f"{camp}: audiencia saturada y anuncios desgastados",
                              f"Frecuencia {_num(sub.frecuencia.iloc[0], 2)} el {_f(sub.fecha.iloc[0])} y {_num(sub.frecuencia.iloc[-1], 2)} el {_f(sub.fecha.iloc[-1])}; "
                              f"alcance diario {_num(sub.alcance.iloc[0], 0)} a {_num(sub.alcance.iloc[-1], 0)}; CTR {_pct(ctr_i, 2)} a {_pct(ctr_f, 2)}; "
                              f"CPM {_clp(cpm_i)} a {_clp(cpm_f)}.",
                              "Renovar creatividades y ampliar o cambiar la audiencia; bajar presupuesto hasta que el CTR se recupere.", arch["meta_diario"],
                              corto=f"frecuencia {_num(sub.frecuencia.iloc[-1], 2)}, CTR {_pct(ctr_i, 2)} a {_pct(ctr_f, 2)}"))

    # 8. Términos de búsqueda sin conversión
    if d.terminos is not None:
        t = d.terminos.copy()
        malos = t[(t.conversiones == 0) & (t.costo_clp > cpa_obj * u["termino_sin_conversion_vs_cpa"])].sort_values("costo_clp", ascending=False)
        if len(malos):
            for camp, sub in malos.groupby("campaña"):
                total_camp = d.google[d.google["campaña"] == camp].costo_clp.sum()
                al.append(_alerta(f"terminos_{camp}", "alta", f"{camp}: términos que gastan sin vender",
                                  f"{len(sub)} términos sin conversiones suman {_clp(sub.costo_clp.sum())} ({_pct(sub.costo_clp.sum() / total_camp, 0)} del gasto de la campaña en el período): "
                                  + "; ".join(f"\"{r.termino_busqueda}\" {_clp(r.costo_clp)}" for r in sub.itertuples()) + ".",
                                  "Agregar como negativas; dejar solo términos con intención de compra en concordancia exacta o de frase.", arch["google_terminos"],
                                  corto=f"{_clp(sub.costo_clp.sum())} en {len(sub)} términos sin ventas"))

    # 9. PMax tomando búsquedas de marca
    if d.pmax is not None:
        marcas = [normalizar(x) for x in config.get("terminos_marca", [])]
        es_marca = d.pmax.categoria.map(lambda c: any(mk in normalizar(c) for mk in marcas))
        conv_marca, conv_tot = d.pmax[es_marca].conversiones.sum(), d.pmax.conversiones.sum()
        share = conv_marca / conv_tot if conv_tot else 0
        patron_marca = config.get("patron_campana_marca", "marca").lower()
        bm = d.google[d.google["campaña"].str.lower().str.contains(patron_marca) & d.google.tipo.str.lower().str.contains("search")]
        bm_d = bm.groupby("fecha")[["impresiones", "conversiones_compra"]].sum().reindex(s["dias"], fill_value=0)
        imp_i, imp_f = bm_d.impresiones.head(v).mean(), bm_d.impresiones.tail(v).mean()
        if share > u["marca_en_pmax"]:
            caida = imp_f / imp_i - 1 if imp_i else 0
            nivel = "alta" if caida < -u["caida_impresiones_marca"] else "media"
            clics_marca = d.pmax[es_marca].clics.sum()
            al.append(_alerta("marca_en_pmax", nivel, "PMax se está quedando con las búsquedas de la marca",
                              f"{int(conv_marca)} de {int(conv_tot)} conversiones de PMax ({_pct(share, 0)}) y {_num(clics_marca, 0)} de {_num(d.pmax.clics.sum(), 0)} clics de búsqueda vienen de categorías de marca. "
                              f"Search de marca: impresiones diarias {_num(imp_i, 0)} (primeros {v} días) a {_num(imp_f, 0)} (últimos {v}), {_pcts(caida)}; "
                              f"conversiones {int(bm_d.conversiones_compra.head(v).sum())} a {int(bm_d.conversiones_compra.tail(v).sum())}.",
                              "Excluir la marca en PMax (lista de exclusión de marca) y devolver presupuesto a Search de marca.",
                              f"{arch['google_pmax_insights']}, {arch['google_diario']}",
                              corto=f"{_pct(share, 0)} de sus conversiones son de marca; impresiones de Search marca {_pcts(caida)} entre los primeros y los últimos {v} días"))

    # 10. Ticket real vs plan
    if vm["ventas_ga4"] >= u.get("ventas_minimas_para_ticket", 10) and vm["ticket_real"] and abs(vm["ticket_real"] / vm["ticket_plan"] - 1) > u["ticket_desvio"]:
        al.append(_alerta("ticket", "media", "Ticket promedio real distinto al del plan",
                          f"GA4 (medios pagados): {_clp(vm['ticket_real'])} vs {_clp(vm['ticket_plan'])} del plan ({_pcts(vm['ticket_real'] / vm['ticket_plan'] - 1)}). "
                          f"Con {vm['objetivo']} ventas se llegaría a {_clp(vm['objetivo'] * vm['ticket_real'])} y no a {_clp(vm['objetivo'] * vm['ticket_plan'])}. ROAS GA4: {_num(vm['roas'], 2)}.",
                          "Informar al cliente; revisar si conviene empujar packs o productos de mayor valor.", arch["ga4"],
                          corto=f"{_clp(vm['ticket_real'])} vs {_clp(vm['ticket_plan'])}"))

    # 11. Señal de demanda (todo el sitio, incluido lo que no depende de la pauta)
    def tasa(vs, ss):
        return vs.sum() / ss.sum() if ss.sum() else 0
    if len(s["dias"]) >= 2 * v:
        t_sit_a = tasa(s["ga4_total_sitio"].iloc[-2 * v:-v], s["ga4_sesiones_sitio"].iloc[-2 * v:-v])
        t_sit_b = tasa(s["ga4_total_sitio"].tail(v), s["ga4_sesiones_sitio"].tail(v))
        t_np_a = tasa(s["ga4_no_pagado_ventas"].iloc[-2 * v:-v], s["ga4_no_pagado_sesiones"].iloc[-2 * v:-v])
        t_np_b = tasa(s["ga4_no_pagado_ventas"].tail(v), s["ga4_no_pagado_sesiones"].tail(v))
        if t_sit_a and t_sit_b < t_sit_a * (1 - u["caida_conversion_sitio"]):
            prox = [ev for ev in config.get("eventos", []) if 0 < (pd.Timestamp(ev["inicio"]) - corte).days <= ev.get("dias_previos_alerta", 10)]
            causa = (f" Faltan {(pd.Timestamp(prox[0]['inicio']) - corte).days} días para {prox[0]['nombre']}: es consistente con clientes esperando el evento, pero es una hipótesis."
                     if prox else "")
            n_np = int(s["ga4_no_pagado_ventas"].tail(v).sum())
            al.append(_alerta("demanda", "media", "Baja la tasa de conversión de todo el sitio",
                              f"Tasa de conversión del sitio: {_pct(t_sit_a, 3)} (7 días previos) a {_pct(t_sit_b, 3)} (últimos 7), {_pcts(t_sit_b / t_sit_a - 1)}. "
                              f"Fuentes sin pauta: {_pct(t_np_a, 3)} a {_pct(t_np_b, 3)}, con sesiones estables ({_num(s['ga4_no_pagado_sesiones'].iloc[-2 * v:-v].mean(), 0)} y {_num(s['ga4_no_pagado_sesiones'].tail(v).mean(), 0)} por día). "
                              f"Muestra chica ({n_np} compras sin pauta en 7 días): es una señal, no una prueba.{causa}"
                              + (" Se confirma o se descarta con la misma semana del año anterior." if prox else ""),
                              "No empujar gasto de captación en días de baja demanda; guardar presupuesto para el evento y alimentar audiencias de retargeting.", arch["ga4"],
                              corto=f"{_pct(t_sit_a, 3)} a {_pct(t_sit_b, 3)} en 7 días"))

    # 11b. Evento en curso o próximo: ¿ya se nota en el sitio? Se mira con datos de este año, sin suponer el efecto
    n_ev = u.get("evento_dias_recientes", 2)
    for ev in config.get("eventos", []):
        ini_e, fin_e = pd.Timestamp(ev["inicio"]), pd.Timestamp(ev["fin"])
        if not (ini_e - pd.Timedelta(days=u.get("evento_dias_vigilancia", 5)) <= corte <= fin_e) or len(s["dias"]) < v + n_ev:
            continue
        tot, ses = s["ga4_total_sitio"], s["ga4_sesiones_sitio"]
        t_rec, t_base = tasa(tot.tail(n_ev), ses.tail(n_ev)), tasa(tot.iloc[-(v + n_ev):-n_ev], ses.iloc[-(v + n_ev):-n_ev])
        if not t_base:
            continue
        cifra = f"{_pct(t_base, 3)} (los {v} días previos) a {_pct(t_rec, 3)} (últimos {n_ev} días), {_pcts(t_rec / t_base - 1)}"
        if t_rec >= t_base * (1 + u.get("evento_alza", 0.50)) and tot.tail(n_ev).sum() >= 4:
            antes = corte < ini_e
            al.append(_alerta("evento_demanda", "alta", f"{ev['nombre']} ya se nota en el sitio" + (", antes de su primer día (adelanto)" if antes else ""),
                              f"Tasa de conversión de todo el sitio en GA4: {cifra}. " + (f"El evento parte el {_f(ini_e)}: las compras subieron antes." if antes else f"El evento partió el {_f(ini_e)}."),
                              "Pasar hoy a los montos de la etapa del evento en las campañas con costo por venta bajo el objetivo, y seguir el dato día a día.",
                              arch["ga4"], {"tasa_base": round(t_base, 5), "tasa_reciente": round(t_rec, 5), "adelanto": antes}, corto=f"conversión {_pcts(t_rec / t_base - 1)} en {n_ev} días"))
        elif corte >= ini_e + pd.Timedelta(days=n_ev - 1) and t_rec < t_base * (1 + u.get("evento_semana_previa", 0.15)):
            al.append(_alerta("evento_sin_alza", "alta", f"{ev['nombre']} empezó y la conversión del sitio no sube",
                              f"Tasa de conversión de todo el sitio en GA4: {cifra}. El evento partió el {_f(ini_e)}.",
                              "No liberar la reserva del evento: volver a los montos previos y revisar con el cliente la oferta, los precios y el sitio.",
                              arch["ga4"], {"tasa_base": round(t_base, 5), "tasa_reciente": round(t_rec, 5)}, corto=f"conversión {_pcts(t_rec / t_base - 1)} en {n_ev} días"))

    # 12. Evento y año anterior
    if m["reparto_evento"]:
        al.append(comparar_anio_anterior(d, config, s, m))

    al.sort(key=lambda a: NIVELES[a["nivel"]])
    return al


def comparar_anio_anterior(d: Datos, config: dict, s: dict, m: dict) -> dict:
    """Alerta del evento: qué se sabe (fechas), qué falta (año anterior) o qué dijo el año anterior (alza, adelanto, pausa, cola)."""
    r = m["reparto_evento"]
    archivo = config.get("archivo_anio_anterior", "")
    ant = r.get("anio_anterior")
    fa = lambda x: pd.Timestamp(x).strftime("%d/%m/%Y")
    fechas = f"{r['evento']}: del {_f(r['inicio_evento'])} al {_f(r['fin_evento'])}" + (f" ({r['fuente']})" if r.get("fuente") else "")
    if ant is None or not ant.get("completo"):
        ev = next(e for e in config["eventos"] if e["nombre"] == r["evento"])
        aa = ev.get("anio_anterior") or {}
        ini_aa = pd.Timestamp(aa["inicio"]) if aa.get("inicio") else pd.Timestamp(ev["inicio"]) - pd.Timedelta(days=364)
        fin_aa = ini_aa + pd.Timedelta(days=r["dias_evento"] - 1)
        desde, hasta = ini_aa - pd.Timedelta(days=21), fin_aa + pd.Timedelta(days=2)
        falta = "El archivo del año anterior no cubre ese rango completo. " if ant is not None else ""
        return _alerta("anio_anterior", "media", f"Falta el año anterior para estimar {r['evento']}",
                       f"{fechas}. El mismo evento del año anterior fue del {fa(ini_aa)} al {fa(fin_aa)}: otras fechas de calendario, mismos días de la semana. {falta}"
                       f"Sin esos datos no se sabe cuánto suben las ventas de esta tienda en el evento, qué día parte el alza (si hay adelanto) ni si la baja de los días previos se repite cada año. "
                       "Por eso no se proyecta el efecto del evento ni se propone un reparto del saldo entre los días previos y el evento.",
                       f"Exportar de GA4 las compras por día y fuente del {fa(desde)} al {fa(hasta)} y guardarlas como {archivo}. Con ese archivo el sistema calcula el alza, el día en que parte y el reparto del saldo. "
                       "Confirmar con el cliente si la tienda tendrá oferta y desde qué día.",
                       archivo, {"evento_anio_anterior": [str(ini_aa.date()), str(fin_aa.date())], "pedir": [str(desde.date()), str(hasta.date())]},
                       corto=f"{r['evento']} del {_f(r['inicio_evento'])} al {_f(r['fin_evento'])}; el año anterior fue del {_f(ini_aa)} al {_f(fin_aa)}")
    previa = {"pausa": f"hubo pausa antes del evento ({_pcts(ant['previa_ratio'] - 1)})", "adelanto": f"las ventas ya venían sobre la base ({_pcts(ant['previa_ratio'] - 1)})",
              "sin cambio": f"sin cambio relevante ({_pcts(ant['previa_ratio'] - 1)})"}[ant["previa_lectura"]]
    if ant["inicio_alza"] is None:
        alza = "Ningún día superó la base en forma sostenida: el año anterior el evento no movió las ventas pagadas."
    elif ant["adelanto_dias"] > 0:
        alza = f"El alza partió el {fa(ant['inicio_alza'])}, {ant['adelanto_dias']} {'día' if ant['adelanto_dias'] == 1 else 'días'} antes del primer día del evento: hubo adelanto."
    else:
        alza = f"El alza partió el {fa(ant['inicio_alza'])}" + (", el primer día del evento: no hubo adelanto." if ant["inicio_alza"] == ant["inicio"] else ", con el evento ya empezado.")
    cola = ("" if ant["cola_ratio"] is None else
            f" Después del último día: {_num(ant['cola_dia'], 1)} por día (x{_num(ant['cola_ratio'], 2)}): " + ("el alza siguió después del evento." if ant["cola_ratio"] >= 1 + config["umbrales"].get("evento_alza", 0.50) else "el alza terminó con el evento."))
    semana = ""
    if ant.get("misma_semana_ratio") is not None:
        semana = (f" En la semana equivalente a la que acaba de pasar ({_f(ant['misma_semana'][0])} al {fa(ant['misma_semana'][1])}) las ventas pagadas variaron {_pcts(ant['misma_semana_ratio'] - 1)} "
                  "respecto de su semana previa.")
    reparto = (f" Reparto del saldo según el año anterior: {_pct(r['peso_evento'], 0)} en los días del evento ({_clp(r['diario_previo'])}/día antes y {_clp(r['diario_evento'])}/día durante)."
               if r["origen_peso"] == "año anterior" else "")
    return _alerta("anio_anterior", "info", f"{r['evento']} del año anterior: ventas x{_num(ant['factor'], 2)} durante el evento",
                   f"{fechas}. Año anterior: del {fa(ant['inicio'])} al {fa(ant['fin'])}. Base ({_f(ant['base_desde'])} al {fa(ant['base_hasta'])}): {_num(ant['base_dia'], 1)} ventas pagadas por día. "
                   f"Semana previa: {_num(ant['previa_dia'], 1)} por día, {previa}. {alza} Durante el evento: {_num(ant['evento_dia'], 1)} por día (x{_num(ant['factor'], 2)}; "
                   f"por día: {', '.join('x' + _num(f, 2) for f in ant['factores_por_dia'])}).{cola}{semana}{reparto} "
                   "El factor describe a esta tienda el año anterior, con la oferta y la inversión de entonces: no es una proyección de este año.",
                   "Usar el reparto y el día de inicio del año anterior como punto de partida, y corregir con el dato diario de este año: un año no garantiza el siguiente.",
                   archivo, {"factor": round(ant["factor"], 2), "adelanto_dias": ant["adelanto_dias"], "previa": ant["previa_lectura"], "peso_evento": round(r["peso_evento"], 2)},
                   corto=f"x{_num(ant['factor'], 2)} en el evento; " + ("sin alza sostenida" if ant["inicio_alza"] is None else (f"el alza partió {ant['adelanto_dias']} días antes" if ant["adelanto_dias"] else "sin adelanto")))
