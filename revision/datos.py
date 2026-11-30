"""Carga de los exports y controles de calidad de datos.

Reglas del sistema:
- Ninguna cifra se interpreta antes de pasar estos controles.
- Lo que se puede corregir sin ambigüedad se corrige y se avisa (filas idénticas repetidas, fechas en
  formato dd/mm/aaaa). Lo que no se puede corregir se avisa con el nivel que corresponde.
- Si falta un archivo o una columna, la revisión no corre: se lanza ErrorDatos y el programa avisa
  por Slack que NO hubo revisión (un silencio nunca debe leerse como "todo bien").
- Los reportes sin fecha (términos de búsqueda, insights de PMax) son acumulados del período: con una
  fecha de corte anterior al último día disponible no se usan, porque traerían información futura.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

COLUMNAS = {
    "google_diario": ["fecha", "campaña", "tipo", "impresiones", "clics", "costo_clp",
                      "conversiones_compra", "valor_conversion_clp"],
    "meta_diario": ["fecha", "campaña", "objetivo", "importe_gastado_clp", "impresiones", "alcance",
                    "frecuencia", "clics_enlace", "compras", "valor_compras_clp"],
    "ga4": ["fecha", "fuente_medio", "sesiones", "compras", "ingresos_clp"],
    "google_terminos": ["campaña", "termino_busqueda", "impresiones", "clics", "costo_clp", "conversiones"],
    "google_pmax_insights": ["categoria_de_busqueda (Insights PMax)", "impresiones", "clics", "conversiones"],
}
TEXTO = ("fecha", "campaña", "tipo", "objetivo", "fuente_medio", "termino_busqueda", "categoria_de_busqueda (Insights PMax)")
LLAVES = {"google_diario": ["fecha", "campaña"], "meta_diario": ["fecha", "campaña"], "ga4": ["fecha", "fuente_medio"]}
MEDIOS_PAGO = ("cpc", "ppc", "paid", "cpm", "cpv", "display", "paidsocial", "paid_social", "paid-social", "ads")


class ErrorDatos(Exception):
    """Problema que impide correr la revisión (archivo o columna faltante, archivo vacío)."""


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar términos de búsqueda."""
    t = unicodedata.normalize("NFKD", str(texto).lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


def _problema(archivo, tipo, detalle, nivel="media", clave=""):
    return {"archivo": archivo, "tipo": tipo, "detalle": detalle, "nivel": nivel, "clave": clave or archivo}


@dataclass
class Datos:
    google: pd.DataFrame
    meta: pd.DataFrame
    ga4: pd.DataFrame
    terminos: pd.DataFrame | None
    pmax: pd.DataFrame | None
    ga4_anio_anterior: pd.DataFrame | None
    fecha_corte: pd.Timestamp
    ultima_fecha_disponible: pd.Timestamp
    problemas: list[dict] = field(default_factory=list)


def _leer(ruta: Path, nombre: str, problemas: list[dict]) -> pd.DataFrame:
    if not ruta.exists():
        raise ErrorDatos(f"No se encontró el archivo {ruta.name} en la carpeta de datos.")
    try:
        df = pd.read_csv(ruta)
    except Exception as e:  # archivo corrupto o con otro separador
        raise ErrorDatos(f"{ruta.name}: no se pudo leer como CSV ({type(e).__name__}).") from e
    df.columns = [str(c).strip() for c in df.columns]
    faltan = [c for c in COLUMNAS[nombre] if c not in df.columns]
    if faltan:
        raise ErrorDatos(f"{ruta.name}: faltan las columnas {faltan}. Columnas que trae el archivo: {list(df.columns)}. "
                         "Es probable que el export haya cambiado de formato.")
    if df.empty:
        raise ErrorDatos(f"{ruta.name} no tiene filas.")

    # Filas idénticas repetidas: se eliminan (no hay ambigüedad) y se avisa
    rep = int(df.duplicated().sum())
    if rep:
        df = df.drop_duplicates().copy()
        problemas.append(_problema(ruta.name, "filas_repetidas_eliminadas",
                                   f"{rep} filas idénticas repetidas; se eliminaron antes de calcular. Revisar el export.", "alta"))

    if "fecha" in df.columns:
        crudo = df["fecha"].astype(str).str.strip()
        fechas = pd.to_datetime(crudo, format="%Y-%m-%d", errors="coerce")
        if fechas.isna().any():
            alt = pd.to_datetime(crudo, format="%d/%m/%Y", errors="coerce")
            if alt.notna().sum() > fechas.notna().sum():
                fechas = fechas.fillna(alt)
                problemas.append(_problema(ruta.name, "formato_de_fecha_distinto",
                                           "Las fechas vienen como dd/mm/aaaa en vez de aaaa-mm-dd; se convirtieron automáticamente.", "media"))
        malas = int(fechas.isna().sum())
        if malas:
            problemas.append(_problema(ruta.name, "fechas_invalidas",
                                       f"{malas} de {len(df)} filas con fecha ilegible; esas filas no se usan y los totales pueden quedar incompletos.", "critica"))
        df["fecha"] = fechas
        df = df[df["fecha"].notna()].copy()
        if df.empty:
            raise ErrorDatos(f"{ruta.name}: ninguna fila tiene una fecha legible.")

    for c in [c for c in COLUMNAS[nombre] if c not in TEXTO]:
        convertida = pd.to_numeric(df[c], errors="coerce")
        malas = int(convertida.isna().sum())
        if malas:
            problemas.append(_problema(ruta.name, "numeros_invalidos",
                                       f"Columna {c}: {malas} valores no numéricos; se tratan como 0 y los totales pueden quedar bajos.", "alta", f"{ruta.name}:{c}"))
        df[c] = convertida.fillna(0)
        neg = int((df[c] < 0).sum())
        if neg:
            problemas.append(_problema(ruta.name, "valores_negativos", f"Columna {c}: {neg} valores negativos.", "alta", f"{ruta.name}:{c}"))
    for c in [c for c in COLUMNAS[nombre] if c in TEXTO and c != "fecha"]:
        df[c] = df[c].astype(str).str.strip()
    return df


def cargar(config: dict, base: Path, fecha_corte: str | None = None, hoy: str | None = None) -> Datos:
    """hoy: fecha en que se corre la revisión. Si se indica, se verifica que los datos lleguen hasta ayer."""
    carpeta = base / config["carpeta_datos"]
    arch = config["archivos"]
    problemas: list[dict] = []
    google = _leer(carpeta / arch["google_diario"], "google_diario", problemas)
    meta = _leer(carpeta / arch["meta_diario"], "meta_diario", problemas)
    ga4 = _leer(carpeta / arch["ga4"], "ga4", problemas)

    inicio = pd.Timestamp(config["periodo"]["inicio"])
    fin = pd.Timestamp(config["periodo"]["fin"])
    finales = {arch["google_diario"]: google.fecha.max(), arch["meta_diario"]: meta.fecha.max(), arch["ga4"]: ga4.fecha.max()}
    ultima = min(finales.values())
    if max(finales.values()) != ultima:
        atrasados = [f"{k} llega hasta el {v.strftime('%d/%m')}" for k, v in finales.items() if v == ultima]
        problemas.append(_problema("todos", "archivo_atrasado",
                                   f"Los archivos no terminan el mismo día: {'; '.join(atrasados)} y el resto hasta el {max(finales.values()).strftime('%d/%m')}. "
                                   f"La revisión usa el último día común ({ultima.strftime('%d/%m')}) para no comparar períodos distintos.", "alta"))
    if hoy and not fecha_corte:
        esperado = min(pd.Timestamp(hoy) - pd.Timedelta(days=1), fin)
        atraso = (esperado - min(ultima, fin)).days
        if atraso > 0:
            problemas.append(_problema("todos", "datos_atrasados",
                                       f"El último día con datos es el {ultima.strftime('%d/%m')} y se esperaba hasta el {esperado.strftime('%d/%m')} ({atraso} {'día' if atraso == 1 else 'días'} de atraso). "
                                       "Todo lo que sigue describe la situación a esa fecha, no la de hoy.", "critica" if atraso >= 2 else "alta"))
    corte = min(pd.Timestamp(fecha_corte), ultima) if fecha_corte else ultima
    if corte > fin:
        corte = fin
    if corte < inicio:
        raise ErrorDatos(f"No hay datos dentro del período {inicio.date()} a {fin.date()} (último día disponible: {ultima.date()}). "
                         "Revisar el período de la configuración.")

    def recortar(df):
        return df[(df.fecha >= inicio) & (df.fecha <= corte)].copy()

    google, meta, ga4 = recortar(google), recortar(meta), recortar(ga4)
    for nombre, df in ((arch["google_diario"], google), (arch["meta_diario"], meta), (arch["ga4"], ga4)):
        if df.empty:
            raise ErrorDatos(f"{nombre} no tiene filas dentro del período {inicio.date()} a {corte.date()}.")

    terminos = pmax = None
    if corte >= ultima:
        terminos = _leer(carpeta / arch["google_terminos"], "google_terminos", problemas)
        pmax = _leer(carpeta / arch["google_pmax_insights"], "google_pmax_insights", problemas)
        pmax = pmax.rename(columns={"categoria_de_busqueda (Insights PMax)": "categoria"})
    else:
        problemas.append(_problema(f"{arch['google_terminos']}, {arch['google_pmax_insights']}", "reporte_sin_fecha_omitido",
                                   f"Son acumulados sin fecha hasta {ultima.date()}; con corte al {corte.date()} se omiten para no usar información futura.", "info"))

    anterior = None
    nombre_ant = config.get("archivo_anio_anterior")
    if nombre_ant and (carpeta / nombre_ant).exists():
        anterior = _leer(carpeta / nombre_ant, "ga4", problemas)

    return Datos(google, meta, ga4, terminos, pmax, anterior, corte, ultima, problemas)


def controles_calidad(d: Datos, config: dict) -> list[dict]:
    """Devuelve la lista de problemas de calidad encontrados (vacía si los datos están limpios)."""
    p = list(d.problemas)
    inicio = pd.Timestamp(config["periodo"]["inicio"])
    dias = pd.date_range(inicio, d.fecha_corte, freq="D")
    f = lambda x: pd.Timestamp(x).strftime("%d/%m")
    for nombre, df in (("google_diario", d.google), ("meta_diario", d.meta), ("ga4", d.ga4)):
        archivo = config["archivos"][nombre]
        grupo = LLAVES[nombre][1]
        que = "La fuente" if nombre == "ga4" else "La campaña"
        dup = df[df.duplicated(LLAVES[nombre], keep=False)]
        if len(dup):
            ej = dup.iloc[0]
            p.append(_problema(archivo, "filas_en_conflicto",
                               f"{len(dup)} filas comparten fecha y {grupo} con valores distintos (ej. {f(ej.fecha)}, {ej[grupo]}). "
                               "Se suman, por lo que los totales pueden estar inflados: las cifras de este archivo no son confiables hasta corregir el export.", "critica"))
        for g, sub in df.groupby(grupo):
            presentes = set(sub.fecha.dt.normalize())
            primera, ultima = min(presentes), max(presentes)
            huecos = [x for x in dias if primera < x < ultima and x not in presentes]
            if primera > inicio:
                p.append(_problema(archivo, "aparece_a_mitad_de_periodo",
                                   f"{que} \"{g}\" aparece recién el {f(primera)}. Si es nueva, registrarla en la configuración; si es un cambio de nombre, sus datos anteriores quedaron bajo otro nombre.",
                                   "media", g))
            if ultima < d.fecha_corte:
                dias_sin = (d.fecha_corte - ultima).days
                p.append(_problema(archivo, "deja_de_aparecer",
                                   f"{que} \"{g}\" no tiene filas desde el {f(ultima + pd.Timedelta(days=1))} ({dias_sin} {'día' if dias_sin == 1 else 'días'}): fue pausada, eliminada o renombrada.",
                                   "alta", g))
            if huecos:
                p.append(_problema(archivo, "dias_faltantes",
                                   f"{que} \"{g}\": faltan {len(huecos)} días intermedios ({', '.join(f(x) for x in huecos[:5])}). Los totales del período quedan incompletos.",
                                   "alta", g))
    imposibles = {
        "google_diario": (d.google.conversiones_compra > d.google.clics) | (d.google.clics > d.google.impresiones),
        "meta_diario": (d.meta.compras > d.meta.clics_enlace) | (d.meta.clics_enlace > d.meta.impresiones) | (d.meta.alcance > d.meta.impresiones),
        "ga4": d.ga4.compras > d.ga4.sesiones,
    }
    for nombre, mascara in imposibles.items():
        n = int(mascara.sum())
        if n:
            p.append(_problema(config["archivos"][nombre], "filas_imposibles", f"{n} filas con valores imposibles (por ejemplo, más conversiones que clics).", "alta"))

    # Fuentes de GA4: las configuradas deben existir y no debe haber fuentes de pago sin clasificar
    arch_ga4 = config["archivos"]["ga4"]
    en_datos = set(d.ga4.fuente_medio.unique())
    pagadas = [x for fs in config["fuentes_pagadas"].values() for x in fs]
    for plat, fuentes in config["fuentes_pagadas"].items():
        if not any(x in en_datos for x in fuentes):
            p.append(_problema(arch_ga4, "fuente_configurada_ausente",
                               f"GA4 no trae ninguna fila de {fuentes}, que es como la configuración identifica las ventas de {plat.capitalize()}. "
                               f"Las ventas pagadas de {plat.capitalize()} se están contando como 0. Fuentes que sí trae GA4: {sorted(en_datos)}.", "critica", plat))
    patrones = [normalizar(x) for x in config.get("medios_de_pago", MEDIOS_PAGO)]
    for fuente in sorted(en_datos - set(pagadas)):
        medio = normalizar(fuente.split("/")[-1])
        if any(pt == medio or pt in medio.replace(" ", "") for pt in patrones):
            sub = d.ga4[d.ga4.fuente_medio == fuente]
            p.append(_problema(arch_ga4, "fuente_de_pago_sin_clasificar",
                               f"GA4 trae la fuente \"{fuente}\" ({int(sub.sesiones.sum())} sesiones, {int(sub.compras.sum())} compras), que parece de pago y no está en la configuración: "
                               "sus compras no se están contando como ventas de medios pagados.", "alta", fuente))

    # Reportes sin fecha contra el diario
    tol = config["umbrales"]["diferencia_reportes"]
    n0 = lambda x: f"{x:,.0f}".replace(",", ".")
    if d.terminos is not None:
        t = d.terminos.groupby("campaña")[["impresiones", "clics", "costo_clp", "conversiones"]].sum()
        dg = d.google.groupby("campaña")[["impresiones", "clics", "costo_clp", "conversiones_compra"]].sum().rename(columns={"conversiones_compra": "conversiones"})
        for camp in t.index:
            if camp not in dg.index:
                p.append(_problema(config["archivos"]["google_terminos"], "campana_desconocida", f"\"{camp}\" está en el reporte de términos y no existe en el diario.", "media", camp))
                continue
            difs = []
            for col in ["impresiones", "clics", "costo_clp", "conversiones"]:
                a, b = t.loc[camp, col], dg.loc[camp, col]
                if b and abs(a - b) / b > tol:
                    pct_txt = f"{(a - b) / b * 100:+.1f}%".replace(".", ",")
                    difs.append(f"{col}: términos {n0(a)} vs diario {n0(b)} ({pct_txt})")
            if difs:
                p.append(_problema(config["archivos"]["google_terminos"], "reportes_no_cuadran",
                                   f"{camp}: " + "; ".join(difs) + ". Un reporte de términos no puede superar el total de la campaña.", "media", camp))
    if d.pmax is not None:
        conv_ins = d.pmax.conversiones.sum()
        conv_dia = d.google[d.google.tipo.str.lower().str.contains("performance")].conversiones_compra.sum()
        if conv_dia and abs(conv_ins - conv_dia) / conv_dia > tol:
            p.append(_problema(config["archivos"]["google_pmax_insights"], "reportes_no_cuadran",
                               f"Insights PMax suma {conv_ins:.0f} conversiones y el diario {conv_dia:.0f}.", "media", "pmax"))
    return p
