import sys,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); import numpy as np; from datetime import timedelta
from deriva import datos as D
b,C=pickle.load(open(__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'bv.pkl'),'rb')); K=list(C)
T=[]; 
for x in b:
    hs=sorted(t for t in x.viento if all(c.cubre(t) for c in C.values())); O=np.array([x.viento[t] for t in hs]); M=np.array([[complex(*(float(q[0]) for q in C[k].en(t,x.lat,x.lon))) for t in hs] for k in K]); E=abs(M-O)
    print(f'{x.nombre:15} n={len(hs)} viento medido {np.median(abs(O)):.1f} kt', *[f'| {k} med {np.median(E[i]):.1f} <=3kt {100*(E[i]<=3).mean():.0f}% rumbo<30 {100*(abs(np.degrees(np.angle(M[i]*O.conj())))[abs(O)>5]<30).mean():.0f}% modelo/medido {np.median(abs(M[i]))/np.median(abs(O)):.2f}' for i,k in enumerate(K)])
    ix={t:i for i,t in enumerate(hs)}
    for j,t in enumerate(hs[::3]):
        a=[ix[q] for q in (t-timedelta(hours=h) for h in range(6)) if q in ix]; f=[ix[q] for q in (t+timedelta(hours=h) for h in range(1,13)) if q in ix]
        if len(a)==6 and len(f)==12: T.append((x.nombre,np.median(E[:,a],1),np.median(E[:,f],1)))
P=np.array([t[1] for t in T]); F=np.array([t[2] for t in T]); g=P.argmin(1); i=np.arange(len(T))
print('momentos',len(T),'| error 12 h siguientes: elegido por la boya %.2f'%F[i,g].mean(),dict(zip(K,F.mean(0).round(2))),'mejor posible %.2f'%F.min(1).mean(),'| acierta el mejor %.0f%%'%(100*(g==F.argmin(1)).mean()),'corr %.2f'%np.corrcoef(P.ravel(),F.ravel())[0,1])
for lo,hi in ((0,3),(3,6),(6,99)): m=(P>=lo)&(P<hi); print('error previo',lo,hi,'n',m.sum(),'siguiente mediana %.1f, falla<=3kt %.0f%%'%(np.median(F[m]),100*(F[m]<=3).mean()) if m.any() else '')
