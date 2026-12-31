"""El radar del Ebro frente a MEDSEA (reanálisis en 2023) en los tramos de n1_radares.py."""
import sys,os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np; from datetime import datetime; from concurrent.futures import ThreadPoolExecutor; from deriva import datos as D; V=os.path.join(os.environ['DERIVA_VALIDACION'],'')
n=np.load(V+'contraste.npz'); F=np.load(V+'forz.npy'); T,R,C=(n[k] for k in 'TRC'); a,o=F[:,9],F[:,10]; Q=np.load(V+'radar_DeltaEbro.npy'); M=np.load(V+'medsea.npz')['M']; I=np.flatnonzero(np.isfinite(Q)&np.isfinite(C)&(T<1.7e9))
u=D._versiones(*D.MEDSEA_SERIES[1][:2])[0][3]['timeChunked']; m,t,la,lo=D._zarr_abrir(u); dt=(datetime(1970,1,1)-datetime(1900,1,1)).total_seconds()/60; k=abs(t[None]-(T[I]/60+dt)[:,None]).argmin(1) if len(t)<1e4 else np.searchsorted(t,T[I]/60+dt); ch=np.unique(k//m['chunks'][0]); print(len(I),'tramos',len(ch),'trozos',flush=True)
ia,io=[abs(la[None]-a[I][:,None]).argmin(1),abs(lo[None]-o[I][:,None]).argmin(1)]
def g(c):
    z=[D._zarr_trozo(f'{u}/{v}/{c}.0.0',m['chunks'],m['dtype']) for v in ('uo','vo')]; q=np.flatnonzero(k//m['chunks'][0]==c); h=k[q]%m['chunks'][0]; return q,(z[0][h,ia[q],io[q]]+1j*z[1][h,ia[q],io[q]])/D.KT
W=np.full(len(I),np.nan+0j)
with ThreadPoolExecutor(8) as h:
    for q,z in h.map(g,ch): W[q]=z
W[abs(W)>50]=np.nan; r,q,c=R[I],Q[I],C[I]; j=np.isfinite(W)
for w,x in (('radar',q),('MEDSEA',W),('SOCIB',c),('SOCIB+MEDSEA',(c+W)/2),('mezcla a medias con radar',(c+W)/4+q/2)): d=abs(r-x)[j]; print(f'{w:26} n={j.sum()} mediano {np.median(d):.2f} <=0,3 {np.mean(d<=.3):.0%}')

# El radar como previsión: con las 36 h anteriores a cada tramo, horas después.
X={m:dict(np.load(V+f'rad_DeltaEbro_{m}.npz')) for m in ('202304','202305','202306','202307')}; tt=np.concatenate([x['t'] for x in X.values()]); zz=np.concatenate([x['z'] for x in X.values()]); x0=X['202305']; s=np.argsort(x0['la']); la,lo,zz=x0['la'][s],x0['lo'],zz[:,s]
E0=datetime(1970,1,1); from datetime import timedelta
def pre(i,h):
    t=T[I[i]]/3600; f=np.floor(t)-h; k=(tt>f-36)&(tt<=f)
    if k.sum()<18: return np.nan
    a0,o0=abs(la-a[I[i]]).argmin(),abs(lo-o[I[i]]).argmin(); A,B=slice(max(a0-2,0),a0+3),slice(max(o0-2,0),o0+3); q=D.Radar('x',[E0+timedelta(hours=float(y)) for y in tt[k]],la[A],lo[B],zz[k][:,A,B]); g=E0+timedelta(hours=float(t))
    y=q._en_punto(q._media,a[I[i]],o[I[i]])+q._en_punto(q._inercial,a[I[i]],o[I[i]])*np.exp(-1j*q._giro*((g-q.ultima)/D.HORA)); return y[0]
for h in (0,6,12,24,36):
    y=np.array([pre(i,h) for i in range(len(I))]); j=np.isfinite(y)&np.isfinite(W); mo=(c+W)/2; print(f'+{h} h n={j.sum()}',*(f'| {n} {np.median(abs(r-v)[j]):.2f} {np.mean(abs(r-v)[j]<=.3):.0%}' for n,v in (('modelos',mo),('radar',y),('mitad',(mo+y)/2))))
