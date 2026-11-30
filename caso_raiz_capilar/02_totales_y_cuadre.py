import pandas as pd
pd.set_option('display.width',220); pd.set_option('display.max_columns',30)
D='datos/raiz_capilar/'
g=pd.read_csv(D+'google_ads_diario.csv',parse_dates=['fecha'])
m=pd.read_csv(D+'meta_ads_diario.csv',parse_dates=['fecha'])
a=pd.read_csv(D+'ga4_compras_por_fuente.csv',parse_dates=['fecha'])
st=pd.read_csv(D+'google_terminos_busqueda.csv')
px=pd.read_csv(D+'google_pmax_terminos_insights.csv')
def per(d): return pd.cut(d.dt.day,[0,11,20],labels=['P1 01-11','P2 12-20'])
for df in (g,m,a): df['p']=per(df.fecha)
print('=== TOTALES')
G=g.costo_clp.sum(); M=m.importe_gastado_clp.sum()
print('Google gasto',G,'conv',g.conversiones_compra.sum(),'valor',g.valor_conversion_clp.sum())
print('Meta gasto',M,'compras',m.compras.sum(),'valor',m.valor_compras_clp.sum())
print('Total gasto',G+M, 'vs esperado', 8e6*20/30, 'pct', (G+M)/(8e6*20/30))
print('Google vs esperado',G,4.4e6*20/30, G/(4.4e6*20/30)); print('Meta vs esperado',M,3.6e6*20/30,M/(3.6e6*20/30))
print(a.groupby('fuente_medio')[['sesiones','compras','ingresos_clp']].sum())
paid=a[a.fuente_medio.isin(['google / cpc','facebook / paid'])]
print('GA4 pagado compras',paid.compras.sum(),'ingresos',paid.ingresos_clp.sum(),'ticket',paid.ingresos_clp.sum()/paid.compras.sum())
print('ticket GA4 total',a.ingresos_clp.sum()/a.compras.sum())
print('=== POR CAMPAÑA Y PERIODO (google)')
x=g.groupby(['campaña','p'],observed=True).agg(costo=('costo_clp','sum'),conv=('conversiones_compra','sum'),val=('valor_conversion_clp','sum'),imp=('impresiones','sum'),clics=('clics','sum'),dias=('fecha','nunique'))
x['costo_dia']=x.costo/x.dias; x['conv_dia']=x.conv/x.dias; x['cpa']=x.costo/x.conv; x['imp_dia']=x.imp/x.dias; x['clics_dia']=x.clics/x.dias; x['cvr']=x.conv/x.clics
print(x.round(1))
y=g.groupby('campaña').agg(costo=('costo_clp','sum'),conv=('conversiones_compra','sum'),val=('valor_conversion_clp','sum')); y['cpa']=y.costo/y.conv; y['roas']=y.val/y.costo; print(y.round(2))
print('=== META')
x=m.groupby(['campaña','p'],observed=True).agg(gasto=('importe_gastado_clp','sum'),compras=('compras','sum'),val=('valor_compras_clp','sum'),imp=('impresiones','sum'),clics=('clics_enlace','sum'),alc_dia=('alcance','mean'),freq=('frecuencia','mean'),dias=('fecha','nunique'))
x['gasto_dia']=x.gasto/x.dias; x['compras_dia']=x.compras/x.dias; x['cpa']=x.gasto/x.compras; x['clics_dia']=x.clics/x.dias; x['cpm']=x.gasto/x.imp*1000; x['ctr%']=x.clics/x.imp*100; x['cvr%']=x.compras/x.clics*100
print(x.round(2))
y=m.groupby('campaña').agg(gasto=('importe_gastado_clp','sum'),compras=('compras','sum'),val=('valor_compras_clp','sum')); y['cpa']=y.gasto/y.compras; y['roas']=y.val/y.gasto; print(y.round(2))
print('=== GA4 POR PERIODO')
x=a.groupby(['fuente_medio','p'],observed=True).agg(ses=('sesiones','sum'),comp=('compras','sum'),ing=('ingresos_clp','sum'),dias=('fecha','nunique'))
x['ses_dia']=x.ses/x.dias; x['comp_dia']=x.comp/x.dias; x['cvr%']=x.comp/x.ses*100
print(x.round(2))
print('=== CUADRE plataforma vs GA4 por periodo')
gp=g.groupby('p',observed=True).agg(gasto=('costo_clp','sum'),conv=('conversiones_compra','sum'),clics=('clics','sum'))
mp=m.groupby('p',observed=True).agg(gasto=('importe_gastado_clp','sum'),conv=('compras','sum'),clics=('clics_enlace','sum'))
ag=a[a.fuente_medio=='google / cpc'].groupby('p',observed=True).agg(ga4=('compras','sum'),ses=('sesiones','sum'))
am=a[a.fuente_medio=='facebook / paid'].groupby('p',observed=True).agg(ga4=('compras','sum'),ses=('sesiones','sum'))
print('GOOGLE'); print(pd.concat([gp,ag],axis=1).assign(ratio=lambda d:d.conv/d.ga4, cpa_ga4=lambda d:d.gasto/d.ga4, ses_por_clic=lambda d:d.ses/d.clics))
print('META'); print(pd.concat([mp,am],axis=1).assign(ratio=lambda d:d.conv/d.ga4, cpa_ga4=lambda d:d.gasto/d.ga4, ses_por_clic=lambda d:d.ses/d.clics))
print('totales: google plat',g.conversiones_compra.sum(),'ga4',a[a.fuente_medio=="google / cpc"].compras.sum(),' meta plat',m.compras.sum(),'ga4',a[a.fuente_medio=="facebook / paid"].compras.sum())
# daily diff
dd=pd.DataFrame({'g_plat':g.groupby('fecha').conversiones_compra.sum(),'g_ga4':a[a.fuente_medio=='google / cpc'].set_index('fecha').compras,'m_plat':m.groupby('fecha').compras.sum(),'m_ga4':a[a.fuente_medio=='facebook / paid'].set_index('fecha').compras,
 'g_clics':g.groupby('fecha').clics.sum(),'g_ses':a[a.fuente_medio=='google / cpc'].set_index('fecha').sesiones,'m_clics':m.groupby('fecha').clics_enlace.sum(),'m_ses':a[a.fuente_medio=='facebook / paid'].set_index('fecha').sesiones,
 'g_gasto':g.groupby('fecha').costo_clp.sum(),'m_gasto':m.groupby('fecha').importe_gastado_clp.sum()})
dd['tot']=dd.g_gasto+dd.m_gasto
print(dd)
print('=== TERMINOS')
st['cpc']=st.costo_clp/st.clics
print(st)
print(st.groupby('campaña')[['impresiones','clics','costo_clp','conversiones']].sum())
print('google diario por campaña total', g.groupby('campaña')[['impresiones','clics','costo_clp','conversiones_compra']].sum())
print(px); print(px.sum(numeric_only=True))
