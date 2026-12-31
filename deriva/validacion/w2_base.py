"""Junta boyas y modelos por horas: {boya: (horas, medido, {modelo: valor})}."""
import os,pickle,numpy as np; from datetime import datetime,timedelta
V=os.path.join(os.environ['DERIVA_VALIDACION'],'viento',''); L=lambda f:pickle.load(open(V+f,'rb')); PASO={'arome':(108,1),'arpege':(186,1),'ecmwf':(312,3)}; KS=list(PASO); N={'canaldeibiza':'Canal de Ibiza','bahiadepalma':'Bahía de Palma','portocolom':'Porto Colom','soller':'Sóller'}
mes=lambda h:(datetime(1970,1,1)+timedelta(hours=int(h))).strftime('%Y-%m')
def base(limpio=True):
    W,A=L('boyas.pkl'),L('archivo.pkl'); o={}
    for b in N:
        hs=np.array(sorted(W[b]['z'])); z=np.array([W[b]['z'][h] for h in hs]); M={}
        for k,(n,p) in PASO.items():
            c=sorted(A[k]); t=np.concatenate([i*n+np.arange(len(A[k][i][b]))*p for i in c]); v=np.concatenate([A[k][i][b] for i in c]); ok=np.isfinite(v); t,v=t[ok],v[ok]
            j=np.searchsorted(t,hs).clip(1,len(t)-1); f=(hs-t[j-1])/(t[j]-t[j-1]); m=(1-f)*v[j-1]+f*v[j]; m[(f<0)|(f>1)|(t[j]-t[j-1]>p)]=np.nan; M[k]=m
        ok=np.isfinite(sum(M.values()))&(abs(z)<80); ms=np.array([mes(h) for h in hs])
        if limpio: ok&=~np.isin(ms,MALOS.get(b,()))
        o[b]=(hs[ok],z[ok],{k:M[k][ok] for k in KS},ms[ok])
    return o
# Sensores que medían mal aunque SOCIB los dé por buenos: Porto Colom daba menos de la mitad del viento hasta que cambió
# en noviembre de 2025, y la Bahía de Palma, cientos de nudos en 2024. En marzo-abril y octubre de 2026 apenas hay horas.
MALOS={'portocolom':[f'{y}-{m:02d}' for y in (2024,2025) for m in range(1,13) if (y,m)<(2025,11)]+['2026-03','2026-04','2026-10'],'bahiadepalma':[f'2024-{m:02d}' for m in range(1,13)]}
def pares():
    """Previsiones de los últimos 3 meses: {boya: [antelación h, hora, medido, {modelo}]} por pasada."""
    W,P=L('boyas.pkl'),L('pasadas.pkl'); o={}
    E=datetime(1970,1,1)
    for b in N:
        r=[]
        for t in sorted(set.union(*(set(P[k]) for k in KS))):
            h0=int((t-E).total_seconds()//3600)
            for h in range(0,121):
                z=W[b]['z'].get(h0+h)
                if z is None or abs(z)>80 or mes(h0+h) in MALOS.get(b,()): continue
                v=[]
                for k in KS:
                    x=P[k].get(t); x=x[b] if x else None
                    if x is None: v.append(np.nan); continue
                    if k=='ecmwf': i,f=divmod(h,3); v.append(x[i]*(1-f/3)+x[i+1]*f/3 if i+1<len(x) else np.nan)
                    else: v.append(x[h] if h<len(x) else np.nan)
                r.append((h,h0,z,*v))
        o[b]=np.array(r)
    return o
