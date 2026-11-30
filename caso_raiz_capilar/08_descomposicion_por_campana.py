"""Descomposición por campaña: qué pasó DENTRO de cada plataforma cuando subió el gasto.
GA4 no separa campañas, así que se usa una cota: si las demás campañas de la plataforma no están
subcontadas, las ventas GA4 de una campaña son al menos (ventas GA4 de la plataforma - compras de las demás).
Uso (desde la raíz del repositorio): python caso_raiz_capilar/08_descomposicion_por_campana.py"""
import csv
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parents[1] / "datos" / "raiz_capilar"
rd = lambda n: list(csv.DictReader(open(D / n, encoding="utf-8")))
g, m, a, px, t = rd("google_ads_diario.csv"), rd("meta_ads_diario.csv"), rd("ga4_compras_por_fuente.csv"), rd("google_pmax_terminos_insights.csv"), rd("google_terminos_busqueda.csv")
dia = lambda r: int(r["fecha"][-2:]); clp = lambda x: "$" + f"{round(x):,}".replace(",", ".")
def serie(rows, col, f):
    d = defaultdict(float)
    for r in rows:
        if f(r): d[dia(r)] += float(r[col])
    return [d.get(i, 0.0) for i in range(1, 21)]
ga4 = lambda src: serie(a, "compras", lambda r: r["fuente_medio"] == src)

print("== GOOGLE (corte 09/11; Google cuadra con GA4, el dato por campaña es confiable)")
for c in ("PMax | Catálogo", "Search | Marca", "Search | Genéricas"):
    cv, co = serie(g, "conversiones_compra", lambda r: r["campaña"] == c), serie(g, "costo_clp", lambda r: r["campaña"] == c)
    print(f"  {c:20} conv/día {sum(cv[:8])/8:.2f} -> {sum(cv[8:])/12:.2f} | gasto/día {clp(sum(co[:8])/8)} -> {clp(sum(co[8:])/12)} | CPA {clp(sum(co[:8])/max(sum(cv[:8]),1e-9))} -> {clp(sum(co[8:])/sum(cv[8:]))}")
pmc, pmg = serie(g, "conversiones_compra", lambda r: r["campaña"].startswith("PMax")), serie(g, "costo_clp", lambda r: r["campaña"].startswith("PMax"))
extra = (sum(pmg[8:])/12 - sum(pmg[:8])/8) * 12; dconv = (sum(pmc[8:])/12 - sum(pmc[:8])/8) * 12
print(f"  PMax: {clp(extra)} extra compraron {dconv:+.1f} conversiones propias -> {clp(extra/dconv)} por conversión adicional; Search Marca perdió {(sum(serie(g,'conversiones_compra',lambda r:r['campaña']=='Search | Marca')[8:])/12 - sum(serie(g,'conversiones_compra',lambda r:r['campaña']=='Search | Marca')[:8])/8)*12:+.1f}")
S = lambda rows, c: sum(float(r[c]) for r in rows)
marca_px = [r for r in px if "raiz capilar" in r["categoria_de_busqueda (Insights PMax)"]]
mk = [r for r in g if r["campaña"] == "Search | Marca"]; pm = [r for r in g if r["campaña"].startswith("PMax")]
cl_marca = S(mk, "clics") + S(marca_px, "clics"); cv_marca = S(mk, "conversiones_compra") + S(marca_px, "conversiones")
cpc_marca = S(mk, "costo_clp") / S(mk, "clics"); cpc_pmax = S(pm, "costo_clp") / S(pm, "clics")
print(f"  Demanda de marca (Search Marca + categorías de marca en PMax): {cl_marca/20:.0f} clics/día, {cv_marca/20:.2f} conversiones/día. A CPC de Marca ({clp(cpc_marca)}) costaría {clp(cl_marca/20*cpc_marca)}/día -> {clp(cl_marca*cpc_marca/cv_marca)} por venta")
nb_conv = S(px, "conversiones") - S(marca_px, "conversiones"); nb_gasto = S(pm, "costo_clp") - S(marca_px, "clics") * cpc_pmax
print(f"  PMax sin marca (estimación con el CPC promedio de PMax): {nb_conv:.0f} conversiones en 20 días ({nb_conv/20:.2f}/día), gasto estimado {clp(nb_gasto)} -> {clp(nb_gasto/nb_conv)} por venta")

print("\n== META (corte 12/11; Meta cuadra exacto con GA4 hasta el 11/11 y después no)")
fb = ga4("facebook / paid"); camps = ("Advantage+ | Shopping", "Prospección | Broad", "Retargeting | 7 días")
cv = {c: serie(m, "compras", lambda r, c=c: r["campaña"] == c) for c in camps}; co = {c: serie(m, "importe_gastado_clp", lambda r, c=c: r["campaña"] == c) for c in camps}
for c in camps:
    print(f"  {c:22} compras Meta/día {sum(cv[c][:11])/11:.2f} -> {sum(cv[c][11:])/9:.2f} ({sum(cv[c][:11]):.0f} -> {sum(cv[c][11:]):.0f}) | gasto/día {clp(sum(co[c][:11])/11)} -> {clp(sum(co[c][11:])/9)}")
print(f"  GA4 facebook / paid: {sum(fb[:11]):.0f} (01-11) y {sum(fb[11:]):.0f} (12-20). Suma de campañas en Meta: {sum(sum(cv[c][:11]) for c in camps):.0f} y {sum(sum(cv[c][11:]) for c in camps):.0f}")
A, P, R = (cv[c] for c in camps)
cota = sum(fb[11:]) - sum(P[11:]) - sum(R[11:])
print(f"  Cota inferior de ventas GA4 de Advantage+ (12-20) = {sum(fb[11:]):.0f} - {sum(P[11:]):.0f} - {sum(R[11:]):.0f} = {cota:.0f} (Meta reporta {sum(A[11:]):.0f})")
exacto = [d for d in range(12, 21) if fb[d-1] == P[d-1] + R[d-1] + A[d-1] / 2]; cerca = [d for d in range(12, 21) if abs(fb[d-1] - (P[d-1] + R[d-1] + A[d-1] / 2)) <= 1]
print(f"  Patrón diario GA4 = Prospección + Retargeting + Advantage+/2: exacto en {len(exacto)} de 9 días ({exacto}), a 1 compra o menos en {len(cerca)} de 9. Advantage+/2 = {sum(A[11:])/2:.0f}")
print(f"  Hasta el 11/11, GA4 = suma de las tres campañas todos los días: {all(fb[d] == A[d]+P[d]+R[d] for d in range(11))}")
gA1, gA2 = sum(co[camps[0]][:11]), sum(co[camps[0]][11:])
print(f"  Advantage+ costo por venta: 01-11 {clp(gA1/sum(A[:11]))} (dato confiable); 12-20 entre {clp(gA2/(sum(A[11:])/2))} (si Meta cuenta doble) y {clp(gA2/cota)} (cota inferior); según Meta {clp(gA2/sum(A[11:]))}")
ex = (gA2/9 - gA1/11) * 9
for nombre, real in (("cota inferior", cota), ("conteo doble", sum(A[11:]) / 2)):
    dv = (real/9 - sum(A[:11])/11) * 9
    print(f"  Advantage+ con {nombre}: ventas/día {sum(A[:11])/11:.2f} -> {real/9:.2f}; {clp(ex)} extra trajeron {dv:+.1f} ventas -> {clp(ex/dv)} por venta adicional")
gP1, gP2 = sum(co[camps[1]][:11]), sum(co[camps[1]][11:])
print(f"  Prospección costo por venta: 01-11 {clp(gP1/sum(P[:11]))}; 12-20 {clp(gP2/sum(P[11:]))} o más (gasta {clp(gP2/9)}/día para {sum(P[11:])/9:.2f} compras/día). Perdió {(sum(P[11:])/9 - sum(P[:11])/11)*9:+.1f} compras en 9 días")
print(f"  Prospección por tramos (compras): 01-05 {sum(P[:5]):.0f}, 06-11 {sum(P[5:11]):.0f}, 12-20 {sum(P[11:]):.0f}")
ad = [r for r in m if r["campaña"] == camps[0]]
for lo, hi, n in ((1, 11, "01-11"), (12, 20, "12-20")):
    rr = [r for r in ad if lo <= dia(r) <= hi]
    print(f"  Advantage+ {n}: frecuencia {S(rr,'frecuencia')/len(rr):.2f}, alcance/día {S(rr,'alcance')/len(rr):,.0f}, CTR {S(rr,'clics_enlace')/S(rr,'impresiones')*100:.2f}%, CPC {clp(S(rr,'importe_gastado_clp')/S(rr,'clics_enlace'))}")
print("\n== PRUEBA ADVERSA: ¿y si Advantage+ le quitó ventas a Prospección?")
pk = serie(m, "clics_enlace", lambda r: r["campaña"] == camps[1]); esp = sum(P[:11]) / sum(pk[:11]) * sum(pk[11:])
print(f"  Prospección ya caía antes del 12/11: clics {pk[0]:.0f} el 01/11 y {pk[10]:.0f} el 11/11; por día {sum(pk[:11])/11:.0f} (01-11) y {sum(pk[11:])/9:.0f} (12-20)")
print(f"  Compras esperadas 12-20 solo por su caída de clics: {esp:.1f} (reales {sum(P[11:]):.0f}; a su ritmo previo, {sum(P[:11])/11*9:.1f})")
for nombre, p_ in (("Prospección cayó sola", sum(P[11:])), ("Parte de su caída se le carga a Advantage+", esp), ("Extremo: Prospección no habría caído nada", sum(P[:11]) / 11 * 9)):
    inc = sum(fb[11:]) - (p_ + sum(R[11:]) + sum(A[:11]) / 11 * 9)
    print(f"  {nombre:45} ventas adicionales de Meta por el alza: {inc:+.1f} -> {clp(ex / inc) if inc > 1 else 'sin retorno'} cada una")
print("\n== TICKET Y RETORNO POR CAMPAÑA (plataforma)")
for c in ("Search | Marca", "PMax | Catálogo", "Search | Genéricas"):
    rr = [r for r in g if r["campaña"] == c]; print(f"  {c:22} ticket {clp(S(rr,'valor_conversion_clp')/S(rr,'conversiones_compra'))}, retorno por $1: {S(rr,'valor_conversion_clp')/S(rr,'costo_clp'):.2f}")
