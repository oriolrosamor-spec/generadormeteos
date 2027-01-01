"""Métricas semanales: cada pasada de corriente frente al radar de Ibiza y de viento frente a las boyas. Lo aprendido solo usa lo medido antes de cada pasada.
Necesita en DERIVA_VALIDACION/apr lo de l1_bajar.py y en DERIVA_VALIDACION/viento lo de w1_archivo.py. Deja metricas.pkl."""
import sys,os,pickle,warnings,numpy as np; from datetime import datetime,timedelta; warnings.simplefilter('ignore')
V=os.path.join(os.environ['DERIVA_VALIDACION'],''); A=V+'apr/'; L=lambda f:pickle.load(open(f,'rb')); H=timedelta(hours=1); D0=datetime(2026,10,1); ND=92; NS=13
DIAS=[D0+timedelta(days=i) for i in range(ND)]; SEM=np.minimum(np.arange(ND)//7,NS-1)
def puntos(x,d,la,lo,n=72):
    """Modelo en los puntos, hora a hora desde la pasada."""
    t,a,o,z=x; z=np.asarray(z); hh=np.array([(q-d)/H for q in t]); i=np.clip(np.searchsorted(a,la)-1,0,len(a)-2); j=np.clip(np.searchsorted(o,lo)-1,0,len(o)-2); f=(la-a[i])/(a[i+1]-a[i]); c=(lo-o[j])/(o[j+1]-o[j])
    w=np.stack([(1-f)*(1-c),(1-f)*c,f*(1-c),f*c])[:,None]; q=np.stack([z[:,i,j],z[:,i,j+1],z[:,i+1,j],z[:,i+1,j+1]]); ok=np.isfinite(q); s=(w*ok).sum(0); v=np.where(s>.5,(np.where(ok,q,0)*w).sum(0)/np.maximum(s,1e-9),np.nan); h=np.arange(n)
    return np.stack([np.interp(h,hh,y.real,right=np.nan)+1j*np.interp(h,hh,y.imag,right=np.nan) for y in v.T],1)
def media(x,ok,k,minimo):
    """Medias de k horas sobre las horas medidas: [..., hora, punto] -> [..., tramo, punto]."""
    f=lambda y:y.reshape(*y.shape[:-2],y.shape[-2]//k,k,y.shape[-1]); g=f(ok&np.isfinite(x)); n=g.sum(-2); return np.where(n>=minimo,np.where(g,f(x),0).sum(-2)/np.maximum(n,1),np.nan)
def pesos(M,O,i,N=30,lam=300):
    """Cuánto fiarse de cada modelo el día i, con las ventanas de 24 h ya cerradas; sin datos, a partes iguales."""
    w0=np.full(len(M),1/len(M)); X,Y=[],[]
    for k in range(max(0,i-N),i):
        for q in range(3):
            if k+q+1<=i: X.append(M[:,k,q]); Y.append(O[k,q])
    if not X: return w0
    X,Y=np.concatenate(X,1).T,np.concatenate(Y); g=np.isfinite(X).all(1)&np.isfinite(Y); X,Y=X[g],Y[g]
    if len(Y)<=100: return w0
    R,y=np.r_[X.real,X.imag],np.r_[Y.real,Y.imag]; return w0+np.linalg.solve(R.T@R+lam*.04*np.eye(len(w0)),R.T@(y-R@w0))
def partes(F,O,minimo):
    """{fuente: (error de rumbo en grados, previsto menos medido en nudos)}, en los mismos instantes para todas. El rumbo, solo si lo medido llega al mínimo."""
    g=np.all([np.isfinite(x) for x in F.values()],0)&np.isfinite(O); return {n:(np.where(g&(abs(O)>=minimo),np.degrees(np.angle(x*np.conj(O))),np.nan),np.where(g,abs(x)-abs(O),np.nan)) for n,x in F.items()}
def mejora(e,h):
    """Lo que ahorra la mezcla adaptativa en el tramo h, en millas, con su intervalo del 95 % por semanas."""
    q=np.nanmean(e['Mezcla fija'][:,h]-e['Mezcla adaptativa'][:,h],1); q=np.array([np.nanmean(q[SEM==s]) for s in range(NS) if np.isfinite(q[SEM==s]).any()]); g=np.random.default_rng(0); return q.mean(),*np.percentile([g.choice(q,len(q)).mean() for _ in range(5000)],[2.5,97.5])
def corriente():
    ht,rla,rlo,rz=L(A+'radar.pkl'); i,j=(q.ravel() for q in np.meshgrid(range(0,len(rla),3),range(0,len(rlo),3),indexing='ij')); k=np.isfinite(rz[:,i,j]).mean(0)>.5; i,j=i[k],j[k]
    R=np.full(((ND+3)*24,len(i)),np.nan+0j)
    for t,z in zip(ht,rz): R[int((t-D0)/H)]=z[i,j]
    O=np.stack([R[d*24:d*24+72] for d in range(ND)]); C=[L(A+f'{f}.pkl') for f in ('socib','smoc')]
    M=np.stack([np.stack([puntos(c[d],d,rla[i],rlo[j]) if d in c else np.full((72,len(i)),np.nan+0j) for d in DIAS]) for c in C]); ok=np.isfinite(O)
    M24,O24=media(M,ok,24,18),media(O,ok,24,18); W=np.array([pesos(M24,O24,d) for d in range(ND)])
    F={'Quieta':0*O,'SOCIB':M[0],'SMOC':M[1],'Mezcla fija':M.mean(0),'Mezcla adaptativa':np.einsum('ds,sdhp->dhp',W,M)}
    o3=media(O,ok,3,2); E={n:abs(media(x,ok,3,2)-o3) for n,x in F.items()}; E24={n:24*abs(media(x,ok,24,18)-O24) for n,x in F.items()}
    for e in (E,E24):
        g=np.all([np.isfinite(x) for x in e.values()],0)
        for n in e: e[n]=np.where(g,e[n],np.nan)
    disp={'SOCIB':[d in C[0] for d in DIAS],'SMOC':[d in C[1] for d in DIAS],'Radar de Ibiza':np.isfinite(rz[:,rz.shape[1]//2-8:rz.shape[1]//2+8]).any((1,2)).reshape(ND,24).mean(1)}
    return dict(E=E,E24=E24,W=W,disp=disp,puntos=len(i),mejora=[mejora(E24,h) for h in range(3)],partes=partes({n:media(x[:,:24],ok[:,:24],3,2) for n,x in F.items() if n!='Quieta'},o3[:,:8],.2))
def viento():
    P,B=L(V+'viento/pasadas.pkl'),L(V+'viento/boyas.pkl'); paso={'arome':1,'arpege':1,'ecmwf':3}; nom={'arome':'AROME','arpege':'ARPEGE','ecmwf':'ECMWF'}; bs=[b for b in B if b!='soller']; h0=int((D0-datetime(1970,1,1))/H)
    O=np.array([[[B[b]['z'].get(h0+d*24+h,np.nan) for b in bs] for h in range(72)] for d in range(ND)],complex); O[abs(O)>80]=np.nan; O[:31,:,bs.index('portocolom')]=np.nan; F={}  # Porto Colom medía mal en octubre de 2026
    for k in paso:
        x=np.full((ND,72,len(bs)),np.nan+0j)
        for i,d in enumerate(DIAS):
            if d in P[k]:
                for m,b in enumerate(bs):
                    v=np.asarray(P[k][d][b]); hh=np.arange(len(v))*paso[k]; g=np.isfinite(v); x[i,:,m]=np.interp(np.arange(72),hh[g],v[g].real,right=np.nan)+1j*np.interp(np.arange(72),hh[g],v[g].imag,right=np.nan)
        F[nom[k]]=x
    F['Media de los tres']=np.mean(list(F.values()),0); E={n:abs(x-O) for n,x in F.items()}; E72={}
    for h in range(3):   # AROME acaba a las 51 h: el tercer día, solo los que llegan
        s=np.s_[:,h*24:h*24+24]; q=[n for n in F if h<2 or n in ('ARPEGE','ECMWF')]; g=np.all([np.isfinite(E[n][s]) for n in q],0); E72[h]={n:np.where(g,E[n][s],np.nan) for n in q}
    g=np.all([np.isfinite(x[:,:24]) for x in E.values()],0); E={n:np.where(g,x[:,:24],np.nan) for n,x in E.items()}
    disp={nom[k]:[np.mean([d+h*H in P[k] for h in (0,12) if d+h*H<=max(P[k])]) for d in DIAS] for k in paso}; disp['Boyas con viento']=np.isfinite(O[:,:24]).mean((1,2)); return dict(E=E,E72=E72,disp=disp,partes=partes({n:x[:,:24] for n,x in F.items()},O[:,:24],5))
if __name__=='__main__':
    r=dict(corriente=corriente(),viento=viento()); pickle.dump(r,open(A+'metricas.pkl','wb')); c=r['corriente']; print(c['puntos'],'puntos')
    for h in range(3): print(f'aprender ahorra, {h*24}-{h*24+24} h: {c["mejora"][h][0]:.2f} mn, margen 95 %',np.round(c['mejora'][h][1:],2))
    for h in range(3): print(f'corriente {h*24}-{h*24+24} h',{n:(f'{np.nanmean(np.where(np.isfinite(x[:,h*8:h*8+8]),x[:,h*8:h*8+8]<=.3,np.nan)):.0%}',int(np.isfinite(x[:,h*8:h*8+8]).sum()),f'{np.nanmedian(c["E24"][n][:,h]):.1f} mn') for n,x in c['E'].items()})
    print('viento',{n:(f'{np.nanmean(np.where(np.isfinite(x),x<=5,np.nan)):.0%}',int(np.isfinite(x).sum()),round(float(np.nanmedian(x)),1)) for n,x in r['viento']['E'].items()})
    for h in range(3): print(f'viento {h*24}-{h*24+24} h',{n:(f'{np.mean(x[np.isfinite(x)]<=5):.0%}',int(np.isfinite(x).sum())) for n,x in r['viento']['E72'][h].items()})
    for q in ('corriente','viento'): print('rumbo e intensidad',q,{n:(round(float(np.nanmedian(abs(a))),1),f'{np.mean(abs(a[np.isfinite(a)])>90):.0%}',int(np.isfinite(a).sum()),round(float(np.nanmedian(abs(b))),2),round(float(np.nanmean(b)),2)) for n,(a,b) in r[q]['partes'].items()})
    for q in ('corriente','viento'):
        u=.3 if q=='corriente' else 5
        for n,x in r[q]['E'].items(): print(f'{n:20}',[round(100*np.nanmean(np.where(np.isfinite(y),y<=u,np.nan))) if np.isfinite(y).any() else None for s in range(NS) for y in [x[SEM==s][:,:8] if q=='corriente' else x[SEM==s]]])
        print('medidas',[int(np.isfinite(x[SEM==s][:,:8 if q=="corriente" else 24]).sum()) for s in range(NS)])
        for n,x in r[q]['disp'].items(): print(f'  llega {n:18}',[round(100*np.nanmean(np.array(x,float)[SEM==s])) for s in range(NS)])
