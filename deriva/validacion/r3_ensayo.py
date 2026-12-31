import sys,pickle,glob,os,re; import numpy as np; from datetime import datetime,timedelta; from multiprocessing import Pool
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); E0=datetime(1970,1,1); sec=lambda d:(d-E0).total_seconds()
def idx(e,v): f=np.interp(v,e,np.arange(len(e))); i=min(int(f),len(e)-2); return i,f-i
def bil(la,lo,z,a,b,minimo=.6):
    if not(la[0]<=a<=la[-1] and lo[0]<=b<=lo[-1]): return np.nan
    i,f=idx(la,a); j,g=idx(lo,b); s=z[i:i+2,j:j+2]; w=np.array([[(1-f)*(1-g),(1-f)*g],[f*(1-g),f*g]]); ok=np.isfinite(s); q=w[ok].sum(); return (s[ok]*w[ok]).sum()/q if q>minimo else np.nan
W={os.path.basename(f)[2:10]:dict(np.load(f)) for f in sorted(glob.glob(V+'r/w_*.npz'))}
R=[dict(np.load(f)) for f in sorted(glob.glob(V+'r/r_*.npz'))]
gla,glo=R[-1]['la'],R[-1]['lo']; RT={}
for r in R:
    assert np.allclose(r['la'],gla,atol=2e-3) and np.allclose(r['lo'],glo,atol=2e-3)
    for t,z in zip(r['t'],r['z']): RT[int(round(t/3600))]=z
def serie(d):
    """Modelo visto desde el dia d: su pasada y, para atras, las primeras horas de las anteriores."""
    k=f'{d:%Y%m%d}'
    if k not in W: return None
    w=W[k]; S=[(s,z) for s,z in zip(w['s'],w['z'])]; m=w['s'][0]
    for a in (1,2):
        q=f'{d-timedelta(days=a):%Y%m%d}'
        if q in W: S=[(s,z) for s,z in zip(W[q]['s'],W[q]['z']) if s<m]+S; m=min(m,W[q]['s'][0])
    fin=S[-1][0]
    for a in (1,2):   # pasadas cortas (2014): sigue con las de los dias siguientes
        q=f'{d+timedelta(days=a):%Y%m%d}'
        if fin<sec(d)+48*3600 and q in W: S+=[(s,z) for s,z in zip(W[q]['s'],W[q]['z']) if s>fin]; fin=S[-1][0]
    return w['la'],w['lo'],np.array([s for s,_ in S]),np.array([z for _,z in S])
def en_malla(m,t):
    la,lo,T,Z=m; k=min(max(np.searchsorted(T,t),1),len(T)-1); f=(t-T[k-1])/(T[k]-T[k-1])
    if not -0.01<=f<=1.01: return None
    return (1-f)*Z[k-1]+f*Z[k]
def boyas():
    o=[(b[0],b[2],b[3],b[4],b[5]) for b in pickle.load(open(V+'boyas_l.pkl','rb')) if len(b[2])>200]
    for x in pickle.load(open(V+'viejas.pkl','rb')):
        if len(x)==5+1 and re.search('codei|md03i|odi0',x[0]):
            n,_,t,la,lo,_=x
            if not 1.41e9<t[0]<1.4135e9: continue
            ok=np.isfinite(la)&np.isfinite(lo)&(la>35)&(la<43); t,la,lo=t[ok],la[ok],lo[ok]; i=np.argsort(t); t,la,lo=t[i],la[i],lo[i]; u=np.r_[True,np.diff(t)>60]; t,la,lo=t[u],la[u],lo[u]
            for _ in range(3):
                k=np.arange(len(t))[:,None]+np.arange(-3,4); k=k.clip(0,len(t)-1); d=np.hypot((la-np.median(la[k],1))*60,(lo-np.median(lo[k],1))*47); b=d<np.maximum(4*(t[k[:,-1]]-t[k[:,0]])/7200,.5); t,la,lo=t[b],la[b],lo[b]
            H=np.arange(t[0],t[-1],1800.); a,c=np.interp(H,t,la),np.interp(H,t,lo); v=np.hypot(a[2:]-a[:-2],(c[2:]-c[:-2])*.78)*60; o.append((n[:22],t,la,lo,H[:len(v)][v>3.5]))
    return o
def pos(b,s):
    T=b[1]; k=np.searchsorted(T,s)
    if k==0 or k>=len(T) or T[k]-T[k-1]>7300: return None
    f=(s-T[k-1])/(T[k]-T[k-1]); return b[2][k-1]+f*(b[2][k]-b[2][k-1]),b[3][k-1]+f*(b[3][k]-b[3][k-1])
F=2*7.2921e-5*np.sin(np.radians(38.7))
MET=['quieto','modelo','sesgo12','sesgo24','sesgoInf','ine12','ine24','ineInf','radarIne24','radarInf','media_r_m']
def uno(a):
    d,t0,L=a; m=serie(d)
    if m is None: return []
    la,lo,T,Z=m; I=[idx(la,x) for x in gla]; J=[idx(lo,x) for x in glo]
    ii=np.array([i for i,_ in I]); fi=np.array([f for _,f in I])[:,None]; jj=np.array([j for j,_ in J]); fj=np.array([f for _,f in J])[None]
    mg=lambda z:(1-fi)*((1-fj)*z[np.ix_(ii,jj)]+fj*z[np.ix_(ii,jj+1)])+fi*((1-fj)*z[np.ix_(ii+1,jj)]+fj*z[np.ix_(ii+1,jj+1)])
    hh=[h for h in range(int(t0//3600)-35,int(t0//3600)+1)]; rr=[];dd=[];tt=[]
    for h in hh:
        z=en_malla(m,h*3600.)
        if z is None or h not in RT: continue
        rr.append(RT[h]); dd.append(RT[h]-mg(z)); tt.append(h*3600.-t0)
    if len(tt)<18: return []
    tt=np.array(tt); X=np.stack([np.ones(len(tt)),np.exp(-1j*F*tt)],1)
    def ajuste(Y,ine):
        Y=np.array(Y); n=np.isfinite(Y).sum(0); A=np.full((2,)+Y.shape[1:],np.nan+0j)
        for i,j in zip(*np.nonzero(n>=18)):
            o=np.isfinite(Y[:,i,j])
            if ine: x=X[o]; A[:,i,j]=np.linalg.solve(x.conj().T@x+np.diag([.5,3.]),x.conj().T@Y[o,i,j])
            else: A[0,i,j],A[1,i,j]=np.mean(Y[o&(tt>-25*3600),i,j]) if (o&(tt>-25*3600)).sum()>=10 else np.nan,0
        return A
    s0,s1,r1=ajuste(dd,0),ajuste(dd,1),ajuste(rr,1); out=[]
    def vel(k,s,p,q):
        z=en_malla(m,s); v=bil(la,lo,z,p,q,.3) if z is not None else np.nan
        if not np.isfinite(v): return np.nan
        if k=='modelo': return v
        dt=s-t0; tau={'12':12,'24':24,'nf':1e9,'_m':24}[k[-2:]]*3600; g=np.exp(-dt/tau)
        if k=='pasado':
            h=s/3600; a,b=RT.get(int(h)),RT.get(int(h)+1)
            if a is None or b is None: return v
            x=(1-h%1)*bil(gla,glo,a,p,q)+(h%1)*bil(gla,glo,b,p,q); return x if np.isfinite(x) else v
        A=r1 if k[:5]=='radar' or k=='media_r_m' else s0 if k[:3]=='ses' else s1; c0,c1=bil(gla,glo,A[0],p,q),bil(gla,glo,A[1],p,q)
        if not np.isfinite(c0): return v
        x=c0+c1*np.exp(-1j*F*dt); return (1-g)*v+g*x if k[:5]=='radar' else .5*v+.5*x if k=='media_r_m' else v+g*x
    for n,ps in L:
        e={'quieto':[np.hypot((x[0]-ps[0][0])*60,(x[1]-ps[0][1])*47) for x in ps[1:]]}
        for k in MET[1:]+['pasado__12','pasado__aj']:
            kk='pasado' if k[:6]=='pasado' else k; p,q=ps[0]; o=[]
            for i in range(48):
                s=t0+i*1800
                def V_(s,p,q):
                    return vel(kk,s,p,q) if kk!='pasado' else vel_p(s,p,q,k)
                def vel_p(s,p,q,k):
                    z=en_malla(m,s); v=bil(la,lo,z,p,q,.3) if z is not None else np.nan; h=s/3600; a,b=RT.get(int(h)),RT.get(int(h)+1)
                    if a is None or b is None or not np.isfinite(v): return v
                    x=(1-h%1)*bil(gla,glo,a,p,q)+(h%1)*bil(gla,glo,b,p,q)
                    return x if np.isfinite(x) else vel('radarIne24',s,p,q) if k[-2:]=='aj' else v
                v=V_(s,p,q); 
                if not np.isfinite(v): break
                v=V_(s+900,p+v.imag/240,q+v.real/240/np.cos(np.radians(p)))
                if not np.isfinite(v): break
                p,q=p+v.imag/120,q+v.real/120/np.cos(np.radians(p))
                if i+1 in (12,24,48): x=ps[(12,24,48).index(i+1)+1]; o.append(np.hypot((x[0]-p)*60,(x[1]-q)*47))
            e[k]=o+[np.nan]*(3-len(o))
        out.append((d.year,t0,n,e))
    return out
if __name__=='__main__':
    B=boyas(); A=[]
    for k in W:
        d=datetime.strptime(k,'%Y%m%d')
        for h in (6,12,18,24):
            t0=sec(d)+h*3600; L=[]
            for b in B:
                ps=[pos(b,t0+x*3600) for x in (0,6,12,24)]
                if None in ps or not(38.35<ps[0][0]<39.05 and .6<ps[0][1]<1.35) or ((b[4]>=t0)&(b[4]<=t0+86400)).any(): continue
                r=[bil(gla,glo,RT[q],*ps[0]) if (q:=int(t0//3600)-i) in RT else np.nan for i in range(24)]
                if np.isfinite(r).sum()>=12: L.append((b[0],ps))
            if L: A.append((d,t0,L))
    with Pool(4) as p: r=sum(p.map(uno,A,chunksize=1),[])
    pickle.dump(r,open(V+'ensayo.pkl','wb'))
    for y in ((2018,2023,2026),(2018,),(2023,),(2026,),(2014,)):
        g=[x for x in r if x[0] in y]; print('\n',y,len(g),'salidas',len({x[2] for x in g}),'boyas',len({x[1] for x in g}),'momentos')
        if g:
            for k in g[0][3]: a=np.array([x[3][k] for x in g]); ok=np.isfinite(np.array([[x[3][q] for q in x[3]] for x in g])).all((1,2)); print(f'  {k:12}',*[f'{np.median(a[ok,i]):5.2f}/{np.mean(a[ok,i]):5.2f}' for i in range(3)],ok.sum())
