"""Un calculo por salida, tal como lo haria la pantalla, y donde estaba la boya."""
import sys,pickle,time,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from campos import *; from deriva.caso import Caso,Ajustes; from deriva.motor import calcular; from deriva.unidades import distancia
from datetime import datetime,timedelta; from multiprocessing import Pool
def campo(d,q):
    z=np.load(V+f'{q}_{d:%Y%m%d}.npz')
    if q=='c': return D.Campo(D.WMOP,d,tuple(D.WMOP_EPOCA+timedelta(seconds=float(x)) for x in z['s']),z['la'],z['lo'],*np.moveaxis(D._rellenar(np.stack([z['u'],z['v']],1).copy()),1,0))
    return D.Campo('ERA5',d,tuple(d+timedelta(hours=h) for h in range(len(z['u']))),z['la'],z['lo'],z['u'],z['v'])
def uno(c):
    n,t,ps=c; d=t.replace(hour=0)
    try:
        co=campo(d,'c'); hs=tuple(h for h in (6,12,24,48) if t+timedelta(hours=h)<=co.tiempos[-1]); r=calcular(Caso(*map(float,ps[0]),t.replace(tzinfo=__import__('datetime').timezone.utc),('boya de deriva',),campo(d,'v'),co,ajustes=Ajustes(horizontes_h=hs,particulas=3000)))
        o=[]
        for h,p in zip(r.horizontes,ps[1:]):
            p=tuple(map(float,p)); la,lo=np.array([p[0]]),np.array([p[1]]); I=next(iter(h.iamsar.values()))['zona']
            o.append(dict(h=h.horas,real=p,centro=(h.amplia.lat,h.amplia.lon),err=distancia((p,(h.amplia.lat,h.amplia.lon))),movio=distancia((ps[0],p)),amplia=bool(h.amplia.contiene(la,lo)[0]),prio=bool(h.prioritaria.contiene(la,lo)[0]),iam=bool(I.contiene(la,lo)[0]),a90=h.amplia.area_mn2,a50=h.prioritaria.area_mn2,ai=I.area_mn2,va=h.amplia.vertices,vp=h.prioritaria.vertices,vi=I.vertices,varadas=h.varadas))
        return n,t,ps[0],o,[(x[0],x[1],x[2]) for x in r.pista]
    except Exception as e: return n,t,ps[0],repr(e)[:200],None
if __name__=='__main__':
    cs=[c for c in casos() if all(os.path.exists(V+f'{q}_{c[1]:%Y%m%d}.npz') for q in 'cv')]
    if len(sys.argv)>1: cs=cs[::max(1,len(cs)//int(sys.argv[1]))]
    t=time.time()
    with Pool(min(os.cpu_count(),4)) as p: r=p.map(uno,cs,chunksize=2)
    pickle.dump(r,open(V+'res.pkl','wb')); m=[x for x in r if isinstance(x[3],str)]; print(len(r),'casos',len(m),'fallos',{x[3] for x in m},round(time.time()-t),'s')
