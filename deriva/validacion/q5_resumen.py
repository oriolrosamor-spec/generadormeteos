import numpy as np; V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); r=np.load(V+'z2.npy'); H=(6,12,24); rng=np.random.default_rng(1)
# columnas: 0 año 1 dia 2 desvio; luego modelo (3 h x 4) y radar (3 h x 4): holgura amplia, area, holgura iamsar, area
for n,m in (('2018-26',r[:,0]>2014),('2014',r[:,0]==2014)):
    x=r[m]; u=np.unique(x[:,1]); G=[np.flatnonzero(x[:,1]==d) for d in u]; print(n,len(x),'casos',len(u),'dias')
    if not len(x): continue
    for i,h in enumerate(H):
        for c,z in ((0,'amplia'),(2,'iamsar')):
            a,b=x[:,3+4*i+c],x[:,15+4*i+c]; A,B=x[:,4+4*i+c],x[:,16+4*i+c]
            d=np.percentile([100*((b[j]<=1).mean()-(a[j]<=1).mean()) for j in (np.concatenate([G[k] for k in rng.integers(len(G),size=len(G))]) for _ in range(500))],(2.5,97.5)).round(0)
            red=np.percentile(b,90)**2*B.mean()/(np.percentile(a,90)**2*A.mean())
            print(f'  +{h} {z}: modelo {100*(a<=1).mean():.0f}% ({A.mean():.0f}mn2) radar {100*(b<=1).mean():.0f}% ({B.mean():.0f}mn2) dif {d} | superficie para llegar al 90%: x{red:.2f}')
