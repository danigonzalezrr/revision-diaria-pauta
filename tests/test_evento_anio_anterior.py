"""El evento se compara con el MISMO EVENTO del año anterior, alineado por día del evento y no por fecha de calendario.
Los datos del año anterior de estas pruebas son inventados: sirven solo para comprobar la lógica (alza, adelanto, pausa,
término y reparto del saldo). El caso no trae datos del año anterior.
"""
from pathlib import Path

import pandas as pd
import pytest

import revisar
from test_fallas_inyectadas import preparar

BF_2025 = pd.Timestamp("2025-11-28")   # viernes; el evento fue del 28/11 al 01/12/2025
RESTANTE = 8_000_000 - 6_510_864


def correr(tmp_path, ventas, desde=-27, hasta=5, config=None):
    """ventas(D) = compras pagadas del día D relativo al primer día del evento del año anterior (D = 0 es el 28/11/2025)."""
    cfg = preparar(tmp_path, config=config)
    filas = []
    for dd in range(desde, hasta + 1):
        f = (BF_2025 + pd.Timedelta(days=dd)).date()
        filas.append({"fecha": f, "fuente_medio": "google / cpc", "sesiones": 600, "compras": ventas(dd), "ingresos_clp": ventas(dd) * 30000})
        filas.append({"fecha": f, "fuente_medio": "google / organic", "sesiones": 700, "compras": 1, "ingresos_clp": 30000})
    pd.DataFrame(filas).to_csv(Path(cfg["carpeta_datos"]) / cfg["archivo_anio_anterior"], index=False)
    r = revisar.ejecutar(cfg, hoy="2026-11-21", historial=False)
    return r, {a["id"]: a for a in r["alertas"]}


def pausa_y_alza(dd):      # base 4, semana previa 3, evento 10, después 4
    return 10 if 0 <= dd <= 3 else (3 if -7 <= dd <= -1 else 4)


def test_alza_sin_adelanto_con_pausa_previa(tmp_path):
    r, ids = correr(tmp_path, pausa_y_alza)
    a, rep = ids["anio_anterior"], r["metricas"]["reparto_evento"]
    ant = rep["anio_anterior"]
    assert a["nivel"] == "info" and "x2,50" in a["titulo"]
    assert (ant["inicio"], ant["fin"]) == ("2025-11-28", "2025-12-01")
    assert ant["factor"] == pytest.approx(2.5) and ant["factores_por_dia"] == [2.5, 2.5, 2.5, 2.5]
    assert ant["previa_lectura"] == "pausa" and ant["previa_ratio"] == pytest.approx(0.75)
    assert ant["inicio_alza"] == "2025-11-28" and ant["adelanto_dias"] == 0 and "no hubo adelanto" in a["detalle"]
    assert ant["cola_ratio"] == pytest.approx(1.0) and "terminó con el evento" in a["detalle"]
    # Reparto del saldo: de las ventas del año anterior en los mismos 10 días, cuántas cayeron en el evento
    assert rep["origen_peso"] == "año anterior" and rep["peso_evento"] == pytest.approx(40 / (6 * 3 + 40))
    assert rep["diario_evento"] == pytest.approx(RESTANTE * 40 / 58 / 4)
    assert "mismo evento del año anterior" in ids["pacing"]["accion"]


def test_alineado_por_dia_del_evento_y_no_por_fecha_de_calendario(tmp_path):
    """Si se comparara con el 27 al 30/11/2025 (mismas fechas), el factor saldría 2,06 y el alza partiría un día tarde."""
    def sin_fechas(cfg):
        del cfg["eventos"][0]["anio_anterior"]    # sin fechas configuradas retrocede 52 semanas: mismo día de la semana
    for config in (None, sin_fechas):
        r, _ = correr(tmp_path / ("a" if config is None else "b"), pausa_y_alza, config=config)
        ant = r["metricas"]["reparto_evento"]["anio_anterior"]
        assert ant["inicio"] == "2025-11-28" and pd.Timestamp(ant["inicio"]).day_name() == "Friday"
        assert ant["factor"] == pytest.approx(2.5)


def test_adelanto_el_alza_parte_antes_del_primer_dia(tmp_path):
    r, ids = correr(tmp_path, lambda dd: 10 if 0 <= dd <= 3 else (8 if dd in (-2, -1) else 4))
    ant = r["metricas"]["reparto_evento"]["anio_anterior"]
    assert ant["inicio_alza"] == "2025-11-26" and ant["adelanto_dias"] == 2 and ant["previa_lectura"] == "adelanto"
    assert "2 días antes" in ids["anio_anterior"]["detalle"] and "hubo adelanto" in ids["anio_anterior"]["detalle"]


def test_alza_que_sigue_despues_del_evento(tmp_path):
    _, ids = correr(tmp_path, lambda dd: 10 if 0 <= dd <= 5 else 4)
    assert "siguió después del evento" in ids["anio_anterior"]["detalle"]


def test_evento_sin_efecto_no_concentra_el_saldo(tmp_path):
    r, ids = correr(tmp_path, lambda dd: 4)
    rep = r["metricas"]["reparto_evento"]
    assert rep["anio_anterior"]["inicio_alza"] is None and rep["anio_anterior"]["factor"] == pytest.approx(1.0)
    assert rep["peso_evento"] == pytest.approx(0.4)      # 4 de 10 días: reparto parejo
    assert "no movió las ventas" in ids["anio_anterior"]["detalle"]


def test_archivo_del_anio_anterior_incompleto_no_se_usa(tmp_path):
    r, ids = correr(tmp_path, pausa_y_alza, desde=0, hasta=3)    # solo los días del evento, sin base para comparar
    assert ids["anio_anterior"]["nivel"] == "media" and "no cubre ese rango" in ids["anio_anterior"]["detalle"]
    assert r["metricas"]["reparto_evento"]["origen_peso"] == "sin datos" and r["metricas"]["reparto_evento"]["peso_evento"] is None


def test_el_archivo_del_anio_anterior_no_ensucia_las_cifras_de_este_anio(tmp_path):
    r, ids = correr(tmp_path, pausa_y_alza)
    assert r["metricas"]["ventas"]["ventas_ga4"] == 127 and r["metricas"]["pacing"]["total"]["gastado"] == 6_510_864
    assert not [a for a in r["alertas"] if a["id"].startswith("calidad_") and a["nivel"] in ("critica", "alta")]


# ---------- El evento con datos de este año: ¿la demanda ya llegó? ----------
from test_fallas_inyectadas import G, M, A


def extender(hasta, factor_compras):
    """Agrega días después del 20/11 copiando el 20/11; factor_compras(fecha) multiplica las compras de GA4 de ese día."""
    def f(columna_compras=None):
        def g(df):
            ult = df[df.fecha == "2026-11-20"]
            nuevos = []
            for fecha in pd.date_range("2026-11-21", hasta):
                d = ult.copy(); d["fecha"] = str(fecha.date())
                if columna_compras:
                    d[columna_compras] = (d[columna_compras] * factor_compras(fecha)).round()
                    if "ingresos_clp" in d: d["ingresos_clp"] = d[columna_compras] * 30000
                nuevos.append(d)
            return pd.concat([df] + nuevos)
        return g
    return {G: f(), M: f(), A: f("compras")}


def correr_extendido(tmp_path, hasta, factor):
    cfg = preparar(tmp_path, extender(hasta, factor))
    r = revisar.ejecutar(cfg, hoy=str((pd.Timestamp(hasta) + pd.Timedelta(days=1)).date()), historial=False)
    return {a["id"]: a for a in r["alertas"]}


def test_adelanto_este_anio_se_avisa_antes_del_primer_dia(tmp_path):
    ids = correr_extendido(tmp_path, "2026-11-26", lambda f: 3 if f >= pd.Timestamp("2026-11-25") else 1)
    a = ids["evento_demanda"]
    assert "adelanto" in a["titulo"] and a["cifras"]["adelanto"] is True and a["accion"].startswith("Pasar hoy")


def test_evento_empezo_y_la_demanda_llego(tmp_path):
    ids = correr_extendido(tmp_path, "2026-11-28", lambda f: 3 if f >= pd.Timestamp("2026-11-27") else 1)
    assert ids["evento_demanda"]["cifras"]["adelanto"] is False and "evento_sin_alza" not in ids


def test_evento_empezo_y_no_hay_alza_no_se_libera_la_reserva(tmp_path):
    ids = correr_extendido(tmp_path, "2026-11-28", lambda f: 1)
    assert "evento_demanda" not in ids and ids["evento_sin_alza"]["accion"].startswith("No liberar")


def test_antes_de_la_ventana_del_evento_no_hay_alertas_de_evento():
    r = revisar.ejecutar(str(Path(__file__).resolve().parents[1] / "config" / "raiz_capilar.yaml"), hoy="2026-11-21", historial=False)
    assert not [a for a in r["alertas"] if a["id"].startswith("evento_")]
