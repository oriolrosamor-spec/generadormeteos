"""El motor con SOCIB solo y con las corrientes combinadas, en las salidas de 2026 de correr.py. De MEDSEA, SMOC y ECMWF se usa la serie final."""
import sys,pickle,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from campos import *; from correr import campo; from deriva.caso import Caso,Ajustes,Conjunto; from deriva.motor import calcular; from deriva.unidades import distancia
from datetime import timezone; from multiprocessing import Pool
CAJAS={D.SMOC:(1399,1465,2145,2224),D.ECMWF:(509,529,715,742)}
def otras(d):
    f=V+f'x_{d:%Y%m%d}.pkl'
    if os.path.exists(f): return pickle.load(open(f,'rb'))
    o=[]
    with ThreadPoolExecutor(16) as h:
        for m,c in CAJAS.items():
            ts=[d+timedelta(hours=k) for k in range(0,61,m.paso_h)]; r=D._archivo(m,D.CORRIENTE,ts,c,h)
            u,v=np.moveaxis(D._rellenar(np.stack([x[2] for x in r])),1,0); o.append(D.Campo(m.nombre,d,tuple(x[1] for x in r),m.sur+np.arange(*c[:2])*m.malla,m.oeste+np.arange(*c[2:])*m.malla,u,v))
    z=M['z']; k=int((d-E0).total_seconds()//3600)-int(M['t0']); q=z[k:k+61]; u,v=np.moveaxis(D._rellenar(np.stack([q.real,q.imag],1).astype('f4')),1,0)
    o.insert(0,D.Campo(D.MEDSEA,d,tuple(d+timedelta(hours=x) for x in range(61)),M['la'],M['lo'],u,v)); pickle.dump(o,open(f,'wb')); return o
def uno(c):
    n,t,ps=c; d=t.replace(hour=0); w,co=campo(d,'v'),campo(d,'c'); x=otras(d); o=[]
    for q,k in (('SOCIB',co),('sin ECMWF',Conjunto((co,x[0],x[1]),(1.,1.,1.))),('las cuatro',Conjunto((co,*x),(1.,)*4))):
        r=calcular(Caso(*map(float,ps[0]),t.replace(tzinfo=timezone.utc),('boya de deriva',),w,k,ajustes=Ajustes(horizontes_h=(6,12,24,48),particulas=1000)))
        for h,p in zip(r.horizontes,ps[1:]):
            p=tuple(map(float,p)); a,b=np.array([p[0]]),np.array([p[1]]); I=next(iter(h.iamsar.values()))['zona']
            o.append((q,h.horas,n,t,distancia((p,(h.amplia.lat,h.amplia.lon))),bool(h.amplia.contiene(a,b)[0]),bool(h.prioritaria.contiene(a,b)[0]),bool(I.contiene(a,b)[0]),h.amplia.area_mn2,h.prioritaria.area_mn2,I.area_mn2))
    return o
if __name__=='__main__':
    cs=[c for c in casos() if c[1].year==2026 and all(os.path.exists(V+f'{q}_{c[1]:%Y%m%d}.npz') for q in 'cv')]; M=dict(np.load(V+'medsea.npz'))
    for d in sorted({c[1].replace(hour=0) for c in cs}): otras(d)
    cs=cs[::2]; print(len(cs),'salidas de',len({c[1] for c in cs}),'fechas',flush=True); R=[]
    with Pool(3,maxtasksperchild=8) as p:
        for i,x in enumerate(p.imap_unordered(uno,cs)):
            R+=x; pickle.dump(R,open(V+'combinar.pkl','wb')) if i%10==9 or i==len(cs)-1 else 0
    for h in (6,12,24,48):
        for q in ('SOCIB','sin ECMWF','las cuatro'):
            x=np.array([y[4:] for y in R if y[0]==q and y[1]==h],float); print(f'+{h:2} {q:11} n={len(x)} centro {np.median(x[:,0]):5.1f} mn | amplia {x[:,1].mean():.0%} {np.median(x[:,4]):5.0f} mn² | prioritaria {x[:,2].mean():.0%} {np.median(x[:,5]):4.0f} | IAMSAR {x[:,3].mean():.0%} {np.median(x[:,6]):5.0f}')
