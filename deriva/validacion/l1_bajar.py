"""Previsiones para comparar luego con lo medido. `atras`: las de SOCIB y SMOC y el radar, de octubre a diciembre de 2026 (ahora lo hace deriva/metricas/bajar.py).
`hoy carpeta`: la previsión de MEDSEA y de SMOC tal como está ahora, de todo Baleares, porque después se corrige o se borra."""
import sys,os,pickle,numpy as np; from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parents[2])); from deriva import datos as D
from omfiles import OmFileReader; from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor as T; H=timedelta(hours=1)
ZONA=(37.5,41.,-.5,5.5)  # fija: no depende de ningún caso
def smoc(d,zona=(38.,39.4,.2,1.7),n=96):
    i0,i1,j0,j1=(round((v+o)*12)+k for v,o,k in zip(zona,(80,80,180,180),(0,1,0,1))); r=[]
    for v in D.CORRIENTE:
        u=f'https://openmeteo.s3.amazonaws.com/data_run/{D.SMOC.clave}/{d:%Y/%m/%d}/0000Z/{v}.om'; r.append(OmFileReader.from_fsspec(D._fichero(u),u)[i0:i1,j0:j1,:n])
    return [d+k*H for k in range(r[0].shape[-1])],-80+np.arange(i0,i1)/12,-180+np.arange(j0,j1)/12,np.moveaxis((r[0]+1j*r[1])/D.KT,-1,0).astype('complex64')
def socib(d):
    url=f'{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc'; s,la,lo=D._opendap(url,('ocean_time[0:1:24]',(25,),'>f8'),('lat_uv',(539,),'>f8'),('lon_uv',(631,),'>f8'))
    i=np.flatnonzero((la>=38.1)&(la<=39.3)); j=np.flatnonzero((lo>=.3)&(lo<=1.6)); f=(25,len(i),len(j)); c=f'[0:1:24][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]'
    u,v=D._opendap(url,*((f'{k}.{k}{c}',f,'>f4') for k in 'uv')); z=(u+1j*v)/D.KT; z[abs(z)>20]=np.nan
    return [D.WMOP_EPOCA+x*timedelta(seconds=1) for x in s.astype(float)],la[i].astype(float),lo[j].astype(float),z.astype('complex64')
def radar():
    p=[D._radar_mes(2026,m,datetime(2026,m,1),datetime(2027,1,1)) for m in (10,11,12)]; return [t for x in p for t in x[0]],p[0][1],p[0][2],np.concatenate([x[3] for x in p]).astype('complex64')
def atras():
    A=Path(os.environ['DERIVA_VALIDACION'],'apr'); A.mkdir(exist_ok=True)
    for f in (socib,smoc):
        def uno(d):
            try: return f(d)
            except OSError as e: print(f.__name__,f'{d:%d/%m}',repr(e)[:80])
        ds=[datetime(2026,10,1)+timedelta(days=i) for i in range(92)]
        with T(8) as p: pickle.dump({d:x for d,x in zip(ds,p.map(uno,ds)) if x},open(A/f'{f.__name__}.pkl','wb'))
    pickle.dump(radar(),open(A/'radar.pkl','wb'))
def medsea():
    """(pasada, [horas, lats, lons, z]) desde las 00 UTC del día de la última pasada, 72 h cada 3."""
    v=D._versiones(*D.MEDSEA_SERIES[0][:2])[0]; d,url=v[2],v[3]['geoChunked']; sur,norte,oeste,este=ZONA; z={}
    with T(16) as h:
        for lo in np.arange(oeste,este,1):  # descargar_medsea da cinco grados alrededor del punto
            if not z or lo+.5>max(z): 
                c=D.descargar_medsea(d,d+72*H,39.5,lo+.5,h); i=(c.lats>=sur)&(c.lats<=norte); t=[k for k,x in enumerate(c.tiempos) if not (x-d)%(3*H)]
                q=(c.u+1j*c.v)[t][:,i]; z.update({float(x):q[:,:,k] for k,x in enumerate(c.lons) if oeste<=x<=este}); eje=[c.tiempos[k] for k in t],c.lats[i]
    lons=sorted(z); return d,(*eje,np.array(lons),np.stack([z[x] for x in lons],-1))
def hoy(carpeta):
    def guarda(n,d,x):
        f=Path(carpeta,f'{d:%Y}',f'{n}_{d:%Y%m%d}.npz'); f.parent.mkdir(parents=True,exist_ok=True); t,la,lo,z=x; c=lambda a:np.where(np.isfinite(a),np.round(a*1000),-32768).astype('i2')
        if f.exists(): print('ya estaba',f.name); return
        np.savez_compressed(f,t=np.array(t,'datetime64[s]'),lat=np.float32(la),lon=np.float32(lo),u=c(z.real),v=c(z.imag),milinudos=True); print(f.name,z.shape,f'{f.stat().st_size/1e3:.0f} kB',f'{np.nanmedian(abs(z)):.2f} kt')
    mal=0
    def smoc_ultima():
        d=D._ultima(D.SMOC)[0]; t,la,lo,z=smoc(d,ZONA,73); return d,(t[::3],la,lo,z[::3])
    for n,f in (('medsea',medsea),('smoc',smoc_ultima)):
        try: guarda(n,*f())
        except Exception as e: mal+=1; print(n,'no ha llegado:',repr(e)[:200])
    return mal
if __name__=='__main__': sys.exit(hoy(sys.argv[2]) if sys.argv[1]=='hoy' else atras())
