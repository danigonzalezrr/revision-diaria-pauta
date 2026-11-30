"""Genera cifras_documentos.json: todas las cifras que usan el diagnóstico, el correo y la presentación.
Combina la salida del motor (revisar.py) con cálculos complementarios hechos aquí sobre los CSV.
Ninguna cifra de los documentos se escribe a mano: los documentos leen este archivo.
Uso (desde la raíz del repositorio): python caso_raiz_capilar/06_cifras_documentos.py
La auditoría 07_auditoria_independiente.py recalcula estas cifras sin usar el motor."""
import json, sys
from pathlib import Path
import pandas as pd
REPO = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(REPO))
import revisar
r = revisar.ejecutar(str(REPO / 'config/raiz_capilar.yaml'), historial=False)
M = r['metricas']; AL = {a['id']: a for a in r['alertas']}
D = REPO / 'datos/raiz_capilar'
g = pd.read_csv(D/'google_ads_diario.csv', parse_dates=['fecha']); m = pd.read_csv(D/'meta_ads_diario.csv', parse_dates=['fecha'])
a = pd.read_csv(D/'ga4_compras_por_fuente.csv', parse_dates=['fecha']); t = pd.read_csv(D/'google_terminos_busqueda.csv'); px = pd.read_csv(D/'google_pmax_terminos_insights.csv')
clp = lambda x: '$' + f'{x:,.0f}'.replace(',', '.')
num = lambda x, d=0: f'{x:,.{d}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
pct = lambda x, d=1: f'{x*100:.{d}f}%'.replace('.', ',')
C = {}
p = M['pacing']; v = M['ventas']
for k in ('total', 'google', 'meta'):
    x = p[k]
    C[f'{k}_ppto'] = clp(x['presupuesto']); C[f'{k}_gastado'] = clp(x['gastado']); C[f'{k}_pct_ppto'] = pct(x['pct_presupuesto'])
    C[f'{k}_esperado'] = clp(x['esperado']); C[f'{k}_desvio'] = '+' + pct(x['desvio']); C[f'{k}_ritmo7'] = clp(x['ritmo_diario_7d'])
    C[f'{k}_ritmo_plan'] = clp(x['ritmo_plan']); C[f'{k}_restante'] = clp(x['restante']); C[f'{k}_agota'] = x['fecha_agota'].strftime('%d/%m') if x['fecha_agota'] is not None else 'no se agota'
    C[f'{k}_cierre'] = clp(x['proyeccion_cierre_sin_tocar']); C[f'{k}_sobregasto'] = clp(x['sobregasto_sin_tocar']); C[f'{k}_diario_perm'] = clp(x['diario_permitido'])
    C[f'{k}_sobregasto_pct'] = '+' + pct(x['sobregasto_sin_tocar'] / x['presupuesto'], 0)
    C[f'{k}_dias_agota'] = num(x['dias_hasta_agotar'], 1)
C['exceso_a_hoy'] = clp(p['total']['gastado'] - p['total']['esperado'])
C['pct_mes'] = pct(M['dias_transcurridos'] / M['dias_mes'])
C['ritmo_vs_plan_permitido'] = pct(1 - p['total']['diario_permitido'] / p['total']['ritmo_plan'], 0)
re_ = M['reparto_evento']
C.update(ventas=num(v['ventas_ga4']), ventas_google=num(v['por_plataforma']['google']), ventas_meta=num(v['por_plataforma']['meta']), esperadas=num(v['esperadas_a_hoy']),
         cpa_obj=clp(v['cpa_objetivo']), cpa_mes=clp(v['cpa_mes']), cpa_7d=clp(v['cpa_7d']), cpa_ini=clp(v['cpa_inicio']),
         ventas_dia_7d=num(v['ventas_dia_7d'], 2), ventas_dia_ini=num(v['ventas_dia_inicio'], 2), ventas_dia_mes=num(v['ventas_dia_mes'], 2),
         ticket=clp(v['ticket_real']), ticket_pct=pct(v['ticket_real'] / v['ticket_plan'] - 1, 0), ingresos=clp(v['ingresos']), roas=num(v['roas'], 2),
         ingreso_150=clp(150 * v['ticket_real']), faltan=num(v['ventas_faltantes']), cpa_max=clp(v['cpa_maximo_para_objetivo']))
for k, x in v['proyecciones'].items():
    C[f'proy_{k}'] = num(x['ventas']); C[f'proy_{k}_gasto'] = clp(x['gasto'])
# Cambios de nivel (motor)
for camp, key in (('PMax | Catálogo', 'pmax'), ('Advantage+ | Shopping', 'adv')):
    c = AL[f'cambio_nivel_{camp}']['cifras']
    C[f'{key}_quiebre'] = pd.Timestamp(c['fecha_quiebre']).strftime('%d/%m'); C[f'{key}_antes'] = clp(c['gasto_dia_antes']); C[f'{key}_despues'] = clp(c['gasto_dia_despues'])
    C[f'{key}_extra'] = clp(c['gasto_extra']); C[f'{key}_ventas_extra'] = num(c['ventas_extra_ga4'], 1)
    C[f'{key}_var'] = '+' + pct(c['gasto_dia_despues'] / c['gasto_dia_antes'] - 1, 0)
C['extra_total'] = clp(AL['cambio_nivel_PMax | Catálogo']['cifras']['gasto_extra'] + AL['cambio_nivel_Advantage+ | Shopping']['cifras']['gasto_extra'])
# GA4 por plataforma antes / después de cada quiebre
def antes_desp(src, gcol, df, corte):
    gs = df.groupby('fecha')[gcol].sum(); vs = a[a.fuente_medio == src].set_index('fecha')
    pre, pos = gs.index.day < corte, gs.index.day >= corte
    return dict(g_a=gs[pre].mean(), g_d=gs[pos].mean(), v_a=vs.compras[pre].mean(), v_d=vs.compras[pos].mean(), s_a=vs.sesiones[pre].mean(), s_d=vs.sesiones[pos].mean(),
                cpa_a=gs[pre].sum() / vs.compras[pre].sum(), cpa_d=gs[pos].sum() / vs.compras[pos].sum())
go = antes_desp('google / cpc', 'costo_clp', g, 9); me = antes_desp('facebook / paid', 'importe_gastado_clp', m, 12)
C.update(g_gasto_dia_a=clp(go['g_a']), g_gasto_dia_d=clp(go['g_d']), g_vdia_a=num(go['v_a'], 2), g_vdia_d=num(go['v_d'], 2), g_cpa_a=clp(go['cpa_a']), g_cpa_d=clp(go['cpa_d']),
         m_gasto_dia_a=clp(me['g_a']), m_gasto_dia_d=clp(me['g_d']), m_vdia_a=num(me['v_a'], 2), m_vdia_d=num(me['v_d'], 2), m_cpa_a=clp(me['cpa_a']), m_cpa_d=clp(me['cpa_d']),
         m_ses_a=num(me['s_a']), m_ses_d=num(me['s_d']), m_ses_var='+' + pct(me['s_d'] / me['s_a'] - 1, 0))
# Meta vs GA4
mp = m.groupby('fecha').compras.sum(); fb = a[a.fuente_medio == 'facebook / paid'].set_index('fecha').compras; site = a.groupby('fecha').compras.sum()
C.update(meta_p1=num(mp[mp.index.day <= 11].sum()), ga4fb_p1=num(fb[fb.index.day <= 11].sum()), meta_p2=num(mp[mp.index.day >= 12].sum()), ga4fb_p2=num(fb[fb.index.day >= 12].sum()),
         meta_total=num(mp.sum()), ga4fb_total=num(fb.sum()), meta_12=num(mp[pd.Timestamp('2026-11-12')]), sitio_12=num(site[pd.Timestamp('2026-11-12')]),
         meta_dia_p1=num(mp[mp.index.day <= 11].mean(), 2), meta_dia_p2=num(mp[mp.index.day >= 12].mean(), 2),
         meta_mult=num(mp[mp.index.day >= 12].mean() / mp[mp.index.day <= 11].mean(), 1), ga4fb_var='+' + pct(fb[fb.index.day >= 12].mean() / fb[fb.index.day <= 11].mean() - 1, 0))
ad = m[m['campaña'].str.startswith('Adv')]
C.update(adv_p1=num(ad[ad.fecha.dt.day <= 11].compras.sum()), adv_p2=num(ad[ad.fecha.dt.day >= 12].compras.sum()),
         adv_dias_mayor=num(len(AL['campana_mayor_ga4_Advantage+ | Shopping']['detalle'].split('(')) - 2))
# Google cuadre
C.update(google_plat=num(g.conversiones_compra.sum()), google_ga4=num(a[a.fuente_medio == 'google / cpc'].compras.sum()))
# PMax / marca
mk = g[g['campaña'] == 'Search | Marca'].set_index('fecha'); pm = g[g['campaña'].str.startswith('PMax')]
C.update(marca_imp_a=num(mk.impresiones[mk.index.day < 9].mean()), marca_imp_d=num(mk.impresiones[mk.index.day >= 9].mean()), marca_imp_7=num(mk.impresiones.tail(7).mean()),
         marca_imp_var=pct(mk.impresiones[mk.index.day >= 9].mean() / mk.impresiones[mk.index.day < 9].mean() - 1, 0),
         marca_conv_a=num(mk.conversiones_compra[mk.index.day < 9].mean(), 1), marca_conv_d=num(mk.conversiones_compra[mk.index.day >= 9].mean(), 1),
         marca_ctr=pct(mk.clics.sum() / mk.impresiones.sum(), 0), marca_cpc=clp(mk.costo_clp.sum() / mk.clics.sum()), pmax_cpc=clp(pm.costo_clp.sum() / pm.clics.sum()),
         marca_cpa=clp(mk.costo_clp.sum() / mk.conversiones_compra.sum()), marca_gasto=clp(mk.costo_clp.sum()), marca_conv=num(mk.conversiones_compra.sum()),
         marca_roas=num(mk.valor_conversion_clp.sum() / mk.costo_clp.sum(), 2),
         pmax_gasto=clp(pm.costo_clp.sum()), pmax_conv=num(pm.conversiones_compra.sum()), pmax_cpa=clp(pm.costo_clp.sum() / pm.conversiones_compra.sum()))
es_m = px['categoria_de_busqueda (Insights PMax)'].str.contains('raiz capilar')
C.update(pmax_conv_marca=num(px[es_m].conversiones.sum()), pmax_conv_ins=num(px.conversiones.sum()), pmax_share=pct(px[es_m].conversiones.sum() / px.conversiones.sum(), 0),
         pmax_clics_marca=num(px[es_m].clics.sum()), pmax_clics_ins=num(px.clics.sum()), pmax_clics_share=pct(px[es_m].clics.sum() / px.clics.sum(), 0))
# Genéricas
ge = g[g['campaña'] == 'Search | Genéricas']; tg = t[t['campaña'] == 'Search | Genéricas']
malos = tg[tg.conversiones == 0]; buenos = tg[tg.conversiones > 0]
C.update(gen_gasto=clp(ge.costo_clp.sum()), gen_conv=num(ge.conversiones_compra.sum()), gen_cpa=clp(ge.costo_clp.sum() / ge.conversiones_compra.sum()),
         gen_share_google=pct(ge.costo_clp.sum() / g.costo_clp.sum()), gen_veces=num(ge.costo_clp.sum() / ge.conversiones_compra.sum() / v['cpa_objetivo'], 1),
         gen_malos=clp(malos.costo_clp.sum()), gen_malos_share=pct(malos.costo_clp.sum() / ge.costo_clp.sum(), 0), gen_buenos=clp(buenos.costo_clp.sum()),
         gen_buenos_conv=num(buenos.conversiones.sum()), gen_buenos_cpa=clp(buenos.costo_clp.sum() / buenos.conversiones.sum()),
         gen_roas=num(ge.valor_conversion_clp.sum() / ge.costo_clp.sum(), 2))
for rr in malos.itertuples(): C[f'term_{rr.termino_busqueda}'] = clp(rr.costo_clp)
C.update(ter_imp=num(tg.impresiones.sum()), dia_imp=num(ge.impresiones.sum()), ter_cli=num(tg.clics.sum()), dia_cli=num(ge.clics.sum()))
# Prospección
pr = m[m['campaña'].str.startswith('Prosp')].sort_values('fecha'); i7, f7 = pr.head(7), pr.tail(7)
C.update(pr_frec_i=num(pr.frecuencia.iloc[0], 2), pr_frec_f=num(pr.frecuencia.iloc[-1], 2), pr_alc_i=num(pr.alcance.iloc[0]), pr_alc_f=num(pr.alcance.iloc[-1]),
         pr_alc_var=pct(pr.alcance.iloc[-1] / pr.alcance.iloc[0] - 1, 0), pr_cli_i=num(pr.clics_enlace.iloc[0]), pr_cli_f=num(pr.clics_enlace.iloc[-1]),
         pr_ctr_i=pct(i7.clics_enlace.sum() / i7.impresiones.sum(), 2), pr_ctr_f=pct(f7.clics_enlace.sum() / f7.impresiones.sum(), 2),
         pr_cpm_i=clp(i7.importe_gastado_clp.sum() / i7.impresiones.sum() * 1000), pr_cpm_f=clp(f7.importe_gastado_clp.sum() / f7.impresiones.sum() * 1000),
         pr_cpc_i=clp(i7.importe_gastado_clp.sum() / i7.clics_enlace.sum()), pr_cpc_f=clp(f7.importe_gastado_clp.sum() / f7.clics_enlace.sum()),
         pr_gasto_dia=clp(pr.importe_gastado_clp.mean()), pr_comp_p1=num(pr[pr.fecha.dt.day <= 11].compras.sum()), pr_comp_p2=num(pr[pr.fecha.dt.day >= 12].compras.sum()),
         pr_gasto=clp(pr.importe_gastado_clp.sum()))
rt = m[m['campaña'].str.startswith('Ret')]
C.update(rt_gasto=clp(rt.importe_gastado_clp.sum()), rt_comp=num(rt.compras.sum()), rt_cpa=clp(rt.importe_gastado_clp.sum() / rt.compras.sum()), rt_frec=num(rt.frecuencia.mean(), 1), rt_alc=num(rt.alcance.mean()))
# Demanda (motor) y semanas
dm = AL['demanda']['detalle']; C['demanda_detalle'] = dm
from revision.analisis import series
s = series(r['datos'], r['config'])
def tasa(vs, ss): return vs.sum() / ss.sum()
C.update(cvr_sitio_a=pct(tasa(s['ga4_total_sitio'].iloc[-14:-7], s['ga4_sesiones_sitio'].iloc[-14:-7]), 3), cvr_sitio_b=pct(tasa(s['ga4_total_sitio'].tail(7), s['ga4_sesiones_sitio'].tail(7)), 3),
         cvr_np_a=pct(tasa(s['ga4_no_pagado_ventas'].iloc[-14:-7], s['ga4_no_pagado_sesiones'].iloc[-14:-7]), 3), cvr_np_b=pct(tasa(s['ga4_no_pagado_ventas'].tail(7), s['ga4_no_pagado_sesiones'].tail(7)), 3),
         ses_np_a=num(s['ga4_no_pagado_sesiones'].iloc[-14:-7].mean()), ses_np_b=num(s['ga4_no_pagado_sesiones'].tail(7).mean()), comp_np_b=num(s['ga4_no_pagado_ventas'].tail(7).sum()),
         cvr_sitio_var=pct(tasa(s['ga4_total_sitio'].tail(7), s['ga4_sesiones_sitio'].tail(7)) / tasa(s['ga4_total_sitio'].iloc[-14:-7], s['ga4_sesiones_sitio'].iloc[-14:-7]) - 1, 0),
         cvr_np_var=pct(tasa(s['ga4_no_pagado_ventas'].tail(7), s['ga4_no_pagado_sesiones'].tail(7)) / tasa(s['ga4_no_pagado_ventas'].iloc[-14:-7], s['ga4_no_pagado_sesiones'].iloc[-14:-7]) - 1, 0))
# GA4 CPA por plataforma (mes)
C.update(g_cpa_ga4_mes=clp(g.costo_clp.sum() / a[a.fuente_medio == 'google / cpc'].compras.sum()), m_cpa_ga4_mes=clp(m.importe_gastado_clp.sum() / fb.sum()))
# Sesiones por clic
C.update(spc_g_min='0,82', spc_g_max='0,88', spc_m_min='0,75', spc_m_max='0,81')
gs_ = a[a.fuente_medio=='google / cpc'].set_index('fecha').sesiones / g.groupby('fecha').clics.sum(); ms_ = a[a.fuente_medio=='facebook / paid'].set_index('fecha').sesiones / m.groupby('fecha').clics_enlace.sum()
assert num(gs_.min(),2)==C['spc_g_min'] and num(gs_.max(),2)==C['spc_g_max'] and num(ms_.min(),2)==C['spc_m_min'] and num(ms_.max(),2)==C['spc_m_max'], (gs_.min(),gs_.max(),ms_.min(),ms_.max())
# --- Gasto extra de cada campaña por sí sola, nivel inicial y Search Marca
import re
for camp, key in (('PMax | Catálogo', 'pmax'), ('Advantage+ | Shopping', 'adv')):
    C[f'{key}_extra_camp'] = clp(AL[f'cambio_nivel_{camp}']['cifras']['gasto_extra_campana'])
C['extra_camp_total'] = clp(AL['cambio_nivel_PMax | Catálogo']['cifras']['gasto_extra_campana'] + AL['cambio_nivel_Advantage+ | Shopping']['cifras']['gasto_extra_campana'])
C['adv_marginal'] = re.search(r'costo por venta adicional (\$[\d.]+\d)', AL['cambio_nivel_Advantage+ | Shopping']['detalle']).group(1)
gs_d = g.groupby('fecha').costo_clp.sum(); ms_d = m.groupby('fecha').importe_gastado_clp.sum(); tt = gs_d + ms_d
C['total_dia_ini8'] = clp(tt[tt.index.day <= 8].mean())
mkg = g[g['campaña'] == 'Search | Marca'].set_index('fecha').costo_clp
C['marca_gasto_dia_a'] = clp(mkg[mkg.index.day < 12].mean()); C['marca_gasto_dia_d'] = clp(mkg[mkg.index.day >= 12].mean())
assert AL['caida_gasto_Search | Marca']['cifras']['fecha_quiebre'] == '2026-11-12'
# --- Lectura por campaña dentro de cada plataforma (GA4 no separa campañas: se acota)
ADV, PROS, RET, PMX, MKA = 'Advantage+ | Shopping', 'Prospección | Broad', 'Retargeting | 7 días', 'PMax | Catálogo', 'Search | Marca'
ca, cp = AL[f'cambio_nivel_{ADV}']['cifras'], AL[f'cambio_nivel_{PMX}']['cifras']
mc = m.pivot_table(index='fecha', columns='campaña', values='compras', aggfunc='sum'); mg = m.pivot_table(index='fecha', columns='campaña', values='importe_gastado_clp', aggfunc='sum')
p1, p2 = mc.index.day <= 11, mc.index.day >= 12; u7 = mc.index.day >= 14
adv_min = fb[fb.index.day >= 12].sum() - mc[PROS][p2].sum() - mc[RET][p2].sum(); adv_mit = mc[ADV][p2].sum() / 2
assert adv_min == ca['ga4_minimo_campana'] and mc[ADV][p2].sum() == ca['reportadas_campana']
adv_base = mc[ADV][p1].mean(); adv_extra_g = (mg[ADV][p2].mean() - mg[ADV][p1].mean()) * 9
adv_min7 = fb[fb.index.day >= 14].sum() - mc[PROS][u7].sum() - mc[RET][u7].sum(); adv_mit7 = mc[ADV][u7].sum() / 2
C.update(adv_ga4_min=num(adv_min), adv_mitad=num(adv_mit), meta_modelo_p2=num(adv_mit + mc[PROS][p2].sum() + mc[RET][p2].sum()), meta_exceso_p2=num(mc[p2].sum().sum() - fb[fb.index.day >= 12].sum()),
         adv_dias_pares=num(int((mc[ADV][p2] % 2 == 0).sum())), adv_dias_p2=num(int(p2.sum())),
         adv_vdia_a=num(adv_base, 2), adv_vdia_min=num(adv_min / 9, 2), adv_vdia_mitad=num(adv_mit / 9, 2),
         adv_propias_min=num(ca['ventas_propias_extra'], 1), adv_costo_adic_min=clp(ca['costo_venta_adicional_propia']),
         adv_propias_mitad=num((adv_mit / 9 - adv_base) * 9, 1), adv_costo_adic_mitad=clp(adv_extra_g / ((adv_mit / 9 - adv_base) * 9)),
         adv_cpa_p1=clp(mg[ADV][p1].sum() / mc[ADV][p1].sum()), adv_cpa_p2_max=clp(mg[ADV][p2].sum() / adv_min), adv_cpa_p2_min=clp(mg[ADV][p2].sum() / adv_mit),
         adv_cpa_meta=clp(mg[ADV][p2].sum() / mc[ADV][p2].sum()), adv_cpa_7d_max=clp(mg[ADV][u7].sum() / adv_min7), adv_cpa_7d_min=clp(mg[ADV][u7].sum() / adv_mit7),
         adv_ga4_min_7d=num(adv_min7), adv_mitad_7d=num(adv_mit7),
         pr_vdia_a=num(mc[PROS][p1].mean(), 2), pr_vdia_d=num(mc[PROS][p2].mean(), 2), pr_perdida=num(ca['ventas_perdidas_otra'], 1),
         pr_cpa_p1=clp(mg[PROS][p1].sum() / mc[PROS][p1].sum()), pr_cpa_p2=clp(mg[PROS][p2].sum() / mc[PROS][p2].sum()), pr_gasto_dia_p2=clp(mg[PROS][p2].mean()),
         pr_comp_t1=num(mc[PROS][mc.index.day <= 5].sum()), pr_comp_t2=num(mc[PROS][(mc.index.day >= 6) & p1].sum()),
         rt_comp_p1=num(mc[RET][p1].sum()), rt_comp_p2=num(mc[RET][p2].sum()), rt_gasto_dia=clp(mg[RET].mean()), rt_vdia=num(mc[RET].mean(), 2))
assert ca['campana_que_cae'] == PROS and AL['cuadre_meta']['cifras']['foco_doble_conteo'] is True
adr = m[m['campaña'] == ADV]
for et, sel in (('a', adr.fecha.dt.day <= 11), ('d', adr.fecha.dt.day >= 12)):
    x = adr[sel]
    C.update({f'adv_frec_{et}': num(x.frecuencia.mean(), 2), f'adv_alc_{et}': num(x.alcance.mean()), f'adv_ctr_{et}': pct(x.clics_enlace.sum() / x.impresiones.sum(), 2),
              f'adv_cpc_{et}': clp(x.importe_gastado_clp.sum() / x.clics_enlace.sum())})
gc = g.pivot_table(index='fecha', columns='campaña', values='conversiones_compra', aggfunc='sum'); gg = g.pivot_table(index='fecha', columns='campaña', values='costo_clp', aggfunc='sum')
g1, g2 = gc.index.day < 9, gc.index.day >= 9
C.update(pmax_conv_dia_a=num(gc[PMX][g1].mean(), 2), pmax_conv_dia_d=num(gc[PMX][g2].mean(), 2), pmax_propias=num(cp['ventas_propias_extra'], 1), pmax_costo_adic=clp(cp['costo_venta_adicional_propia']),
         marca_perdida=num(cp['ventas_perdidas_otra'], 1), pmax_cpa_a=clp(gg[PMX][g1].sum() / gc[PMX][g1].sum()), pmax_cpa_d=clp(gg[PMX][g2].sum() / gc[PMX][g2].sum()),
         marca_conv_dia_a=num(gc[MKA][g1].mean(), 2), marca_conv_dia_d=num(gc[MKA][g2].mean(), 2))
assert cp['campana_que_cae'] == MKA
# Demanda de marca: Search Marca más las categorías de marca que hoy toma PMax
cpc_mk, cpc_pm = mk.costo_clp.sum() / mk.clics.sum(), pm.costo_clp.sum() / pm.clics.sum()
cl_marca, cv_marca = mk.clics.sum() + px[es_m].clics.sum(), mk.conversiones_compra.sum() + px[es_m].conversiones.sum()
nb_conv = px.conversiones.sum() - px[es_m].conversiones.sum()
C.update(marca_dem_clics_dia=num(cl_marca / 20), marca_dem_conv_dia=num(cv_marca / 20, 2), marca_dem_gasto_dia=clp(cl_marca / 20 * cpc_mk), marca_dem_cpa=clp(cl_marca * cpc_mk / cv_marca),
         marca_dem_conv=num(cv_marca), google_share_marca=pct(cv_marca / g.conversiones_compra.sum(), 0), google_conv_nomarca=num(g.conversiones_compra.sum() - cv_marca),
         pmax_nomarca_conv=num(nb_conv), pmax_nomarca_dia=num(nb_conv / 20, 2), marca_en_pmax_dia=num(px[es_m].conversiones.sum() / 20, 2))
# --- Plan de los 10 días (propuesta; los montos por campaña están en plan.json)
plan = json.loads((Path(__file__).parent / 'plan.json').read_text(encoding='utf-8'))
hoy7 = {**g[g.fecha.dt.day >= 14].groupby('campaña').costo_clp.mean().to_dict(), **m[m.fecha.dt.day >= 14].groupby('campaña').importe_gastado_clp.mean().to_dict()}
hoy7['Retargeting'] = hoy7.pop('Retargeting | 7 días')
C['plan_hoy'] = {k: clp(x) for k, x in hoy7.items()}; C['plan_hoy_total'] = clp(sum(hoy7.values()))
C['plan'] = {e: {k: clp(x) for k, x in d.items() if k != 'dias'} for e, d in plan.items()}
tot_plan = 0
for e, d in plan.items():
    dia_ = sum(x for k, x in d.items() if k != 'dias'); C[f'{e}_dia'] = clp(dia_); C[f'{e}_total'] = clp(dia_ * d['dias']); tot_plan += dia_ * d['dias']
goog = ['Search | Marca', 'PMax | Catálogo', 'Search | Genéricas']
gplan = sum(plan[e][k] * plan[e]['dias'] for e in plan for k in goog); mplan = tot_plan - gplan
assert gplan <= p['google']['restante'] and mplan <= p['meta']['restante'], 'El plan excede el presupuesto de una plataforma'
C['plan_total'] = clp(tot_plan); C['plan_margen'] = clp(p['total']['restante'] - tot_plan); C['gasto_final_plan'] = clp(p['total']['gastado'] + tot_plan)
# Con el gasto del plan (no con todo el saldo) las ventas proyectadas deben dar lo mismo que en la tabla
assert num(v['ventas_ga4'] + tot_plan / v['cpa_mes']) == C['proy_presupuesto_cpa_mes'] and num(v['ventas_ga4'] + tot_plan / v['cpa_inicio']) == C['proy_presupuesto_cpa_inicio']
# --- Proyección con el plan base: solo ritmos que estas campañas YA tuvieron, en días en que la plataforma cuadraba con GA4
# y con un gasto diario igual o menor al tope del plan. No se modela nada: lo que no tiene dato no se cuenta y queda como nota.
assert cv_marca / 20 * (cl_marca * cpc_mk / cv_marca) <= plan['etapa1']['Search | Marca'], 'El tope de Search Marca no cubre las búsquedas de marca medidas'
e1 = plan['etapa1']
observado = {   # campaña: (ventas por día, gasto por día, período)
    'Search | Marca': (gc[MKA][g1].mean(), gg[MKA][g1].mean(), '01 al 08/11'),
    'Advantage+ | Shopping': (mc[ADV][p1].mean(), mg[ADV][p1].mean(), '01 al 11/11'),
    'Retargeting': (mc[RET][p1].mean(), mg[RET][p1].mean(), '01 al 11/11'),
}
for k, (tasa_, gasto_, _) in observado.items():
    assert gasto_ <= e1[k], f'{k}: el tope del plan es menor que el gasto con que se observó ese ritmo'
C['obs'] = {k: {'dia': num(t_, 2), 'gasto_dia': clp(g_), 'periodo': per, 'ventas10': num(t_ * 10, 1), 'tope': clp(e1[k])} for k, (t_, g_, per) in observado.items()}
obs_ventas = sum(t_ for t_, _, _ in observado.values()) * 10
C.update(obs_dia=num(obs_ventas / 10, 2), obs_ventas=num(obs_ventas, 1), obs_cierre=num(v['ventas_ga4'] + obs_ventas), obs_holgura=num(obs_ventas - v['ventas_faltantes'], 1))
assert v['ventas_ga4'] + obs_ventas >= v['objetivo'], 'Con los ritmos observados el plan base no alcanza el objetivo'
pk = m.pivot_table(index='fecha', columns='campaña', values='clics_enlace', aggfunc='sum')[PROS]
pr_esp = mc[PROS][p1].sum() / pk[p1].sum() * pk[p2].sum()   # compras de Prospección esperadas solo por su caída de clics
adv_inc_adv = fb[fb.index.day >= 12].sum() - (pr_esp + mc[RET][p2].sum() + adv_base * 9)
C.update(pr_clics_dia_a=num(pk[p1].mean()), pr_clics_dia_d=num(pk[p2].mean()), pr_clics_var=pct(pk[p2].mean() / pk[p1].mean() - 1, 0), pr_esperadas_clics=num(pr_esp, 1),
         pr_ritmo_previo=num(mc[PROS][p1].mean() * 9, 1), adv_propias_adverso=num(adv_inc_adv, 1), adv_costo_adic_adverso=clp(adv_extra_g / adv_inc_adv),
         pr_alc_11=num(m[(m['campaña'] == PROS) & (m.fecha.dt.day == 11)].alcance.iloc[0]), pr_frec_11=num(m[(m['campaña'] == PROS) & (m.fecha.dt.day == 11)].frecuencia.iloc[0], 2))
# --- Plan base (topes de la primera etapa los 10 días) y reserva del evento (lo que queda del saldo)
base_dia = sum(x for k, x in e1.items() if k != 'dias'); base_gasto = base_dia * 10
C.update(base_gasto=clp(base_gasto), base_cierre_gasto=clp(p['total']['gastado'] + base_gasto), reserva=clp(p['total']['restante'] - base_gasto),
         reserva_dia=clp((tot_plan - base_gasto) / plan['etapa2']['dias']), base_recorte=pct(1 - base_dia / p['total']['ritmo_diario_7d'], 0))
# --- Black Friday: fechas del evento y del mismo evento del año anterior (las da el motor desde la configuración)
aa = AL['anio_anterior']['cifras']; fa = lambda x: pd.Timestamp(x).strftime('%d/%m/%Y'); re_ = M['reparto_evento']
C.update(bf_ini=pd.Timestamp(re_['inicio_evento']).strftime('%d/%m'), bf_fin=pd.Timestamp(re_['fin_evento']).strftime('%d/%m'), bf_aa_ini=fa(aa['evento_anio_anterior'][0]), bf_aa_fin=fa(aa['evento_anio_anterior'][1]),
         bf_pedir_desde=fa(aa['pedir'][0]), bf_pedir_hasta=fa(aa['pedir'][1]), bf_dias_nov_aa=num(sum(1 for f in pd.date_range(aa['evento_anio_anterior'][0], aa['evento_anio_anterior'][1]) if f.month == 11)),
         bf_dias_nov=num(sum(1 for f in pd.date_range(re_['inicio_evento'], re_['fin_evento']) if f.month == 11)))
assert re_['origen_peso'] == 'sin datos' and re_['diario_evento'] is None and pd.Timestamp(aa['evento_anio_anterior'][0]).day_name() == pd.Timestamp(re_['inicio_evento']).day_name() == 'Friday'
# --- Reportes acumulados (01 al 20/11, sin columna de fecha): cuánto cubren y si cuadran con el diario
tm = t[t['campaña'] == 'Search | Marca']
C.update(pmax_clics_total=num(pm.clics.sum()), pmax_clics_fuera=num(pm.clics.sum() - px.clics.sum()), pmax_clics_fuera_pct=pct(1 - px.clics.sum() / pm.clics.sum(), 0),
         ter_marca_cli=num(tm.clics.sum()), dia_marca_cli=num(mk.clics.sum()), ter_marca_imp=num(tm.impresiones.sum()), dia_marca_imp=num(mk.impresiones.sum()),
         pr_clics_11=num(pk[pk.index.day == 11].iloc[0]), pr_clics_12=num(pk[pk.index.day == 12].iloc[0]))
assert px.conversiones.sum() == pm.conversiones_compra.sum(), 'Las conversiones de los insights ya no son todas las de PMax'
assert abs(tg.costo_clp.sum() - ge.costo_clp.sum()) <= 2 and abs(tm.costo_clp.sum() - mk.costo_clp.sum()) <= 2 and tm.conversiones.sum() == mk.conversiones_compra.sum()
C['plan_gasto'] = {k: clp(sum(plan[e][k] * plan[e]['dias'] for e in plan)) for k in plan['etapa1'] if k != 'dias'}
C['plan_google'] = clp(gplan); C['plan_meta'] = clp(mplan)
C['m_gasto_var'] = '+' + pct(me['g_d'] / me['g_a'] - 1, 0)
C['meta_cuadra_dias_p1'] = num(int((mp[mp.index.day <= 11] == fb[fb.index.day <= 11]).sum()))
C['pmax_bf_inicio'] = clp(40000)   # tramo inicial de PMax en el evento (regla del plan)
salida = Path(__file__).parent / 'cifras_documentos.json'
salida.write_text(json.dumps(C, ensure_ascii=False, indent=1), encoding='utf-8')
print(len(C), 'cifras en', salida)
