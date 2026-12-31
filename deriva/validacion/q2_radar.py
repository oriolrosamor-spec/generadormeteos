"""Zona del motor con y sin radar, sin viento, a +6, +12 y +24 h."""
import sys,warnings; warnings.filterwarnings('ignore'); sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parents[2]),str(__import__('pathlib').Path(__file__).resolve().parent)]
from r3_ensayo import *; from deriva import datos as D; from deriva import Caso,Ajustes,Serie,calcular; from deriva.geo import a_plano; from datetime import timezone
def holg(z,p):
    q=np.array(z.vertices); c=q.mean(0); X,Y=a_plano(q[:,0],q[:,1],*c); L=np.array([X[0]-X[3],Y[0]-Y[3]])/2; T=np.array([X[1]-X[0],Y[1]-Y[0]])/2; B=np.array([float(k) for k in a_plano(p[0],p[1],*c)]); return max(abs(B@L)/(L@L),abs(B@T)/(T@T))
def uno4(a):
    d,t0,L=a; m=serie(d); o=[]; dt=lambda s:E0+timedelta(seconds=float(s)); h0=int(t0//3600)
    C=D.Campo('w',dt(t0),tuple(dt(s) for s in m[2]),m[0],m[1],*np.moveaxis(D._rellenar(np.stack([m[3].real,m[3].imag],1).copy()),1,0)); hh=[h for h in range(h0-36,h0+1) if h in RT]
    try: rad=D.Radar('r',[dt(h*3600) for h in hh],gla,glo,np.array([RT[h] for h in hh]))
    except (IndexError,ValueError): return o
    for n,ps in L:
        dv=rad.desvio(C,*ps[0]); f=[]
        try:
            for c in (C,D.ConRadar(C,rad)):
                r=calcular(Caso(*map(float,ps[0]),dt(t0).replace(tzinfo=timezone.utc),('boya de deriva',),Serie.constante(0,0),c,ajustes=Ajustes(horizontes_h=(6,12,24),particulas=1000)))
                for h,p in zip(r.horizontes,ps[1:]): I=next(iter(h.iamsar.values()))['zona']; f+=[holg(h.amplia,p),h.amplia.area_mn2,holg(I,p),I.area_mn2]
        except Exception as e: f=None; print(repr(e)[:150],flush=True)
        if f: o.append((d.year,t0//86400,dv if dv is not None else np.nan,*f))
    return o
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
    import time; t=time.time(); r=[]
    with Pool(4) as p:
        for x in p.imap_unordered(uno4,A,chunksize=1): r+=x; np.save(V+'z2.npy',np.array(r,float))
    print(len(r),'casos',round(time.time()-t),'s')
