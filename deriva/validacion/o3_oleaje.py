import pickle,numpy as np
from datetime import datetime,timedelta
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'ola',''); B=pickle.load(open(V+'boyas.pkl','rb')); S=[x for x in pickle.load(open(V+'sapo.pkl','rb')) if not isinstance(x[1],str)]
N=('soller','portocolom','canaldeibiza','bahiadepalma'); m=[{} for _ in N]
for b,la,lo,s,h,q in B:
    k=next(i for i,n in enumerate(N) if n in b); v=np.isin(q,(1,2))&np.isfinite(h); H=np.round(s/3600).astype(int)
    for t in np.unique(H[v]): m[k][int(t)]=float(h[v&(H==t)].mean())
o=[]
for d,z in S:
    t0=int((d-datetime(1970,1,1)).total_seconds()//3600)
    for k in range(4):
        w=z[k].astype(float); w[w<-9]=np.nan; w=np.nanmean(w,axis=(1,2))/100 if np.isfinite(w).any() else None
        if w is None: continue
        for h in range(0,73,3):
            if t0+h-12 in m[k] and np.isfinite(w[h]): o.append((k,t0,h-12,w[h],m[k][t0+h-12]))
o=np.array(o); np.save(V+'pares.npy',o); print(len(S),'pasadas',len(o),'pares')
c=lambda x:np.digitize(x,(1,1.5),right=True)
def inf(n,x,f=1.,s=0.):
    p,r=x[:,3]*f+s,x[:,4]; a,b=c(p),c(r); mov=b>0; g=lambda q:f'{100*q.mean():.0f}' if len(q) else '-'
    print(f'{n:26} n={len(x):6} sesgo {np.mean(p-r):+.2f} err med {np.median(abs(p-r)):.2f} p90 {np.percentile(abs(p-r),90):.2f} | tramo ok {g(a==b)} | con ola>1 medida: ok {g((a==b)[mov])}, se queda corto {g((a<b)[mov])} | dice mas de lo que hay {g(a>b)}')
for i,n in enumerate(N): inf(n,o[o[:,0]==i])
for a,b in ((-12,0),(0,24),(24,48),(48,73)): inf(f'+{a} a +{b}',o[(o[:,2]>=a)&(o[:,2]<b)])
inf('todas',o)
for f,s in ((1.1,0),(1.2,0),(1.3,0),(1,.1),(1,.2),(1,.3)): inf(f'x{f} +{s}',o,f,s)
y=o[:,1]/8766+1970
for a in (2025,2026): inf(str(a),o[y.astype(int)==a])
