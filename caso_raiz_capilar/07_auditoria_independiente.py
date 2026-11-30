"""Auditoría independiente: recalcula las cifras de los documentos SIN usar el motor ni pandas
(solo el módulo csv y aritmética simple) y las compara con cifras_documentos.json.
Uso (desde la raíz del repositorio): python caso_raiz_capilar/07_auditoria_independiente.py"""
import csv, json, math, sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
D = RAIZ / "datos" / "raiz_capilar"
CIFRAS = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "caso_raiz_capilar" / "cifras_documentos.json"

def leer(nombre):
    with open(D / nombre, encoding="utf-8") as f:
        return list(csv.DictReader(f))

g, m, a = leer("google_ads_diario.csv"), leer("meta_ads_diario.csv"), leer("ga4_compras_por_fuente.csv")
t, px = leer("google_terminos_busqueda.csv"), leer("google_pmax_terminos_insights.csv")
dia = lambda r: int(r["fecha"][-2:])
clp = lambda x: "$" + f"{round(x):,}".replace(",", ".")
num = lambda x, d=0: f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
pct = lambda x, d=1: f"{x * 100:.{d}f}%".replace(".", ",")
S = lambda filas, col: sum(float(r[col]) for r in filas)
PPTO = {"total": 8_000_000, "google": 4_400_000, "meta": 3_600_000}
OBJ, TICKET, DT, DM = 150, 35_000, 20, 30

def por_dia(filas, col, filtro=lambda r: True):
    d = defaultdict(float)
    for r in filas:
        if filtro(r): d[dia(r)] += float(r[col])
    return [d.get(i, 0.0) for i in range(1, DT + 1)]

gd, md = por_dia(g, "costo_clp"), por_dia(m, "importe_gastado_clp")
td = [x + y for x, y in zip(gd, md)]
vg = por_dia(a, "compras", lambda r: r["fuente_medio"] == "google / cpc")
vm = por_dia(a, "compras", lambda r: r["fuente_medio"] == "facebook / paid")
vp = [x + y for x, y in zip(vg, vm)]
ing = S([r for r in a if r["fuente_medio"] in ("google / cpc", "facebook / paid")], "ingresos_clp")
prom = lambda xs: sum(xs) / len(xs)
E = {}  # esperado

# --- Pacing
for k, serie in (("total", td), ("google", gd), ("meta", md)):
    gast, ritmo = sum(serie), prom(serie[-7:])
    rest = PPTO[k] - gast
    dias_ag = rest / ritmo
    E[f"{k}_gastado"] = clp(gast); E[f"{k}_pct_ppto"] = pct(gast / PPTO[k]); E[f"{k}_esperado"] = clp(PPTO[k] * DT / DM)
    E[f"{k}_desvio"] = "+" + pct(gast / (PPTO[k] * DT / DM) - 1); E[f"{k}_ritmo7"] = clp(ritmo); E[f"{k}_ritmo_plan"] = clp(PPTO[k] / DM)
    E[f"{k}_restante"] = clp(rest); E[f"{k}_agota"] = f"{DT + math.ceil(dias_ag):02d}/11"; E[f"{k}_dias_agota"] = num(dias_ag, 1)
    E[f"{k}_cierre"] = clp(gast + 10 * ritmo); E[f"{k}_sobregasto"] = clp(gast + 10 * ritmo - PPTO[k]); E[f"{k}_diario_perm"] = clp(rest / 10)
    E[f"{k}_sobregasto_pct"] = "+" + pct((gast + 10 * ritmo - PPTO[k]) / PPTO[k], 0)
G = sum(td); REST = PPTO["total"] - G
E["exceso_a_hoy"] = clp(G - PPTO["total"] * DT / DM); E["pct_mes"] = pct(DT / DM)
E["ritmo_vs_plan_permitido"] = pct(1 - (REST / 10) / (PPTO["total"] / DM), 0)
# --- Ventas
V = sum(vp)
cpa = lambda gs, vs: sum(gs) / sum(vs)
cpa_mes, cpa7, cpai = cpa(td, vp), cpa(td[-7:], vp[-7:]), cpa(td[:7], vp[:7])
E.update(ventas=num(V), ventas_google=num(sum(vg)), ventas_meta=num(sum(vm)), esperadas=num(OBJ * DT / DM), cpa_obj=clp(PPTO["total"] / OBJ),
         cpa_mes=clp(cpa_mes), cpa_7d=clp(cpa7), cpa_ini=clp(cpai), ventas_dia_7d=num(prom(vp[-7:]), 2), ventas_dia_ini=num(prom(vp[:7]), 2),
         ventas_dia_mes=num(V / DT, 2), ticket=clp(ing / V), ticket_pct=pct(ing / V / TICKET - 1, 0), ingresos=clp(ing), roas=num(ing / G, 2),
         ingreso_150=clp(150 * ing / V), faltan=num(OBJ - V), cpa_max=clp(REST / (OBJ - V)),
         proy_sin_tocar=num(V + prom(vp[-7:]) * 10), proy_presupuesto_cpa_7d=num(V + REST / cpa7), proy_presupuesto_cpa_mes=num(V + REST / cpa_mes),
         proy_presupuesto_cpa_inicio=num(V + REST / cpai), g_cpa_ga4_mes=clp(sum(gd) / sum(vg)), m_cpa_ga4_mes=clp(sum(md) / sum(vm)))
# --- Cambios de nivel (PMax desde 09, Advantage+ desde 12)
pm = por_dia(g, "costo_clp", lambda r: r["campaña"].startswith("PMax")); ad = por_dia(m, "importe_gastado_clp", lambda r: r["campaña"].startswith("Adv"))
def ad_(serie, corte): return prom(serie[:corte - 1]), prom(serie[corte - 1:])
pa, pd_ = ad_(pm, 9); aa, adp = ad_(ad, 12); ga_, gdp = ad_(gd, 9); ma_, mdp = ad_(md, 12)
vga, vgd = ad_(vg, 9); vma, vmd = ad_(vm, 12)
E.update(pmax_antes=clp(pa), pmax_despues=clp(pd_), pmax_var="+" + pct(pd_ / pa - 1, 0), adv_antes=clp(aa), adv_despues=clp(adp), adv_var="+" + pct(adp / aa - 1, 0),
         pmax_extra=clp((gdp - ga_) * 12), adv_extra=clp((mdp - ma_) * 9),
         # los totales se muestran como suma de sus componentes ya redondeados, para que cuadren a la vista
         extra_total=clp(round((gdp - ga_) * 12) + round((mdp - ma_) * 9)),
         pmax_extra_camp=clp((pd_ - pa) * 12), adv_extra_camp=clp((adp - aa) * 9), extra_camp_total=clp(round((pd_ - pa) * 12) + round((adp - aa) * 9)),
         total_dia_ini8=clp(prom(td[:8])),
         pmax_ventas_extra=num((vgd - vga) * 12, 1), adv_ventas_extra=num((vmd - vma) * 9, 1), adv_marginal=clp((mdp - ma_) / (vmd - vma)),
         g_gasto_dia_a=clp(ga_), g_gasto_dia_d=clp(gdp), g_vdia_a=num(vga, 2), g_vdia_d=num(vgd, 2), m_gasto_dia_a=clp(ma_), m_gasto_dia_d=clp(mdp),
         m_vdia_a=num(vma, 2), m_vdia_d=num(vmd, 2), g_cpa_a=clp(sum(gd[:8]) / sum(vg[:8])), g_cpa_d=clp(sum(gd[8:]) / sum(vg[8:])),
         m_cpa_a=clp(sum(md[:11]) / sum(vm[:11])), m_cpa_d=clp(sum(md[11:]) / sum(vm[11:])), ga4fb_var="+" + pct(vmd / vma - 1, 0))
sm = por_dia(a, "sesiones", lambda r: r["fuente_medio"] == "facebook / paid"); sa, sd = ad_(sm, 12)
E.update(m_ses_a=num(sa), m_ses_d=num(sd), m_ses_var="+" + pct(sd / sa - 1, 0))
mkg = por_dia(g, "costo_clp", lambda r: r["campaña"] == "Search | Marca")
E.update(marca_gasto_dia_a=clp(prom(mkg[:11])), marca_gasto_dia_d=clp(prom(mkg[11:])))
# --- Meta vs GA4
mp = por_dia(m, "compras"); site = por_dia(a, "compras"); advc = por_dia(m, "compras", lambda r: r["campaña"].startswith("Adv"))
E.update(meta_p1=num(sum(mp[:11])), ga4fb_p1=num(sum(vm[:11])), meta_p2=num(sum(mp[11:])), ga4fb_p2=num(sum(vm[11:])), meta_total=num(sum(mp)), ga4fb_total=num(sum(vm)),
         meta_12=num(mp[11]), sitio_12=num(site[11]), meta_dia_p1=num(prom(mp[:11]), 2), meta_dia_p2=num(prom(mp[11:]), 2), meta_mult=num(prom(mp[11:]) / prom(mp[:11]), 1),
         adv_p1=num(sum(advc[:11])), adv_p2=num(sum(advc[11:])), adv_dias_mayor=num(sum(1 for x, y in zip(advc, vm) if x > y)),
         google_plat=num(S(g, "conversiones_compra")), google_ga4=num(sum(vg)))
# --- Marca / PMax
esm = lambda r: r["campaña"] == "Search | Marca"; esp = lambda r: r["campaña"].startswith("PMax"); esg = lambda r: r["campaña"] == "Search | Genéricas"
mi = por_dia(g, "impresiones", esm); mc = por_dia(g, "conversiones_compra", esm)
mk, pmx, ge = [r for r in g if esm(r)], [r for r in g if esp(r)], [r for r in g if esg(r)]
pxm = [r for r in px if "raiz capilar" in r["categoria_de_busqueda (Insights PMax)"]]
E.update(marca_imp_a=num(prom(mi[:8])), marca_imp_d=num(prom(mi[8:])), marca_imp_7=num(prom(mi[-7:])), marca_imp_var=pct(prom(mi[8:]) / prom(mi[:8]) - 1, 0),
         marca_conv_a=num(prom(mc[:8]), 1), marca_conv_d=num(prom(mc[8:]), 1), marca_ctr=pct(S(mk, "clics") / S(mk, "impresiones"), 0),
         marca_cpc=clp(S(mk, "costo_clp") / S(mk, "clics")), pmax_cpc=clp(S(pmx, "costo_clp") / S(pmx, "clics")), marca_cpa=clp(S(mk, "costo_clp") / S(mk, "conversiones_compra")),
         marca_gasto=clp(S(mk, "costo_clp")), marca_conv=num(S(mk, "conversiones_compra")), pmax_gasto=clp(S(pmx, "costo_clp")), pmax_conv=num(S(pmx, "conversiones_compra")),
         pmax_cpa=clp(S(pmx, "costo_clp") / S(pmx, "conversiones_compra")), pmax_conv_marca=num(S(pxm, "conversiones")), pmax_conv_ins=num(S(px, "conversiones")),
         pmax_share=pct(S(pxm, "conversiones") / S(px, "conversiones"), 0), pmax_clics_marca=num(S(pxm, "clics")), pmax_clics_ins=num(S(px, "clics")),
         pmax_clics_share=pct(S(pxm, "clics") / S(px, "clics"), 0))
# --- Genéricas
tg = [r for r in t if esg(r)]; malos = [r for r in tg if float(r["conversiones"]) == 0]; buenos = [r for r in tg if float(r["conversiones"]) > 0]
E.update(gen_gasto=clp(S(ge, "costo_clp")), gen_conv=num(S(ge, "conversiones_compra")), gen_cpa=clp(S(ge, "costo_clp") / S(ge, "conversiones_compra")),
         gen_share_google=pct(S(ge, "costo_clp") / sum(gd)), gen_veces=num(S(ge, "costo_clp") / S(ge, "conversiones_compra") / (PPTO["total"] / OBJ), 1),
         gen_malos=clp(S(malos, "costo_clp")), gen_malos_share=pct(S(malos, "costo_clp") / S(ge, "costo_clp"), 0), gen_buenos=clp(S(buenos, "costo_clp")),
         gen_buenos_conv=num(S(buenos, "conversiones")), gen_buenos_cpa=clp(S(buenos, "costo_clp") / S(buenos, "conversiones")),
         ter_imp=num(S(tg, "impresiones")), dia_imp=num(S(ge, "impresiones")), ter_cli=num(S(tg, "clics")), dia_cli=num(S(ge, "clics")))
for r in malos: E[f"term_{r['termino_busqueda']}"] = clp(float(r["costo_clp"]))
# --- Prospección / Retargeting
pr = sorted([r for r in m if r["campaña"].startswith("Prosp")], key=dia); rt = [r for r in m if r["campaña"].startswith("Ret")]
i7, f7 = pr[:7], pr[-7:]
E.update(pr_frec_i=num(float(pr[0]["frecuencia"]), 2), pr_frec_f=num(float(pr[-1]["frecuencia"]), 2), pr_alc_i=num(float(pr[0]["alcance"])), pr_alc_f=num(float(pr[-1]["alcance"])),
         pr_alc_var=pct(float(pr[-1]["alcance"]) / float(pr[0]["alcance"]) - 1, 0), pr_cli_i=num(float(pr[0]["clics_enlace"])), pr_cli_f=num(float(pr[-1]["clics_enlace"])),
         pr_ctr_i=pct(S(i7, "clics_enlace") / S(i7, "impresiones"), 2), pr_ctr_f=pct(S(f7, "clics_enlace") / S(f7, "impresiones"), 2),
         pr_cpm_i=clp(S(i7, "importe_gastado_clp") / S(i7, "impresiones") * 1000), pr_cpm_f=clp(S(f7, "importe_gastado_clp") / S(f7, "impresiones") * 1000),
         pr_cpc_i=clp(S(i7, "importe_gastado_clp") / S(i7, "clics_enlace")), pr_cpc_f=clp(S(f7, "importe_gastado_clp") / S(f7, "clics_enlace")),
         pr_gasto_dia=clp(S(pr, "importe_gastado_clp") / 20), pr_comp_p1=num(S(pr[:11], "compras")), pr_comp_p2=num(S(pr[11:], "compras")),
         rt_gasto=clp(S(rt, "importe_gastado_clp")), rt_comp=num(S(rt, "compras")), rt_cpa=clp(S(rt, "importe_gastado_clp") / S(rt, "compras")),
         rt_frec=num(S(rt, "frecuencia") / 20, 1), rt_alc=num(S(rt, "alcance") / 20))
# --- Demanda (07-13 vs 14-20)
ss = por_dia(a, "sesiones"); npv = [x - y for x, y in zip(site, vp)]
nps = [x - y - z for x, y, z in zip(ss, por_dia(a, "sesiones", lambda r: r["fuente_medio"] == "google / cpc"), sm)]
tz = lambda v, s: sum(v) / sum(s)
E.update(cvr_sitio_a=pct(tz(site[6:13], ss[6:13]), 3), cvr_sitio_b=pct(tz(site[13:], ss[13:]), 3), cvr_np_a=pct(tz(npv[6:13], nps[6:13]), 3), cvr_np_b=pct(tz(npv[13:], nps[13:]), 3),
         ses_np_a=num(prom(nps[6:13])), ses_np_b=num(prom(nps[13:])), comp_np_b=num(sum(npv[13:])),
         cvr_sitio_var=pct(tz(site[13:], ss[13:]) / tz(site[6:13], ss[6:13]) - 1, 0), cvr_np_var=pct(tz(npv[13:], nps[13:]) / tz(npv[6:13], nps[6:13]) - 1, 0))
# --- Lectura por campaña (Advantage+ desde el 12/11, PMax desde el 09/11)
camp = lambda filas, col, pref: por_dia(filas, col, lambda r: r["campaña"].startswith(pref))
ac, pc, rc = camp(m, "compras", "Adv"), camp(m, "compras", "Prosp"), camp(m, "compras", "Ret")
ag, pg, rg = camp(m, "importe_gastado_clp", "Adv"), camp(m, "importe_gastado_clp", "Prosp"), camp(m, "importe_gastado_clp", "Ret")
a_min = sum(vm[11:]) - sum(pc[11:]) - sum(rc[11:]); a_mit = sum(ac[11:]) / 2; a_base = prom(ac[:11]); a_extra = (prom(ag[11:]) - prom(ag[:11])) * 9
a_min7 = sum(vm[13:]) - sum(pc[13:]) - sum(rc[13:]); a_mit7 = sum(ac[13:]) / 2
E.update(adv_ga4_min=num(a_min), adv_mitad=num(a_mit), meta_modelo_p2=num(a_mit + sum(pc[11:]) + sum(rc[11:])), meta_exceso_p2=num(sum(mp[11:]) - sum(vm[11:])),
         adv_dias_pares=num(sum(1 for x in ac[11:] if x % 2 == 0)), adv_dias_p2=num(len(ac[11:])),
         adv_vdia_a=num(a_base, 2), adv_vdia_min=num(a_min / 9, 2), adv_vdia_mitad=num(a_mit / 9, 2),
         adv_propias_min=num((a_min / 9 - a_base) * 9, 1), adv_costo_adic_min=clp(a_extra / ((a_min / 9 - a_base) * 9)),
         adv_propias_mitad=num((a_mit / 9 - a_base) * 9, 1), adv_costo_adic_mitad=clp(a_extra / ((a_mit / 9 - a_base) * 9)),
         adv_cpa_p1=clp(sum(ag[:11]) / sum(ac[:11])), adv_cpa_p2_max=clp(sum(ag[11:]) / a_min), adv_cpa_p2_min=clp(sum(ag[11:]) / a_mit), adv_cpa_meta=clp(sum(ag[11:]) / sum(ac[11:])),
         adv_cpa_7d_max=clp(sum(ag[13:]) / a_min7), adv_cpa_7d_min=clp(sum(ag[13:]) / a_mit7), adv_ga4_min_7d=num(a_min7), adv_mitad_7d=num(a_mit7),
         pr_vdia_a=num(prom(pc[:11]), 2), pr_vdia_d=num(prom(pc[11:]), 2), pr_perdida=num(-(prom(pc[11:]) - prom(pc[:11])) * 9, 1),
         pr_cpa_p1=clp(sum(pg[:11]) / sum(pc[:11])), pr_cpa_p2=clp(sum(pg[11:]) / sum(pc[11:])), pr_gasto_dia_p2=clp(prom(pg[11:])),
         pr_comp_t1=num(sum(pc[:5])), pr_comp_t2=num(sum(pc[5:11])), rt_comp_p1=num(sum(rc[:11])), rt_comp_p2=num(sum(rc[11:])), rt_gasto_dia=clp(prom(rg)), rt_vdia=num(prom(rc), 2))
adv_f = sorted([r for r in m if r["campaña"].startswith("Adv")], key=dia)
for et, filas in (("a", adv_f[:11]), ("d", adv_f[11:])):
    E.update({f"adv_frec_{et}": num(S(filas, "frecuencia") / len(filas), 2), f"adv_alc_{et}": num(S(filas, "alcance") / len(filas)),
              f"adv_ctr_{et}": pct(S(filas, "clics_enlace") / S(filas, "impresiones"), 2), f"adv_cpc_{et}": clp(S(filas, "importe_gastado_clp") / S(filas, "clics_enlace"))})
pmc = por_dia(g, "conversiones_compra", esp); mkc = por_dia(g, "conversiones_compra", esm)
pm_prop = (prom(pmc[8:]) - prom(pmc[:8])) * 12
E.update(pmax_conv_dia_a=num(prom(pmc[:8]), 2), pmax_conv_dia_d=num(prom(pmc[8:]), 2), pmax_propias=num(pm_prop, 1), pmax_costo_adic=clp((pd_ - pa) * 12 / pm_prop),
         marca_perdida=num(-(prom(mkc[8:]) - prom(mkc[:8])) * 12, 1), pmax_cpa_a=clp(sum(pm[:8]) / sum(pmc[:8])), pmax_cpa_d=clp(sum(pm[8:]) / sum(pmc[8:])),
         marca_conv_dia_a=num(prom(mkc[:8]), 2), marca_conv_dia_d=num(prom(mkc[8:]), 2))
cpc_m, cpc_p = S(mk, "costo_clp") / S(mk, "clics"), S(pmx, "costo_clp") / S(pmx, "clics")
cl_m, cv_m = S(mk, "clics") + S(pxm, "clics"), S(mk, "conversiones_compra") + S(pxm, "conversiones")
nb = S(px, "conversiones") - S(pxm, "conversiones")
E.update(marca_dem_clics_dia=num(cl_m / 20), marca_dem_conv_dia=num(cv_m / 20, 2), marca_dem_gasto_dia=clp(cl_m / 20 * cpc_m), marca_dem_cpa=clp(cl_m * cpc_m / cv_m), marca_dem_conv=num(cv_m),
         google_share_marca=pct(cv_m / S(g, "conversiones_compra"), 0), google_conv_nomarca=num(S(g, "conversiones_compra") - cv_m), pmax_nomarca_conv=num(nb), pmax_nomarca_dia=num(nb / 20, 2), marca_en_pmax_dia=num(S(pxm, "conversiones") / 20, 2))
# --- Plan
hoy = {"PMax | Catálogo": prom(pm[-7:]), "Search | Genéricas": prom(por_dia(g, "costo_clp", esg)[-7:]), "Search | Marca": prom(por_dia(g, "costo_clp", esm)[-7:]),
       "Advantage+ | Shopping": prom(ad[-7:]), "Prospección | Broad": prom(por_dia(m, "importe_gastado_clp", lambda r: r["campaña"].startswith("Prosp"))[-7:]),
       "Retargeting": prom(por_dia(m, "importe_gastado_clp", lambda r: r["campaña"].startswith("Ret"))[-7:])}

C = json.loads(CIFRAS.read_text(encoding="utf-8"))
mal, ok = [], 0
for k, v in E.items():
    if k not in C: mal.append((k, "NO ESTÁ EN CIFRAS", v)); continue
    if C[k] != v: mal.append((k, C[k], v))
    else: ok += 1
for k, v in hoy.items():
    if C["plan_hoy"][k] != clp(v): mal.append((f"plan_hoy.{k}", C["plan_hoy"][k], clp(v)))
    else: ok += 1
p = C["plan"]; n = lambda s: int(s.replace("$", "").replace(".", ""))
goog, meta = ["Search | Marca", "PMax | Catálogo", "Search | Genéricas"], ["Retargeting", "Advantage+ | Shopping", "Prospección | Broad"]
Gp = sum(n(p["etapa1"][k]) for k in goog) * 6 + sum(n(p["etapa2"][k]) for k in goog) * 4
Mp = sum(n(p["etapa1"][k]) for k in meta) * 6 + sum(n(p["etapa2"][k]) for k in meta) * 4
# --- Proyección con el plan base: ritmos ya observados (días en que la plataforma cuadraba con GA4), sin modelar nada
b1 = {k: n(x) for k, x in p["etapa1"].items()}; b2 = {k: n(x) for k, x in p["etapa2"].items()}
mkg8 = por_dia(g, "costo_clp", esm)
obs = {"Search | Marca": (prom(mkc[:8]), prom(mkg8[:8]), "01 al 08/11"), "Advantage+ | Shopping": (prom(ac[:11]), prom(ag[:11]), "01 al 11/11"), "Retargeting": (prom(rc[:11]), prom(rg[:11]), "01 al 11/11")}
for k, (t_, g_, per) in obs.items():
    esperado = {"dia": num(t_, 2), "gasto_dia": clp(g_), "periodo": per, "ventas10": num(t_ * 10, 1), "tope": clp(b1[k])}
    assert g_ <= b1[k], k
    if C["obs"][k] != esperado: mal.append((f"obs.{k}", C["obs"][k], esperado))
    else: ok += 4
ov = sum(t_ for t_, _, _ in obs.values()) * 10
bg = sum(b1.values()) * 10
import datetime as dt
bf, bf_aa = (dt.date(2026, 11, 27), dt.date(2026, 11, 30)), (dt.date(2025, 11, 28), dt.date(2025, 12, 1))   # CCS; mismo día de la semana: 52 semanas antes
assert (bf[0] - bf_aa[0]).days == 364 and bf[0].weekday() == bf_aa[0].weekday() == 4
E2 = {"obs_dia": num(ov / 10, 2), "obs_ventas": num(ov, 1), "obs_cierre": num(V + ov), "obs_holgura": num(ov - (OBJ - V), 1),
      "plan_total": clp(Gp + Mp), "plan_margen": clp(REST - Gp - Mp), "gasto_final_plan": clp(G + Gp + Mp),
      "etapa1_dia": clp(sum(b1.values())), "etapa2_dia": clp(sum(b2.values())), "etapa1_total": clp(sum(b1.values()) * 6), "etapa2_total": clp(sum(b2.values()) * 4),
      "base_gasto": clp(bg), "base_cierre_gasto": clp(G + bg), "reserva": clp(REST - bg), "reserva_dia": clp((Gp + Mp - bg) / 4), "base_recorte": pct(1 - sum(b1.values()) / prom(td[-7:]), 0),
      "bf_ini": bf[0].strftime("%d/%m"), "bf_fin": bf[1].strftime("%d/%m"), "bf_aa_ini": bf_aa[0].strftime("%d/%m/%Y"), "bf_aa_fin": bf_aa[1].strftime("%d/%m/%Y"),
      "bf_pedir_desde": (bf_aa[0] - dt.timedelta(days=21)).strftime("%d/%m/%Y"), "bf_pedir_hasta": (bf_aa[1] + dt.timedelta(days=2)).strftime("%d/%m/%Y"), "bf_dias_nov_aa": "3", "bf_dias_nov": "4"}
for k, v in E2.items():
    if C.get(k) != v: mal.append((k, C.get(k), v))
    else: ok += 1
E.update(E2)
assert cv_m / 20 * (cl_m * cpc_m / cv_m) <= b1["Search | Marca"], "El tope de Search Marca no cubre las búsquedas de marca"
pkl = camp(m, "clics_enlace", "Prosp"); p_esp = sum(pc[:11]) / sum(pkl[:11]) * sum(pkl[11:]); inc_adv = sum(vm[11:]) - (p_esp + sum(rc[11:]) + a_base * 9)
E.update(pr_clics_dia_a=num(prom(pkl[:11])), pr_clics_dia_d=num(prom(pkl[11:])), pr_clics_var=pct(prom(pkl[11:]) / prom(pkl[:11]) - 1, 0), pr_esperadas_clics=num(p_esp, 1),
         pr_ritmo_previo=num(prom(pc[:11]) * 9, 1), adv_propias_adverso=num(inc_adv, 1), adv_costo_adic_adverso=clp(a_extra / inc_adv),
         pr_alc_11=num(float(pr[10]["alcance"])), pr_frec_11=num(float(pr[10]["frecuencia"]), 2))
for k in ("pr_clics_dia_a", "pr_clics_dia_d", "pr_clics_var", "pr_esperadas_clics", "pr_ritmo_previo", "adv_propias_adverso", "adv_costo_adic_adverso", "pr_alc_11", "pr_frec_11"):
    if C.get(k) != E[k]: mal.append((k, C.get(k), E[k]))
    else: ok += 1
tmk = [r for r in t if esm(r)]
E5 = {"pmax_clics_total": num(S(pmx, "clics")), "pmax_clics_fuera": num(S(pmx, "clics") - S(px, "clics")), "pmax_clics_fuera_pct": pct(1 - S(px, "clics") / S(pmx, "clics"), 0),
      "ter_marca_cli": num(S(tmk, "clics")), "dia_marca_cli": num(S(mk, "clics")), "ter_marca_imp": num(S(tmk, "impresiones")), "dia_marca_imp": num(S(mk, "impresiones")),
      "pr_clics_11": num(pkl[10]), "pr_clics_12": num(pkl[11])}
for k, v in E5.items():
    if C.get(k) != v: mal.append((k, C.get(k), v))
    else: ok += 1
E.update(E5)
E3 = {"plan_google": clp(Gp), "plan_meta": clp(Mp), "m_gasto_var": "+" + pct(mdp / ma_ - 1, 0), "meta_cuadra_dias_p1": num(sum(1 for x, y in zip(mp[:11], vm[:11]) if x == y))}
for k, v in E3.items():
    if C.get(k) != v: mal.append((k, C.get(k), v))
    else: ok += 1
for k in p["etapa1"]:
    esperado = clp(n(p["etapa1"][k]) * 6 + n(p["etapa2"][k]) * 4)
    if C["plan_gasto"][k] != esperado: mal.append((f"plan_gasto.{k}", C["plan_gasto"][k], esperado))
    else: ok += 1
E.update(E3)
assert cv_m / 20 * (cl_m * cpc_m / cv_m) <= n(p["etapa1"]["Search | Marca"]), "El tope de Search Marca no cubre la demanda de marca"
print(f"Coinciden {ok} cifras; no coinciden {len(mal)}")
for x in mal: print("  DIFERENCIA", x)
sin = sorted(k for k in C if k not in E and not isinstance(C[k], dict))
print("Claves de cifras.json no recalculadas aquí:", sin)
print(f"Plan: Google {clp(Gp)} de {clp(PPTO['google'] - sum(gd))} disponibles ({'OK' if Gp <= PPTO['google'] - sum(gd) else 'EXCEDE'}); Meta {clp(Mp)} de {clp(PPTO['meta'] - sum(md))} ({'OK' if Mp <= PPTO['meta'] - sum(md) else 'EXCEDE'}); total {clp(Gp + Mp)}; cierre {clp(G + Gp + Mp)}")
print("Acumulado Meta vs GA4 fb desde 12/11:", [(int(sum(mp[11:i])), int(sum(vm[11:i]))) for i in range(12, 21)])
print("Acumulado Meta vs sitio completo desde 12/11:", [(int(sum(mp[11:i])), int(sum(site[11:i]))) for i in range(12, 21)])
sys.exit(1 if mal else 0)
