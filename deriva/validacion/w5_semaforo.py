"""Qué anuncia que el viento va a fallar en las 24 h siguientes: 3 meses de previsiones y, para confirmar, el archivo."""
from w2_base import *
from scipy.stats import spearmanr
B=base(); P=pares(); X=[]
for b in P:
    if b=='soller': continue
    R=P[b]; hs,z,M,ms=B[b]; ar={k:dict(zip(hs,abs(M[k]-z))) for k in KS}
    for h0 in np.unique(R[:,1].real):
        for ini,fin in ((0,24),(24,48)):
            r=R[(R[:,1].real==h0)&(R[:,0].real>ini)&(R[:,0].real<=fin)]
            if len(r)<20 or not np.isfinite(r[:,3:]).all(): continue
            for j,k in enumerate(KS):
                d=[np.mean(abs(r[:,3+j]-r[:,3+i])) for i in range(3) if i!=j]; pre=[ar[k][h0-t] for t in range(7) if h0-t in ar[k]]
                X.append((list(N).index(b),h0//24,j,ini,min(d),max(d),abs(r[:,3+j]).mean(),np.median(pre) if len(pre)>=5 else np.nan,np.median(abs(r[:,3+j]-r[:,2])),np.mean(abs(r[:,3+j]-r[:,2])<=5)))
X=np.array(X); np.save(V+'casos.npy',X); rng=np.random.default_rng(0)
if __name__=='__main__':
    print(len(X),'casos',len(np.unique(X[:,1])),'fechas'); F={'difiere del más parecido':4,'difiere del más distinto':5,'viento previsto':6,'fallo en la boya, 6 h antes':7}
    for j,k in enumerate(KS):
        m=X[:,2]==j; print(k,'acierta (5 kt o menos) %.0f%%'%(100*X[m,9].mean()),'a +24-48: %.0f%%'%(100*X[m&(X[:,3]==24),9].mean()))
        for n,c in F.items():
            i=np.flatnonzero(m&np.isfinite(X[:,c])); d=X[i,1]; G=[i[d==u] for u in np.unique(d)]; bo=[(lambda s:spearmanr(X[s,c],X[s,8])[0])(np.concatenate([G[g] for g in rng.integers(len(G),size=len(G))])) for _ in range(200)]
            print('   %-30s %.2f [%.2f a %.2f]'%(n,spearmanr(X[i,c],X[i,8])[0],*np.percentile(bo,(2.5,97.5))))
    for n,c,co in (('más parecido',4,(2,3,4,6)),('más distinto',5,(3,4,5,7)),('previsto',6,(5,10,15,20)),('boya antes',7,(3,4,5,6))):
        for j,k in enumerate(KS):
            m=(X[:,2]==j)&np.isfinite(X[:,c]); g=np.digitize(X[:,c],co); print(n,k,[(f'<{co[a]}' if a<len(co) else f'>{co[-1]}',int((m&(g==a)).sum()),f'{100*X[m&(g==a),9].mean():.0f}%') for a in range(len(co)+1) if (m&(g==a)).any()])
