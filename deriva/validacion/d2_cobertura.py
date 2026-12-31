"""Qué parte de la zona del CCS Palma cubre cada fuente. El límite sur y este es el de los mapas del Manual SAR II (págs. 410-415),
leído a ojo; por el oeste y el norte el mapa no lo da, y aquí se corta en 0,5 O y 41 N."""
import sys,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from matplotlib.path import Path as P; from opendrift.readers.reader_global_landmask import get_mask; from datetime import datetime
from deriva import datos as D, oleaje as O; from deriva.unidades import distancia
Z=P([(-.5,41),(4.67,41),(4.67,39),(3.75,38.33),(1.13,37.3),(-.5,37.3)])
o,a=(x.ravel() for x in np.meshgrid(np.arange(-.5,4.7,.05),np.arange(37.3,41,.05))); k=Z.contains_points(np.c_[o,a])&~np.asarray(get_mask().contains_many(o,a)); o,a=o[k],a[k]; w=np.cos(np.radians(a))
def di(n,m): print(f'{n:28} {100*w[m].sum()/w.sum():5.1f} %')
print(len(a),'puntos de mar,',round(w.sum()*9),'mn²')
for m in (D.AROME,D.ARPEGE,D.ECMWF,D.SMOC): di(m.nombre[:28],(a>=m.sur)&(a<=m.sur+m.malla*(m.filas-1))&(o>=m.oeste)&(o<=m.oeste+m.malla*(m.columnas-1)))
la,lo,u=D._opendap(D.WMOP_RAIZ+'2026/12/roms_wmop_surface_20261230.nc',('lat_uv',(539,),'>f8'),('lon_uv',(631,),'>f8'),('u.u[0:1:0][0:1:538][0:1:630]',(1,539,631),'>f4'))
di('SOCIB WMOP',np.isfinite(u[0][np.abs(la[:,None]-a).argmin(0),np.abs(lo[:,None]-o).argmin(0)])); di('SAPO',(a>=O.SAPO_LATS[0])&(a<=O.SAPO_LATS[-1])&(o>=O.SAPO_LONS[0])&(o<=O.SAPO_LONS[-1]))
h,A,B,z=D._radar_mes(2026,12,datetime(2026,12,1),datetime(2026,12,28)); m=np.isfinite(z).mean(0)>.3; i,j=np.abs(A[:,None]-a).argmin(0),np.abs(B[:,None]-o).argmin(0)
di('Radar HF de Ibiza',m[i,j]&(a>A[0])&(a<A[-1])&(o>B[0])&(o<B[-1]))
for t in (datetime(2026,12,28),): 
    b=[x for x in D.descargar_boyas(t,t) if x.viento]; di('a 60 mn de una boya',np.any([[distancia([(x,y),(c.lat,c.lon)])<=60 for x,y in zip(a,o)] for c in b],0)); print([(c.nombre,round(c.lat,2),round(c.lon,2)) for c in b])
for n,c in (('Puertos costera Ibiza',(38.53,39.32,.65,1.88)),('Puertos costera Palma',(39.06,39.86,1.90,2.99)),('Puertos costera Mahón',(39.73,40.03,4.22,4.43))): di(n,(a>=c[0])&(a<=c[1])&(o>=c[2])&(o<=c[3]))
