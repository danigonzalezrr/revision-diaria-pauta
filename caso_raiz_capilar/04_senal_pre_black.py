"""Busca señales de 'espera del Black Friday' en GA4: si la tasa de conversión cae en todas las fuentes
(incluidas orgánico y directo, que no dependen de la pauta), la baja es de demanda y no de la pauta."""
import pandas as pd
a = pd.read_csv('datos/raiz_capilar/ga4_compras_por_fuente.csv', parse_dates=['fecha'])
a['semana'] = pd.cut(a.fecha.dt.day, [0, 7, 14, 20], labels=['01-07', '08-14', '15-20'])
a['grupo'] = a.fuente_medio.map(lambda s: 'pagado' if s in ('google / cpc', 'facebook / paid') else 'no pagado')
for col in ['fuente_medio', 'grupo']:
    t = a.groupby([col, 'semana'], observed=True).agg(ses=('sesiones', 'sum'), comp=('compras', 'sum'), ing=('ingresos_clp', 'sum'), dias=('fecha', 'nunique'))
    t['ses_dia'] = (t.ses / t.dias).round(0); t['comp_dia'] = (t.comp / t.dias).round(2)
    t['cvr_%'] = (t.comp / t.ses * 100).round(3); t['ticket'] = (t.ing / t.comp).round(0)
    print(t, '\n')
tot = a.groupby('semana', observed=True).agg(ses=('sesiones', 'sum'), comp=('compras', 'sum'), dias=('fecha', 'nunique'))
tot['cvr_%'] = (tot.comp / tot.ses * 100).round(3); tot['comp_dia'] = (tot.comp / tot.dias).round(2)
print('TOTAL SITIO\n', tot)
# dia de semana (01/11/2026 es domingo)
a['dow'] = a.fecha.dt.day_name()
print(a[a.grupo == 'pagado'].groupby('dow').compras.mean().round(2))
