"""Temperatura del mar de cada modelo frente a las boyas de Puertos del Estado, un mes de cada estación de 2026. Uso: t1_agua.py"""
import sys,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos as D
from datetime import datetime as F, timedelta; from concurrent.futures import ThreadPoolExecutor as T
MESES=['202602','202605','202608','202610']; B=[b for b in D.BOYAS_PUERTOS if b.isdigit()]
def leer(d):
    if 'TEMP' not in d.variables: return None
    z=np.ma.filled(d['TEMP'][:].astype(float),np.nan); z[~np.isin(np.ma.filled(d['TEMP_QC'][:],9),(1,2))]=np.nan
    p=np.ma.filled(d['DEPH'][:].astype(float),np.nan); p=p if p.ndim==2 else p[None]; p=np.nanmedian(p,0)
    k=[i for i in range(z.shape[1]) if 0<=p[min(i,len(p)-1)]<=5 and np.isfinite(z[:,i]).any()]
    if not k: return None
    return float(np.ravel(d['LATITUDE'][:])[0]),float(np.ravel(d['LONGITUDE'][:])[0]),float(p[k[0]]),{t:x for t,x in zip(D._insitu_horas(d),z[:,k[0]]) if np.isfinite(x)}
def boya(b,m):
    try: return D._insitu(f'{D.INSITU_BOYAS}monthly/MO/{m}/IR_TS_MO_{b}_{m}.nc',leer)
    except OSError as e: return None
def medsea():
    u=D._versiones('MEDSEA_ANALYSISFORECAST_PHY_006_013','cmems_mod_med_phy-temp_anfc_4.2km-2D_PT1H-m')[0][3]['geoChunked']; meta=D._json(u+'/.zmetadata')['metadata']; return u,meta['thetao/.zarray'],*(D._zarr_eje(u,meta,e) for e in ('time','latitude','longitude'))
def cerca(e,x): return int(abs(e-x).argmin())
def med(M,la,lo,ts):
    u,m,s,A,O=M; i,j=cerca(A,la),cerca(O,lo); k=[cerca(s,(t-F(1900,1,1)).total_seconds()/60) for t in ts]; C=m['chunks']; q={c:D._zarr_trozo(f'{u}/thetao/{c}.{i//C[1]}.{j//C[2]}',C,m['dtype']) for c in {x//C[0] for x in k}}
    return [float(q[x//C[0]][x%C[0],i%C[1],j%C[2]]) for x in k]
def wmop(d,ps):  # a mediodía, pasada del día
    u=f'{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc'
    try:
        A,O=D._opendap(u,('lat_rho',(539,),'>f8'),('lon_rho',(631,),'>f8')); o=[]
        for la,lo in ps:
            i,j=cerca(A,la),cerca(O,lo); o.append(float(D._opendap(u,(f'temp.temp[4:1:4][{i}:1:{i}][{j}:1:{j}]',(1,),'>f4'))[0][0]) if A[0]<la<A[-1] and O[0]<lo<O[-1] else np.nan)
        return [x if 0<x<40 else np.nan for x in o]
    except OSError: return [np.nan]*len(ps)
SST=D.Modelo('meteofrance_sea_surface_temperature','SST',-80,-180,1/12,2041,4320,24,6,1,360)
with T(16) as h:
    M=h.submit(medsea); X={(b,m):h.submit(boya,b,m) for b in B for m in MESES}; X={k:v.result() for k,v in X.items()}; M=M.result()
    X={k:v for k,v in X.items() if v}; print({(D.BOYAS_PUERTOS[k[0]],k[1]):(round(v[2],1),len(v[3])) for k,v in X.items()})
    P={b:next(v[:2] for k,v in X.items() if k[0]==b) for b in {k[0] for k in X}}; bs=list(P)
    dias=[F(int(m[:4]),int(m[4:]),d,12) for m in MESES for d in range(1,29,3)]
    W={d:h.submit(wmop,d,[P[b] for b in bs]) for d in dias}; E={b:h.submit(med,M,*P[b],dias) for b in bs}
    R=[]
    for n,b in enumerate(bs):
        e=E[b].result()
        for q,d in enumerate(dias):
            v=X.get((b,f'{d:%Y%m}')); x=v and v[3].get(d)
            if x: R.append((b,f'{d:%m}',x,W[d].result()[n],e[q]))
print(len(R),'mediciones')
A=np.array([r[2:] for r in R]); 
for n,k in (('SOCIB WMOP',1),('MEDSEA',2)):
    d=A[:,k]-A[:,0]; ok=np.isfinite(d); print(n,ok.sum(),f'sesgo {d[ok].mean():+.2f} error medio {abs(d[ok]).mean():.2f} máx {abs(d[ok]).max():.1f}',{m:round(float(np.nanmean([abs(r[2+k]-r[2]) for r in R if r[1]==m])),2) for m in sorted({r[1] for r in R})})
j=np.isfinite(A).all(1); print('mismas',j.sum(),abs(A[j,1]-A[j,0]).mean().round(2),abs(A[j,2]-A[j,0]).mean().round(2)); print({m:[round(float(f([r[2] for r in R if r[1]==m])),1) for f in (min,max)] for m in sorted({r[1] for r in R})})
