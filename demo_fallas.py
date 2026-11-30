"""Demostración: altera una copia de los datos del caso y muestra cómo responde el sistema.

Uso:  python demo_fallas.py <falla>
Fallas: columna | fuente | duplicados | pausa | utm | compras | atraso
Los datos originales no se tocan (se trabaja sobre una copia temporal).
"""
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

import revisar

BASE = Path(__file__).resolve().parent
G, M, A = "google_ads_diario.csv", "meta_ads_diario.csv", "ga4_compras_por_fuente.csv"


def _fuente(df):
    x = df[df.fuente_medio == "facebook / paid"].copy(); x["fuente_medio"] = "instagram / paid"; x["compras"] = 1
    return pd.concat([df, x])


def _pausa(df):
    df.loc[(df["campaña"] == "Retargeting | 7 días") & (df.fecha >= "2026-11-19"), ["importe_gastado_clp", "impresiones", "alcance", "clics_enlace", "compras", "valor_compras_clp"]] = 0
    return df


def _utm(df):
    df.loc[(df.fuente_medio == "facebook / paid") & (df.fecha == "2026-11-20"), "sesiones"] = 40
    return df


def _compras(df):
    df.loc[df.fecha >= "2026-11-19", ["compras", "ingresos_clp"]] = 0
    return df


FALLAS = {
    "columna": ("El export de Google cambia el nombre de una columna (costo_clp pasa a cost)", G, lambda df: df.rename(columns={"costo_clp": "cost"}), "2026-11-21"),
    "fuente": ("Aparece en GA4 una fuente de pago nueva: instagram / paid", A, _fuente, "2026-11-21"),
    "duplicados": ("El export de Meta trae repetidos los últimos 3 días", M, lambda df: pd.concat([df, df[df.fecha >= "2026-11-18"]]), "2026-11-21"),
    "pausa": ("Retargeting queda sin gasto desde el 19/11", M, _pausa, "2026-11-21"),
    "utm": ("Se rompen las UTM de Meta el 20/11", A, _utm, "2026-11-21"),
    "compras": ("Se cae el evento de compra de GA4 desde el 19/11", A, _compras, "2026-11-21"),
    "atraso": ("Hoy es 25/11 y el último export es del 20/11", None, None, "2026-11-25"),
}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in FALLAS:
        print(__doc__)
        return 1
    descripcion, archivo, cambio, hoy = FALLAS[sys.argv[1]]
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(BASE / "datos" / "raiz_capilar", tmp / "datos")
    if archivo:
        cambio(pd.read_csv(tmp / "datos" / archivo)).to_csv(tmp / "datos" / archivo, index=False)
    cfg = yaml.safe_load((BASE / "config" / "raiz_capilar.yaml").read_text(encoding="utf-8"))
    cfg["carpeta_datos"] = str(tmp / "datos")
    (tmp / "config.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    print(f"FALLA INYECTADA: {descripcion}\n{'=' * 70}\n")
    codigo = revisar.main(["--config", str(tmp / "config.yaml"), "--salida", str(tmp / "salidas"), "--hoy", hoy])
    print(f"\nCódigo de salida: {codigo} (0 sin críticas, 1 con críticas, 2 la revisión no pudo correr)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
