import pandas as pd
D='datos/raiz_capilar/'
g=pd.read_csv(D+'google_ads_diario.csv',parse_dates=['fecha'])
m=pd.read_csv(D+'meta_ads_diario.csv',parse_dates=['fecha'])
a=pd.read_csv(D+'ga4_compras_por_fuente.csv',parse_dates=['fecha'])
g['p']=(g.fecha.dt.day>=9).map({False:'01-08',True:'09-20'})
x=g.groupby(['campaña','p']).agg(costo=('costo_clp','sum'),conv=('conversiones_compra','sum'),imp=('impresiones','sum'),clics=('clics','sum'),d=('fecha','nunique'))
for c in ['costo','conv','imp','clics']: x[c+'_dia']=x[c]/x.d
print(x.round(1).to_string())
gt=g.groupby('p').agg(costo=('costo_clp','sum'),conv=('conversiones_compra','sum'),d=('fecha','nunique'))
ga=a[a.fuente_medio=='google / cpc'].copy(); ga['p']=(ga.fecha.dt.day>=9).map({False:'01-08',True:'09-20'})
gt['ga4']=ga.groupby('p').compras.sum(); gt['ses']=ga.groupby('p').sesiones.sum()
gt['costo_dia']=gt.costo/gt.d; gt['ga4_dia']=gt.ga4/gt.d; gt['cpa_ga4']=gt.costo/gt.ga4; gt['ses_dia']=gt.ses/gt.d
print(gt.round(1))
# marginal
for name,df,sp,src,cut in [('google',g,'costo_clp','google / cpc',9),('meta',m,'importe_gastado_clp','facebook / paid',12)]:
    s=df.groupby('fecha')[sp].sum(); c=a[a.fuente_medio==src].set_index('fecha').compras
    pre=s.index.day<cut
    sp1=s[pre].mean(); sp2=s[~pre].mean(); c1=c[pre].mean(); c2=c[~pre].mean(); n2=(~pre).sum()
    print(name,'gasto/dia antes',round(sp1),'despues',round(sp2),'ga4/dia antes',round(c1,2),'despues',round(c2,2),
      'gasto extra',round((sp2-sp1)*n2),'ventas extra ga4',round((c2-c1)*n2,1),'cpa marginal',round((sp2-sp1)/(c2-c1)) if c2>c1 else 'n/a (bajan)')
# organic
o=a[a.fuente_medio=='google / organic']; print('organic 01-08',o[o.fecha.dt.day<9].compras.sum(),o[o.fecha.dt.day<9].sesiones.mean(),'09-20',o[o.fecha.dt.day>=9].compras.sum(),o[o.fecha.dt.day>=9].sesiones.mean())
# pacing
G=g.costo_clp.sum(); M=m.importe_gastado_clp.sum()
last7g=g[g.fecha.dt.day>=14].groupby('fecha').costo_clp.sum().mean(); last7m=m[m.fecha.dt.day>=14].groupby('fecha').importe_gastado_clp.sum().mean()
for n,s,b,r in [('google',G,4.4e6,last7g),('meta',M,3.6e6,last7m),('total',G+M,8e6,last7g+last7m)]:
    rem=b-s; print(n,'gastado',s,'pct_ppto',round(s/b*100,1),'restante',rem,'ritmo7d',round(r),'dias hasta agotar',round(rem/r,1),'proy 30/11 sin tocar',round(s+10*r),'sobregasto',round(s+10*r-b),'diario permitido',round(rem/10))
# ga4 paid
p=a[a.fuente_medio.isin(['google / cpc','facebook / paid'])]
d=p.groupby('fecha').compras.sum()
print('ga4 pagado total',d.sum(),'prom dia',d.mean(),'ult7',d[d.index.day>=14].mean(),'ult9',d[d.index.day>=12].mean())
print('cpa ga4 global',(G+M)/d.sum(), 'cpa ga4 12-20', (g[g.fecha.dt.day>=12].costo_clp.sum()+m[m.fecha.dt.day>=12].importe_gastado_clp.sum())/d[d.index.day>=12].sum(),
 'ult7', (g[g.fecha.dt.day>=14].costo_clp.sum()+m[m.fecha.dt.day>=14].importe_gastado_clp.sum())/d[d.index.day>=14].sum())
print('ingresos pagado',p.ingresos_clp.sum(),'roas ga4',p.ingresos_clp.sum()/(G+M))
# Prospeccion first vs last
pr=m[m.campaña.str.startswith('Prosp')]; print(pr[['fecha','frecuencia','alcance','clics_enlace','importe_gastado_clp']].iloc[[0,-1]])
ad=m[m.campaña.str.startswith('Adv')]; print('A+ gasto antes',ad[ad.fecha.dt.day<12].importe_gastado_clp.mean(),'despues',ad[ad.fecha.dt.day>=12].importe_gastado_clp.mean())
