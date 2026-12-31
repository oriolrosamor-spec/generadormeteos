"""HYCOM en los mismos puntos y horas de 2026 que SOCIB, SMOC y MEDSEA, y si añadirlo mejora la mezcla. Después de hycom.py y m1_medsea.py."""
import os
import numpy as np,glob,sys; V=os.path.join(os.environ['DERIVA_VALIDACION'],'')
from contraste_f import bil
n=np.load(V+'contraste.npz'); F=np.load(V+'forz.npy'); T,R,C,S=(n[k] for k in 'TRCS'); a,o=F[:,9],F[:,10]; M=np.load(V+'medsea.npz')['M']; Y=np.full(len(R),np.nan+0j)
for f in sorted(glob.glob(V+'h_2026*.npz')):
    h=np.load(f); t=h['t']; 
    for i in np.flatnonzero((T>=t[0])&(T<=t[-1])&np.isnan(Y)): 
        k=np.argsort(abs(t-T[i]))[:2]; z=[bil(h['la'],h['lo'],h['z'][q],a[i],o[i]) for q in k]; w=1/(abs(t[k]-T[i])+1); Y[i]=(z*w).sum()/w.sum()
np.save(V+'hycom4.npy',Y); m=np.isfinite(Y)&np.isfinite(C)&np.isfinite(S)&np.isfinite(M); d=np.array([int(x//86400) for x in T[m]]); rng=np.random.default_rng(0); u=np.unique(d)
E={k:abs(R-v)[m] for k,v in dict(SOCIB=C,SMOC=S,MEDSEA=M,HYCOM=Y,tres=(C+S+M)/3,cuatro=(C+S+M+Y)/4,quieto=0*C).items()}
print(m.sum(),'tramos',len(u),'días')
for k,e in E.items(): print(k,f'acierto {np.mean(e<=.3):.1%} mediana {np.median(e):.2f}')
D=(E['cuatro']<=.3).astype(float)-(E['tres']<=.3); b=[np.concatenate([D[d==q] for q in rng.choice(u,len(u))]).mean() for _ in range(2000)]; print('cuatro-tres',D.mean().round(3),np.percentile(b,[2.5,97.5]).round(3))
