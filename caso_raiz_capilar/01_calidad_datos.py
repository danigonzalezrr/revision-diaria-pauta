import pandas as pd
pd.set_option('display.width',220); pd.set_option('display.max_columns',30); pd.set_option('display.max_rows',200)
D='datos/raiz_capilar/'
g=pd.read_csv(D+'google_ads_diario.csv',parse_dates=['fecha'])
m=pd.read_csv(D+'meta_ads_diario.csv',parse_dates=['fecha'])
a=pd.read_csv(D+'ga4_compras_por_fuente.csv',parse_dates=['fecha'])
st=pd.read_csv(D+'google_terminos_busqueda.csv')
px=pd.read_csv(D+'google_pmax_terminos_insights.csv')
# QA
for n,df,k in [('google',g,['fecha','campaña']),('meta',m,['fecha','campaña']),('ga4',a,['fecha','fuente_medio'])]:
    print(n, df.shape, 'dups',df.duplicated(k).sum(),'nulls',df.isna().sum().sum(),'fechas',df.fecha.min().date(),df.fecha.max().date(),df.fecha.nunique(), 'grupos',df[k[1]].unique().tolist())
    print((df.groupby(k[1]).size()).to_dict())
print(g.dtypes); print(m.dtypes)
# ticket check
g['tk']=g.valor_conversion_clp/g.conversiones_compra
m['tk']=m.valor_compras_clp/m.compras
a['tk']=a.ingresos_clp/a.compras
print('ticket google',g.tk.describe()); print('ticket meta',m.tk.describe()); print('ticket ga4',a.tk.describe())
# zero conv with value
print('g conv0 val>0',((g.conversiones_compra==0)&(g.valor_conversion_clp>0)).sum(), 'm',((m.compras==0)&(m.valor_compras_clp>0)).sum(),'a',((a.compras==0)&(a.ingresos_clp>0)).sum())
# meta freq check = impresiones/alcance
m['freq_calc']=m.impresiones/m.alcance
print('meta freq diff max',(m.freq_calc-m.frecuencia).abs().max())
m['ctr']=m.clics_enlace/m.impresiones; m['cpm']=m.importe_gastado_clp/m.impresiones*1000
g['ctr']=g.clics/g.impresiones; g['cpc']=g.costo_clp/g.clics
print(m.pivot(index='fecha',columns='campaña',values=['importe_gastado_clp','compras','frecuencia','alcance']).to_string())
print(g.pivot(index='fecha',columns='campaña',values=['costo_clp','conversiones_compra','impresiones','clics']).to_string())
print(a.pivot(index='fecha',columns='fuente_medio',values=['sesiones','compras']).to_string())
