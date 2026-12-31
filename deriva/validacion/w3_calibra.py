"""Cuánto falla el viento: por boya, por fuerza, por antelación y cuánto dura el fallo."""
from w2_base import *
B=base(); rad=lambda e:np.median(abs(e)); W=L('boyas.pkl'); q=lambda x:'/'.join(f'{v:.1f}' for v in np.percentile(abs(x),(50,75,90)))
print('== archivo: error vectorial mediano/75/90 y medido/modelo')
for b,(h,z,M,ms) in B.items():
    m=np.mean([M[k] for k in KS],0); print(f'{N[b]:16}{len(h):6} h',*[f'| {k} {q(M[k]-z)} x{abs(z).mean()/abs(M[k]).mean():.2f}' for k in KS],f'| media {q(m-z)}')
g=lambda f:np.concatenate([f(*B[b]) for b in B])
Z=g(lambda h,z,M,ms:z); MM={k:g(lambda h,z,M,ms:M[k]) for k in KS}; MM['media']=np.mean([MM[k] for k in KS],0); BO=np.concatenate([[b]*len(B[b][0]) for b in B]); MS=g(lambda h,z,M,ms:ms); mar=BO!='soller'
print('todas sin Sóller',mar.sum(),{k:q(v[mar]-Z[mar]) for k,v in MM.items()},'<=3kt',{k:round(100*(abs(v[mar]-Z[mar])<=3).mean()) for k,v in MM.items()})
print('== por viento previsto (media de modelos), mar abierto y bahía')
for a,c in ((0,5),(5,10),(10,15),(15,20),(20,25),(25,60)):
    for k in ('arome','ecmwf','media'):
        i=mar&(abs(MM[k])>=a)&(abs(MM[k])<c); r=np.vdot(MM[k][i],Z[i])/np.vdot(MM[k][i],MM[k][i]); print(f'  {k:6}{a}-{c} kt n={i.sum():5} error {q(MM[k][i]-Z[i])} medido-previsto {np.median(abs(Z[i])-abs(MM[k][i])):+.1f} x{abs(r):.2f}',end=' |')
    print()
print('== antelación, 3 meses')
P=pares()
for b in P:
    r=P[b]; print(N[b],len(r))
R=np.concatenate([P[b] for b in P if b!='soller']); h=R[:,0].real
for a,c in ((0,6),(6,12),(12,24),(24,36),(36,48),(48,72),(72,96),(96,121)):
    i=(h>=a)&(h<c); print(f'  +{a}-{c}',*[f'{k} {q((R[i,3+j]-R[i,2])[np.isfinite(R[i,3+j])]) if np.isfinite(R[i,3+j]).sum()>100 else "-"}' for j,k in enumerate(KS)],'mismas',int(i.sum()))
print('== memoria del error: correlación con el de k horas después (compleja), sin quitar y quitando el sesgo proporcional')
for k in ('arome','ecmwf'):
    for so in (0,1):
        o=[]
        for lag in (1,3,6,12,24,48,72):
            n=0;d=0
            for b,(hh,z,M,ms) in B.items():
                if b=='soller': continue
                e=z-M[k]*(np.vdot(M[k],z)/np.vdot(M[k],M[k]) if so else 1); D=dict(zip(hh,e)); x=np.array([(D[t],D[t+lag]) for t in hh if t+lag in D]); n+=np.vdot(x[:,0],x[:,1]).real; d+=np.sqrt((abs(x[:,0])**2).sum()*(abs(x[:,1])**2).sum())
            o.append(f'{lag}h {n/d:.2f}')
        print(' ',k,'sin sesgo' if so else 'tal cual',*o)
