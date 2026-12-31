"""Viento y corriente de las boyas y estaciones de Copernicus frente a los modelos, del 1 al 24 de diciembre de 2026."""
import sys,os,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import requests,numpy as np,netCDF4 as N; from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor; from deriva import datos as D; import threading; L=threading.Lock()  # netCDF no admite hilos
V=os.path.join(os.environ['DERIVA_VALIDACION'],''); U='https://s3.waw3-1.cloudferro.com/mdl-native-03/native/INSITU_MED_PHYBGCWAV_DISCRETE_MYNRT_013_035/cmems_obs-ins_med_phybgcwav_mynrt_na_irr_202311/latest/'
E=['IR_TS_MO_VillajoyosaBuoy']+['MO_TS_MO_'+x for x in '61141 61499 PORTO-COLOM CABRERA CALA-MILLOR SON-BOU LA-MOLA MURO GALFI BARBARIA'.split()]  # las de Puertos (IR_TS_MO_6100197, 430, 280, 281 y 196) se pasaron antes
A,B=datetime(2026,12,1),datetime(2026,12,24)
def leer(e,d):
    r=requests.get(f'{U}{d:%Y%m%d}/{e}_{d:%Y%m%d}.nc',timeout=30)
    if r.status_code!=200: return None
    with L: return abrir(r)
def abrir(r):
    x=N.Dataset('x',memory=r.content); t=np.round(np.array(x['TIME'][:])*24).astype(int); z=np.array(x['DEPH'][:]).ravel(); o={'lat':float(np.ravel(x['LATITUDE'][:])[0]),'lon':float(np.ravel(x['LONGITUDE'][:])[0])}
    for q,(v,p) in {'viento':('WSPD','WDIR'),'corriente':('HCSP','HCDT')}.items():
        if v not in x.variables: continue
        g=lambda k:np.ma.filled(x[k][:].astype(float),np.nan); s,w=g(v),g(p); ok=~np.isin(np.ma.filled(x[v+'_QC'][:],9),(3,4,9))&~np.isin(np.ma.filled(x[p+'_QC'][:],9),(3,4,9)); s[~ok]=np.nan; n=np.isfinite(s*w).sum(0)
        if n.max()==0: continue
        c=n.argmax(); y=s[:,c]*np.exp(1j*np.radians((270 if q=='viento' else 90)-w[:,c]))/D.KT if q=='viento' else s[:,c]*np.exp(1j*np.radians(90-w[:,c]))/D.KT
        o[q]={datetime(1950,1,1)+timedelta(hours=int(h)):complex(np.nanmean(y[(t==h)&np.isfinite(y)])) for h in np.unique(t[np.isfinite(y)])}; o['z_'+q]=float(z[c])
    return o
if __name__=='__main__':
    X0=pickle.load(open(V+'ins_boyas.pkl','rb')) if os.path.exists(V+'ins_boyas.pkl') else {}; ds=[A+timedelta(days=i) for i in range((B-A).days)]
    with ThreadPoolExecutor(16) as h: X={e:X0.get(e) or [x for x in h.map(lambda d:leer(e,d),ds) if x] for e in E}
    pickle.dump({**X0,**X},open(V+'ins_boyas.pkl','wb'))
    def fila(e):
        x=X[e]; 
        if not x: return e+' sin ficheros'
        la,lo=x[-1]['lat'],x[-1]['lon']; s=f'{e[9:]:18} {la:.2f} {lo:.2f}'
        with ThreadPoolExecutor(12) as h:
            for q,ms in (('viento',(('AROME',D.AROME),('ECMWF',D.ECMWF))),('corriente',(('MEDSEA',None),('SMOC',D.SMOC)))):
                m={t:v for y in x for t,v in y.get(q,{}).items()}; 
                if len(m)<24: continue
                alt=next(y['z_'+q] for y in x if 'z_'+q in y); H=max(-alt,.5) if q=='viento' else 0; f=np.log(10/D.RUGOSIDAD_M)/np.log(H/D.RUGOSIDAD_M) if q=='viento' and alt<0 else 1; s+=f' | {q} z={alt:g} n={len(m)} media {np.mean([abs(v) for v in m.values()])*f:.1f}'
                for n,o in ms:
                    c=(D.descargar_medsea(A,B,la,lo,h) if o is None else D.descargar(o,D.VIENTO if q=='viento' else D.CORRIENTE,A,B,la,lo,h))
                    if not c: s+=f' {n} -'; continue
                    t=[k for k in m if c.cubre(k)]; r=np.array([m[k]*f for k in t]); p=np.array([complex(*(w[0] for w in c.en(k,la,lo))) for k in t]); tope=5 if q=='viento' else .3; s+=f' {n} {np.median(abs(r-p)):.2f} ({np.mean(abs(r-p)<=tope):.0%}, sesgo {abs(p).mean()-abs(r).mean():+.1f})'
        return s
    with ThreadPoolExecutor(5) as h: [print(x,flush=True) for x in h.map(fila,E)]
