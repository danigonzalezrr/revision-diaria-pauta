"""Segunda pasada: busca cualquier inconsistencia interna o anomalía diaria en los 5 archivos."""
import pandas as pd, numpy as np
pd.set_option('display.width', 220); pd.set_option('display.max_columns', 30); pd.set_option('display.max_rows', 100)
D = 'datos/raiz_capilar/'
g = pd.read_csv(D+'google_ads_diario.csv', parse_dates=['fecha'])
m = pd.read_csv(D+'meta_ads_diario.csv', parse_dates=['fecha'])
a = pd.read_csv(D+'ga4_compras_por_fuente.csv', parse_dates=['fecha'])
st = pd.read_csv(D+'google_terminos_busqueda.csv'); px = pd.read_csv(D+'google_pmax_terminos_insights.csv')
def show(t, df): print(f'\n--- {t} ({len(df)})'); print(df.to_string() if len(df) else 'sin casos')

# 1. Coherencia interna por fila
show('Google: conv > clics o clics > impresiones', g[(g.conversiones_compra > g.clics) | (g.clics > g.impresiones)])
show('Meta: compras > clics, clics > impr, alcance > impr', m[(m.compras > m.clics_enlace) | (m.clics_enlace > m.impresiones) | (m.alcance > m.impresiones)])
show('GA4: compras > sesiones o valores negativos', a[(a.compras > a.sesiones) | (a[['sesiones','compras','ingresos_clp']] < 0).any(axis=1)])
show('Valores negativos en plataformas', pd.concat([g[(g.select_dtypes('number') < 0).any(axis=1)], m[(m.select_dtypes('number') < 0).any(axis=1)]]))
# 2. Valor por compra fuera de rango (ticket ~30k)
for n, df, c, v in [('google', g, 'conversiones_compra', 'valor_conversion_clp'), ('meta', m, 'compras', 'valor_compras_clp'), ('ga4', a, 'compras', 'ingresos_clp')]:
    t = df[df[c] > 0].assign(tk=lambda d: d[v]/d[c]); show(f'{n}: valor por compra < 20k o > 45k', t[(t.tk < 20000) | (t.tk > 45000)])
# 3. Meta plataforma vs GA4 por día (Meta no puede atribuir más compras que las que GA4 ve en total del sitio)
dm = m.groupby('fecha').compras.sum(); fb = a[a.fuente_medio=='facebook / paid'].set_index('fecha').compras
tot = a.groupby('fecha').compras.sum()
x = pd.DataFrame({'meta': dm, 'ga4_fb': fb, 'ga4_total_sitio': tot}); x['dif'] = x.meta - x.ga4_fb
show('Días con Meta > GA4 facebook / paid', x[x.dif > 0])
show('Días con Meta > TODAS las compras del sitio en GA4', x[x.meta > x.ga4_total_sitio])
adv = m[m.campaña.str.startswith('Adv')].set_index('fecha').compras
show('Días con Advantage+ solo > GA4 facebook / paid', pd.DataFrame({'adv': adv, 'ga4_fb': fb})[adv > fb])
# 4. Sesiones GA4 por clic, por día (UTMs rotas se verían como caídas bruscas)
for src, df, cl in [('google / cpc', g, 'clics'), ('facebook / paid', m, 'clics_enlace')]:
    r = (a[a.fuente_medio==src].set_index('fecha').sesiones / df.groupby('fecha')[cl].sum())
    print(f'\nsesiones/clic {src}: min {r.min():.3f} ({r.idxmin().date()}) max {r.max():.3f} ({r.idxmax().date()}) media {r.mean():.3f} desv {r.std():.3f}')
# 5. Saltos diarios de gasto por campaña (>40% vs día anterior)
for n, df, sp in [('google', g, 'costo_clp'), ('meta', m, 'importe_gastado_clp')]:
    p = df.pivot(index='fecha', columns='campaña', values=sp); ch = p.pct_change()
    show(f'{n}: saltos de gasto diario > 40%', ch[(ch.abs() > 0.4)].stack().rename('var').to_frame().join(p.stack().rename('gasto')))
# 6. Métricas de eficiencia por campaña y semana (CPC, CPM, CTR)
g['sem'] = pd.cut(g.fecha.dt.day, [0,7,14,20], labels=['01-07','08-14','15-20']); m['sem'] = pd.cut(m.fecha.dt.day, [0,7,14,20], labels=['01-07','08-14','15-20'])
t = g.groupby(['campaña','sem'], observed=True)[['impresiones','clics','costo_clp','conversiones_compra']].sum()
t['ctr%'] = (t.clics/t.impresiones*100).round(2); t['cpc'] = (t.costo_clp/t.clics).round(0); t['cvr%'] = (t.conversiones_compra/t.clics*100).round(2); print('\n', t)
t = m.groupby(['campaña','sem'], observed=True)[['impresiones','clics_enlace','importe_gastado_clp','compras']].sum()
t['ctr%'] = (t.clics_enlace/t.impresiones*100).round(2); t['cpm'] = (t.importe_gastado_clp/t.impresiones*1000).round(0); t['cpc'] = (t.importe_gastado_clp/t.clics_enlace).round(0); print('\n', t)
# 7. Reportes sin fecha: comparar contra diario
print('\nTérminos vs diario por campaña')
s = st.groupby('campaña')[['impresiones','clics','costo_clp','conversiones']].sum()
d = g.groupby('campaña')[['impresiones','clics','costo_clp','conversiones_compra']].sum().rename(columns={'conversiones_compra':'conversiones'})
print((s - d.loc[s.index]).rename(columns=lambda c: 'dif_'+c))
st['ctr%'] = (st.clics/st.impresiones*100).round(2); st['cpc'] = (st.costo_clp/st.clics).round(0); print(st)
print('\nPMax insights vs diario: conv', px.conversiones.sum(), 'vs', g[g.campaña.str.startswith('PMax')].conversiones_compra.sum(),
      '| clics', px.clics.sum(), 'vs', g[g.campaña.str.startswith('PMax')].clics.sum(), '| impr', px.impresiones.sum(), 'vs', g[g.campaña.str.startswith('PMax')].impresiones.sum())
px['ctr%'] = (px.clics/px.impresiones*100).round(2); px['cvr%'] = (px.conversiones/px.clics*100).round(2); print(px)
# 8. Día de la semana (ventas pagadas GA4 sumadas por fecha)
p = a[a.fuente_medio.isin(['google / cpc','facebook / paid'])].groupby('fecha').compras.sum()
print('\nVentas pagadas GA4 por día de semana (promedio):'); print(p.groupby(p.index.day_name()).agg(['mean','count']).round(2))
# 9. Peso de cada fuente en GA4 y compras sin atribuir a medios
print('\nGA4 total sitio', a.compras.sum(), 'pagado', p.sum(), 'no pagado', a.compras.sum()-p.sum())
