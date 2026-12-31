import sys,os,glob; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); import numpy as np, datetime as dt
from scipy.stats import spearmanr; from scipy.ndimage import distance_transform_edt
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); z=np.load(V+'contraste.npz'); R,C,W,H,S,T=[z[k] for k in 'RCWHST']; F=np.load(V+'forz.npy'); la,lo,h,dia=F[:,9],F[:,10],F[:,1],F[:,8]
yr=np.array([dt.datetime.fromtimestamp(d,dt.timezone.utc).year for d in dia]); E=abs(R-C)
print({k:z[k].shape for k in z.files}, 'viento rango',np.nanpercentile(abs(W),[5,50,95]),'h',np.unique(h)[:20],'años',{y:int((yr==y).sum()) for y in set(yr)})
q=np.load(sorted(glob.glob(V+'c_*.npz'))[0]); print({k:q[k].shape for k in q.files})
from opendrift.readers.reader_global_landmask import get_mask
g=np.arange(37.5,41.5,.01),np.arange(-1,5.5,.0128); a,o=np.meshgrid(*g,indexing='ij'); m=get_mask().contains_many(o.ravel(),a.ravel()).reshape(a.shape); d=distance_transform_edt(~m)*.6
costa=d[np.clip(((la-37.5)/.01).round().astype(int),0,len(g[0])-1),np.clip(((lo+1)/.0128).round().astype(int),0,len(g[1])-1)]
X={'horas de prediccion':h,'corriente prevista':abs(C),'viento':abs(W),'cerca de costa (mn)':costa,'desacuerdo con SMOC':abs(C-S),'desvio del radar':abs(C-H)}
np.savez(V+'factores.npz',costa=costa,yr=yr)
def ic(x,e,dd,n=300):
    u=np.unique(dd); G=[np.flatnonzero(dd==k) for k in u]; r=np.random.default_rng(1); return np.percentile([spearmanr(x[i],e[i])[0] for i in (np.concatenate([G[j] for j in r.integers(len(G),size=len(G))]) for _ in range(n))],(2.5,97.5)).round(2)
for k,x in X.items():
    ok=np.isfinite(x)&np.isfinite(E); c=np.percentile(x[ok],(33.3,66.7)); b=np.digitize(x,c)
    print(f'{k:22} n={ok.sum():5} fechas={len(np.unique(dia[ok]))} rho={spearmanr(x[ok],E[ok])[0]:+.2f} {ic(x[ok],E[ok],dia[ok])} cortes {c.round(2)} acierto<=0,3kt por tercio',[f'{100*(E[ok&(b==i)]<=.3).mean():.0f}%' for i in range(3)],'mediana',[f'{np.median(E[ok&(b==i)]):.2f}' for i in range(3)])
