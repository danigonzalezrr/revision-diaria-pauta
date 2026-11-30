"""Tests: cada cifra clave del motor se recalcula aquí por un camino independiente (pandas directo
sobre los CSV), para que un error en el motor no pase como dato."""
from pathlib import Path

import pandas as pd
import pytest
import yaml

import revisar

BASE = Path(__file__).resolve().parents[1]
CFG = BASE / "config" / "raiz_capilar.yaml"
D = BASE / "datos" / "raiz_capilar"


@pytest.fixture(scope="module")
def r():
    return revisar.ejecutar(str(CFG))


@pytest.fixture(scope="module")
def csv():
    return {
        "g": pd.read_csv(D / "google_ads_diario.csv", parse_dates=["fecha"]),
        "m": pd.read_csv(D / "meta_ads_diario.csv", parse_dates=["fecha"]),
        "a": pd.read_csv(D / "ga4_compras_por_fuente.csv", parse_dates=["fecha"]),
        "t": pd.read_csv(D / "google_terminos_busqueda.csv"),
    }


def ids(r):
    return {a["id"]: a for a in r["alertas"]}


def test_fecha_corte_y_dias(r):
    m = r["metricas"]
    assert m["fecha_corte"] == "2026-11-20"
    assert (m["dias_transcurridos"], m["dias_restantes"], m["dias_mes"]) == (20, 10, 30)


def test_gasto_y_pacing(r, csv):
    gasto = csv["g"].costo_clp.sum() + csv["m"].importe_gastado_clp.sum()
    p = r["metricas"]["pacing"]
    assert p["total"]["gastado"] == gasto == 6_510_864
    assert p["google"]["gastado"] == 3_624_914 and p["meta"]["gastado"] == 2_885_950
    assert p["total"]["esperado"] == pytest.approx(8_000_000 * 20 / 30)
    ult7 = pd.concat([csv["g"].groupby("fecha").costo_clp.sum(), csv["m"].groupby("fecha").importe_gastado_clp.sum()], axis=1).sum(axis=1).tail(7).mean()
    assert p["total"]["ritmo_diario_7d"] == pytest.approx(ult7)
    assert p["total"]["proyeccion_cierre_sin_tocar"] == pytest.approx(gasto + 10 * ult7)
    assert p["total"]["diario_permitido"] == pytest.approx((8_000_000 - gasto) / 10)
    assert str(p["total"]["fecha_agota"].date()) == "2026-11-24"


def test_ventas_ga4_pagadas(r, csv):
    a = csv["a"]
    pag = a[a.fuente_medio.isin(["google / cpc", "facebook / paid"])]
    v = r["metricas"]["ventas"]
    assert v["ventas_ga4"] == pag.compras.sum() == 127
    assert v["por_plataforma"] == {"google": 71, "meta": 56}
    assert v["ticket_real"] == pytest.approx(pag.ingresos_clp.sum() / 127)
    assert v["ventas_faltantes"] == 23
    assert v["cpa_maximo_para_objetivo"] == pytest.approx((8_000_000 - 6_510_864) / 23)


def test_meta_sobrecuenta_vs_ga4(r, csv):
    m, a = csv["m"], csv["a"]
    fb = a[a.fuente_medio == "facebook / paid"].set_index("fecha").compras
    meta = m.groupby("fecha").compras.sum()
    assert meta[meta.index.day <= 11].sum() == fb[fb.index.day <= 11].sum() == 30
    assert meta[meta.index.day >= 12].sum() == 47 and fb[fb.index.day >= 12].sum() == 26
    total_sitio = a.groupby("fecha").compras.sum()
    assert meta[pd.Timestamp("2026-11-12")] == 14 and total_sitio[pd.Timestamp("2026-11-12")] == 11
    al = ids(r)
    assert al["cuadre_meta"]["nivel"] == "critica"
    assert "cuadre_google" not in al   # Google cuadra con GA4 (73 vs 71)


def test_cambios_de_nivel(r):
    al = ids(r)
    assert al["cambio_nivel_PMax | Catálogo"]["cifras"]["fecha_quiebre"] == "2026-11-09"
    assert al["cambio_nivel_Advantage+ | Shopping"]["cifras"]["fecha_quiebre"] == "2026-11-12"
    assert al["cambio_nivel_PMax | Catálogo"]["cifras"]["gasto_extra"] == 657_927
    assert al["cambio_nivel_Advantage+ | Shopping"]["cifras"]["gasto_extra"] == 461_174
    # Gasto extra de cada campaña por sí sola (distinto del neto de la plataforma)
    assert al["cambio_nivel_PMax | Catálogo"]["cifras"]["gasto_extra_campana"] == 723_444
    assert al["cambio_nivel_Advantage+ | Shopping"]["cifras"]["gasto_extra_campana"] == 445_862
    # Ninguna otra campaña subió de nivel
    assert len([k for k in al if k.startswith("cambio_nivel_")]) == 2


def test_descomposicion_por_campana(r, csv):
    """El total de la plataforma puede esconder que una campaña sube y otra cae: se recalcula aquí campaña por campaña."""
    g, m, a = csv["g"], csv["m"], csv["a"]
    al = ids(r)
    # Meta desde el 12/11: GA4 no separa campañas, así que se acota con las compras de las otras dos
    fb = a[a.fuente_medio == "facebook / paid"].set_index("fecha").compras
    desp = m[m.fecha.dt.day >= 12].groupby("campaña").compras.sum()
    antes = m[m.fecha.dt.day < 12].groupby("campaña").compras.sum()
    adv, pros, ret = "Advantage+ | Shopping", "Prospección | Broad", "Retargeting | 7 días"
    minimo = fb[fb.index.day >= 12].sum() - desp[pros] - desp[ret]
    assert (desp[adv], minimo) == (36, 15)
    gasto = m[m["campaña"] == adv].set_index("fecha").importe_gastado_clp
    extra = (gasto[gasto.index.day >= 12].mean() - gasto[gasto.index.day < 12].mean()) * 9
    propias = (minimo / 9 - antes[adv] / 11) * 9
    c = al[f"cambio_nivel_{adv}"]
    assert c["nivel"] == "alta" and "sí vendió" in c["titulo"] and c["accion"].startswith("No recortar")
    assert c["cifras"]["ga4_minimo_campana"] == 15 and c["cifras"]["reportadas_campana"] == 36
    assert c["cifras"]["ventas_propias_extra"] == round(propias, 1) == 9.3
    assert c["cifras"]["costo_venta_adicional_propia"] == round(extra / propias) == 48_083
    assert c["cifras"]["campana_que_cae"] == pros
    assert c["cifras"]["ventas_perdidas_otra"] == round(-(desp[pros] / 9 - antes[pros] / 11) * 9, 1) == 8.7
    # El exceso de Meta se concentra en Advantage+ y tiene el patrón de compra contada dos veces
    q = al["cuadre_meta"]["cifras"]
    assert (q["campana_foco"], q["foco_reportadas"], q["foco_ga4_minimo"], q["foco_doble_conteo"]) == (adv, 36, 15, True)
    diarias = m[(m["campaña"] == adv) & (m.fecha.dt.day >= 12)].compras
    assert (diarias % 2 == 0).all() and diarias.sum() / 2 + desp[pros] + desp[ret] == 29   # 29 vs 26 en GA4

    # Google desde el 09/11: la plataforma cuadra con GA4, sus conversiones por campaña se usan tal cual
    pm, mk = "PMax | Catálogo", "Search | Marca"
    conv = lambda camp, f: g[(g["campaña"] == camp) & f(g.fecha.dt.day)].conversiones_compra
    propias_pm = (conv(pm, lambda x: x >= 9).mean() - conv(pm, lambda x: x < 9).mean()) * 12
    perdida_mk = -(conv(mk, lambda x: x >= 9).mean() - conv(mk, lambda x: x < 9).mean()) * 12
    c = al[f"cambio_nivel_{pm}"]
    assert c["nivel"] == "critica" and "sin más ventas" in c["titulo"]
    assert c["cifras"]["ventas_propias_extra"] == round(propias_pm, 1) == 8.5
    assert c["cifras"]["costo_venta_adicional_propia"] == round(723_444.5 / propias_pm) == 85_111
    assert (c["cifras"]["campana_que_cae"], c["cifras"]["ventas_perdidas_otra"]) == (mk, round(perdida_mk, 1)) == (mk, 10.5)


def test_terminos_sin_conversion(r, csv):
    t = csv["t"]
    malos = t[(t.campaña == "Search | Genéricas") & (t.conversiones == 0)]
    assert malos.costo_clp.sum() == 970_068
    assert "$970.068" in ids(r)["terminos_Search | Genéricas"]["detalle"]


def test_inconsistencia_terminos_detectada(r):
    al = ids(r)
    a = al["calidad_reportes_no_cuadran_Search | Genéricas"]
    assert "156.154" in a["detalle"] and a["nivel"] == "media"


def test_marca_en_pmax(r):
    a = ids(r)["marca_en_pmax"]
    assert "25 de 41" in a["detalle"]


def test_sin_fuga_de_informacion_futura():
    r9 = revisar.ejecutar(str(CFG), "2026-11-09")
    assert r9["metricas"]["fecha_corte"] == "2026-11-09"
    assert r9["datos"].terminos is None and r9["datos"].pmax is None
    assert r9["datos"].google.fecha.max() == pd.Timestamp("2026-11-09")
    assert "salto_PMax | Catálogo" in ids(r9)


def test_sin_falso_positivo_de_pacing_al_inicio():
    """El 08/11 el gasto iba ~1% sobre el plan: no debe haber alerta de pacing."""
    assert "pacing" not in ids(revisar.ejecutar(str(CFG), "2026-11-08"))


def test_evento_sin_anio_anterior_no_se_inventa_un_reparto(r):
    """Sin archivo del año anterior no se estima el evento ni se reparte el saldo: se dicen las fechas y qué exportar."""
    a = ids(r)["anio_anterior"]
    assert a["nivel"] == "media" and a["cifras"]["evento_anio_anterior"] == ["2025-11-28", "2025-12-01"]
    assert a["cifras"]["pedir"] == ["2025-11-07", "2025-12-03"] and "no se proyecta" in a["detalle"]
    rep = r["metricas"]["reparto_evento"]
    assert rep["origen_peso"] == "sin datos" and rep["peso_evento"] is None and rep["diario_evento"] is None
    assert "falta el año anterior" in ids(r)["pacing"]["accion"] and "$148.914" in ids(r)["pacing"]["accion"]


def test_textos_sin_punto_medio_ni_raya_larga(r):
    from revision.reporte import reporte_html
    from revision.salidas import markdown, slack, slack_texto
    texto = (markdown(r["config"], r["metricas"], r["alertas"], r["novedades"]) + slack_texto(slack(r["config"], r["metricas"], r["alertas"], r["novedades"]))
             + reporte_html(r["config"], r["metricas"], r["alertas"], r["novedades"], r["series"]))
    assert "·" not in texto and "—" not in texto


def test_rango_de_proyeccion_siempre_ordenado():
    """Con corte al 12/11 el CPA reciente es menor que el inicial: el rango no debe salir invertido."""
    from revision.salidas import resumen
    for corte in ("2026-11-12", "2026-11-20"):
        r = revisar.ejecutar(str(CFG), corte)
        linea = [x for x in resumen(r["config"], r["metricas"]) if x.startswith("Cierre")][0]
        import re
        a, b = [int(x.replace(".", "")) for x in re.findall(r"(\d[\d.]*) a (\d[\d.]*) ventas", linea)[0]]
        assert a <= b, linea
