"""Baja la corriente (pasada del dia) y el viento ERA5 de cada dia de prueba."""
import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,pickle,os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from deriva import datos as D
V=DATOS; KT=D.KT; E0=datetime(1970,1,1)
B=(37.4,41.8,-1.2,5.2)
B_=[x for x in pickle.load(open(V+'boyas_l.pkl','rb')) if len(x[2])>200]
def en(b,t):
    s=(t-E0).total_seconds(); T=b[2]; k=np.searchsorted(T,s)
    if k==0 or k>=len(T) or T[k]-T[k-1]>5400: return None
    f=(s-T[k-1])/(T[k]-T[k-1]); return b[3][k-1]+f*(b[3][k]-b[3][k-1]), b[4][k-1]+f*(b[4][k]-b[4][k-1])
def dias():
    out=[]
    for a,b,p in ((datetime(2018,11,16),datetime(2018,12,18),3),(datetime(2023,4,27),datetime(2023,7,28),4),(datetime(2023,9,8),datetime(2023,9,20),2),(datetime(2026,4,17),datetime(2026,6,30),4)):
        while a<=b: out.append(a); a+=timedelta(days=p)
    return out
def casos():
    out=[]
    for d in dias():
        t=d+timedelta(hours=6)
        for b in B_:
            ps=[en(b,t+timedelta(hours=h)) for h in (0,6,12,24,48)]
            if None in ps or not all(B[0]+.3<p[0]<B[1]-.3 and B[2]+.3<p[1]<B[3]-.3 for p in ps): continue
            s0=(t-E0).total_seconds()
            if ((b[5]>=s0)&(b[5]<=s0+48*3600)).any(): continue
            out.append((b[0],t,ps))
    return out
def corr(d):
    f=V+f'c_{d:%Y%m%d}.npz'
    if os.path.exists(f): return 'ya'
    try:
        import re
        u=f"{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc"
        N=min(25,int(re.search(r"ocean_time = (\d+)",D._sesion().get(u+".dds",timeout=30).text).group(1)))
        s,la,lo=D._opendap(u,(f"ocean_time[0:1:{N-1}]",(N,),">f8"),("lat_uv",(539,),">f8"),("lon_uv",(631,),">f8"))
        i=np.flatnonzero((la>=B[0])&(la<=B[1])); j=np.flatnonzero((lo>=B[2])&(lo<=B[3])); fo=(N,len(i),len(j)); c=f"[0:1:{N-1}][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]"
        uv=[D._opendap(u,(f"{v}.{v}{c}",fo,">f4"))[0].astype('f4')/KT for v in 'uv']
        np.savez(f,s=s,la=la[i].astype(float),lo=lo[j].astype(float),u=uv[0],v=uv[1]); return 'ok'
    except Exception as e: return repr(e)[:110]
def viento(d):
    f=V+f'v_{d:%Y%m%d}.npz'
    if os.path.exists(f): return 'ya'
    from omfiles import OmFileReader
    h0=int((d-E0).total_seconds()//3600); i0,i1=int((37+90)*4),int((42.25+90)*4); j0,j1=int(178.5*4),int(185.75*4); r=[]
    try:
        for c in 'uv':
            tr=[]
            if d.year<2022: ks=[(f'year_{d.year}',int((datetime(d.year,1,1)-E0).total_seconds()//3600))]
            else: ks=[(f'chunk_{k}',k*504) for k in range(h0//504,(h0+60)//504+1)]
            for n,b in ks:
                url=f'https://openmeteo.s3.amazonaws.com/data/copernicus_era5/wind_{c}_component_10m/{n}.om'; x=OmFileReader.from_fsspec(D._fichero(url),url)
                a,z=max(h0-b,0),min(h0+61-b,x.shape[2]); tr.append(x[i0:i1,j0:j1,a:z])
            r.append(np.moveaxis(np.concatenate(tr,2),2,0).astype('f4')/KT)
        np.savez(f,u=r[0],v=r[1],la=np.arange(i0,i1)/4-90,lo=np.arange(j0,j1)/4-180); return f'ok {r[0].shape}'
    except Exception as e: return repr(e)[:110]
if __name__=='__main__':
    cs=casos(); ds=sorted({c[1].replace(hour=0) for c in cs}); print(len(cs),'casos en',len(ds),'dias')
    with ThreadPoolExecutor(3) as h, ThreadPoolExecutor(4) as g:
        a,b=h.map(corr,ds),g.map(viento,ds)
        for d,x,y in zip(ds,a,b): print(f'{d:%Y-%m-%d}',x,'|',y,flush=True)
