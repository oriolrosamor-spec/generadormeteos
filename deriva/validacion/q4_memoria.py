import numpy as np; V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); s=np.load(V+'z1.npy'); y,dia,h=s[:,0],s[:,1],s[:,2]; Hs=(6,12,24,48)
g=lambda t,T:np.sqrt(2*(T/t)**2*(t/T-1+np.exp(-t/T)))
def aj(m):
    best=None
    for T in (4,6,8,10,12,16,24,36,48,96,1e4):
        for S in np.arange(.2,.81,.02):
            f=S/.3*g(h,T); e=sum((( s[m&(h==t),6]<=f[m&(h==t)]).mean()-.9)**2 for t in Hs)
            if best is None or e<best[0]: best=(e,T,round(S,2))
    return best
f0=lambda m,f:' '.join(f'{100*(s[m&(h==t),6]<=f[m&(h==t)]).mean():.0f}%/{(s[m&(h==t),8]*f[m&(h==t)]**2).mean():.0f}' for t in Hs)
print('todos',aj(y>0))
for tr in ((2026,),(2023,),(2018,2023),(2018,2026)):
    a=np.isin(y,tr); e,T,S=aj(a); print('ajuste',tr,'memoria',T,'h error',S,'kt | prueba: hoy',f0(~a,np.ones(len(h))),'| nuevo',f0(~a,S/.3*g(h,T)))
u=np.unique(dia); r=np.random.default_rng(1); G=[np.flatnonzero(dia==d) for d in u]; o=[]
S0=s
for _ in range(60):
    i=np.concatenate([G[k] for k in r.integers(len(G),size=len(G))]); s=S0[i]; h=s[:,2]; o.append(aj(np.ones(len(i),bool))[1:])
print('margen memoria',np.percentile([x[0] for x in o],(5,50,95)),'error',np.percentile([x[1] for x in o],(5,50,95)))
