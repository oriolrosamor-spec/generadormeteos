"""Backtrack de verdad: se parte de donde estaba la boya y se pregunta de dónde vino, hasta 5 días atrás.
Corriente de cada día según su propia pasada, como hace el motor. `k3_atras.py 0|1` hace la mitad de los casos."""
import warnings; warnings.filterwarnings('ignore')
from campos import *; from deriva.caso import Caso,Ajustes; from deriva.motor import calcular; from deriva.unidades import distancia; from datetime import timezone; from multiprocessing import Pool; import time
HS=(6,12,24,48,72,96,120); A5=np.load(V+'era5.npz'); A5={k:A5[k] for k in A5}
def corriente(t,h):
    d0=(t-timedelta(hours=h)).replace(hour=0); d=d0; s=[]; u=[]; v=[]; la=lo=None
    while d<=t+timedelta(hours=3):
        f=V+f'dia/{d:%Y%m%d}.npz'
        if not os.path.exists(f): return None
        z=np.load(f); s+=[D.WMOP_EPOCA+timedelta(seconds=float(x)) for x in z['s']]; u.append(z['u']); v.append(z['v']); la,lo=z['la'],z['lo']; d+=timedelta(days=1)
    u,v=np.moveaxis(D._rellenar(np.stack([np.concatenate(u),np.concatenate(v)],1)),1,0); return D.Campo(D.WMOP,d0,tuple(s),la,lo,u,v)
def viento(t,h):
    y=str(t.year); a=int((t-E0).total_seconds()//3600)-h-1-int(A5[y+'h']); return D.Campo('ERA5',t,tuple(t+timedelta(hours=k) for k in range(-h-1,2)),A5['la'],A5['lo'],A5[y+'u'][a:a+h+3],A5[y+'v'][a:a+h+3])
def casos(paso=3):
    o=[]
    for b in B_:
        d=datetime(2018,11,16)
        for d in (E0+timedelta(days=int(x),hours=6) for x in np.unique(b[2]//86400) if int(x)%paso==0):
            ps=[]
            for h in (0,)+HS:
                p=en(b,d-timedelta(hours=h)); s=(d-E0).total_seconds()
                if p is None or not(B[0]+.4<p[0]<B[1]-.4 and B[2]+.4<p[1]<B[3]-.4) or ((b[5]>=s-h*3600)&(b[5]<=s)).any(): break
                ps.append(tuple(map(float,p)))
            if len(ps)>=5: o.append((b[0],d,ps))
    return sorted(o,key=lambda c:(c[1],c[0]))
def uno(c):
    n,t,ps=c; hs=HS[:len(ps)-1]
    try:
        while hs and (co:=corriente(t,hs[-1])) is None: hs=hs[:-1]
        if not hs: return n,t,ps[0],'sin corriente'
        r=calcular(Caso(*ps[0],t.replace(tzinfo=timezone.utc),('boya de deriva',),viento(t,hs[-1]),co,ajustes=Ajustes(horizontes_h=hs,particulas=1000,hacia_atras=True))); o=[]
        for h,p in zip(r.horizontes,ps[1:]):
            la,lo=np.array([p[0]]),np.array([p[1]]); I=next(iter(h.iamsar.values()))['zona']; ce=(h.amplia.lat,h.amplia.lon); x=lambda q:((q[1]-ps[0][1])*np.cos(np.radians(ps[0][0]))+1j*(q[0]-ps[0][0]))*60
            o.append(dict(h=h.horas,real=p,centro=ce,err=distancia((p,ce)),movio=distancia((ps[0],p)),giro=float(abs(np.degrees(np.angle(x(ce)*np.conj(x(p)))))),amplia=bool(h.amplia.contiene(la,lo)[0]),prio=bool(h.prioritaria.contiene(la,lo)[0]),iam=bool(I.contiene(la,lo)[0]),a90=h.amplia.area_mn2,a50=h.prioritaria.area_mn2,ai=I.area_mn2,va=h.amplia.vertices,vp=h.prioritaria.vertices))
        return n,t,ps[0],o
    except Exception as e: return n,t,ps[0],repr(e)[:200]
if __name__=='__main__':
    cs=casos(); k=int(sys.argv[1]) if len(sys.argv)>1 else None; t=time.time(); n=int(sys.argv[2]) if len(sys.argv)>2 else 1
    if k is not None: cs=cs[k::n]
    r=[]; f=V+f'atras_{k or 0}.pkl'
    with Pool(3,maxtasksperchild=8) as p:
        for x in p.imap_unordered(uno,cs):
            r.append(x)
            if len(r)%20==0: print(len(r),round(time.time()-t),'s',flush=True); pickle.dump(r,open(f,'wb'))
    pickle.dump(r,open(f,'wb')); m=[x for x in r if isinstance(x[3],str)]; print(len(casos()),'casos en total;',len(r),'hechos',len(m),'fallos',{x[3] for x in m},round(time.time()-t),'s')
