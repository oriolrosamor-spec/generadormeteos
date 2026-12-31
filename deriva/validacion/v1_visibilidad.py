"""La visibilidad de UKMO frente a los METAR de los siete aeropuertos, los días que guarde el servidor (unos 9). Uso: v1_visibilidad.py"""
import sys,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos as D, visibilidad as V
from datetime import timedelta; from concurrent.futures import ThreadPoolExecutor as T
n=D._ahora(); H=timedelta(hours=1)
def metar(a):
    for _ in range(3):
        try: r=D._sesion().get(f'{V.AVWX}metar?ids={a}&format=raw&hours=360',timeout=(5,25)); r.raise_for_status(); break
        except OSError as e: r=None
    if r is None: return a,[]
    o={}
    for l in r.text.splitlines():
        m=V.leer_metar(l,n-7.5*24*H)
        if m: o[m[1]]=m[2]
    return a,sorted(o.items())
UKMO=D.Modelo("ukmo_global_deterministic_10km","UKMO 10 km",-90,-180,.09375,1920,2560,6,1,2,193)
def modelo(a):
    _,la,lo=V.AEROPUERTOS[a]
    try:
        with T(4) as h: c=D.descargar(UKMO,('visibility',)*2,n-15*24*H,n,la,lo,h)
        return a,D.Campo(c.nombre,c.pasada,c.tiempos,c.lats,c.lons,c.u*D.KT/1852,c.v*0)  # `descargar` lo pasa todo a nudos
    except Exception as e: return a,None
with T(9) as h: M=[h.submit(metar,a) for a in V.AEROPUERTOS]; U=[h.submit(modelo,a) for a in V.AEROPUERTOS]; M=dict(x.result() for x in M); U=dict(x.result() for x in U)
P=[]
for a in V.AEROPUERTOS:
    c=U[a]; q=[(m/1852,float(c.en(t,*V.AEROPUERTOS[a][1:])[0][0])) for t,m in M[a] if c and c.cubre(t)]; P+=q; q=np.array(q)
    print(a,len(M[a]),'partes',M[a][0][0] if M[a] else '',len(q),'parejas',*( [f'medida <5 km: {(q[:,0]<2.7).sum()}', f'modelo <5 km: {(q[:,1]<2.7).sum()}'] if len(q) else []))
P=np.array(P); print(len(P),'parejas')
for km in (10,5,3):
    u=km/1.852; o,m=P[:,0]<u-.01,P[:,1]<u-.01; print(f'<{km} km: medida {o.mean():.1%}, modelo {m.mean():.1%} | de las medidas, el modelo da {(o&m).sum()}/{o.sum()} | de las del modelo, ciertas {(o&m).sum()}/{m.sum()}')
