import sys,re,pickle,os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np; from concurrent.futures import ThreadPoolExecutor; from datetime import datetime,timedelta; from deriva import datos as D
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); KT=D.KT; B=(37.7,40.0,-.4,2.6)
os.makedirs(V+'r',exist_ok=True)
def dds(u): return D._sesion().get(u+'.dds',timeout=30).text
def wm(d):
    f=V+f'r/w_{d:%Y%m%d}.npz'
    if os.path.exists(f): return 'ya'
    try:
        u=f"{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc"; e=dds(u); m=re.search(r'Float32 u\[(\w+) = (\d+)\]\[(\w+) = (\d+)\]\[(\w+) = (\d+)\]',e)
        if not m: return 'dds '+e[:120].replace('\n',' ')
        N,a,b=int(m[2]),int(m[4]),int(m[6]); N=min(N,25); (s,),(la,),(lo,)=(D._opendap(u,q) for q in ((f'ocean_time[0:1:{N-1}]',(N,),'>f8'),(m[3],(a,),'>f8'),(m[5],(b,),'>f8')))
        i=np.flatnonzero((la>=B[0])&(la<=B[1])); j=np.flatnonzero((lo>=B[2])&(lo<=B[3])); c=f"[0:1:{N-1}][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]"
        uv=[D._opendap(u,(f"{v}.{v}{c}",(N,len(i),len(j)),">f4"))[0].astype('f4')/KT for v in 'uv']; np.savez(f,s=np.array([(D.WMOP_EPOCA+timedelta(seconds=float(x))-datetime(1970,1,1)).total_seconds() for x in s]),la=la[i].astype(float),lo=lo[j].astype(float),z=uv[0]+1j*uv[1]); return f'ok {N}'
    except Exception as x: return repr(x)[:90]
def ra(ym):
    f=V+f'r/r_{ym}.npz'
    if os.path.exists(f): return 'ya'
    y,m=ym//100,ym%100; u=f'https://thredds.socib.es/thredds/dodsC/hf_radar/hf_radar_ibiza-scb_codarssproc001/L1/{y}/dep0001_hf-radar-ibiza_scb-codarssproc001_L1_{y}-{m:02d}.nc'
    try:
        e=dds(u); n=int(re.search(r'time = (\d+)',e)[1]); a,b=map(int,re.search(r'U\[time = \d+\]\[\w+ = (\d+)\]\[\w+ = (\d+)\]',e).groups()); (t,),(la,),(lo,)=(D._opendap(u,q) for q in (('time',(n,),'>f8'),('LAT',(a,),'>f8'),('LON',(b,),'>f8')))
        z=[D._opendap(u,(v,(n,a,b),'>f8'))[0].astype(float)/KT for v in 'UV']; q=[]
        for v in 'UV': c=D._sesion().get(f'{u}.dods?QC_{v}',timeout=60).content.partition(b'\nData:\n')[2]; q.append(np.frombuffer(c,'i1',n*a*b,8).reshape(n,a,b))
        w=z[0]+1j*z[1]; w[~(np.isin(q[0],(1,2))&np.isin(q[1],(1,2)))|~np.isfinite(w)]=np.nan; o=np.argsort(la); np.savez(f,t=t.astype(float),la=la[o].astype(float),lo=lo.astype(float),z=w[:,o]); return f'ok {n} {a}x{b} datos {np.isfinite(w).mean():.2f} dt {np.median(np.diff(t)):.0f}'
    except Exception as x: return repr(x)[:90]
r=lambda a,b:[a+timedelta(days=k) for k in range((b-a).days+1)]
ds=r(datetime(2018,11,14),datetime(2018,11,30))+r(datetime(2023,9,6),datetime(2023,9,21))+r(datetime(2026,4,15),datetime(2026,5,8))+r(datetime(2014,9,29),datetime(2014,10,15))
if __name__=='__main__':
    with ThreadPoolExecutor(3) as h:
        for m,x in zip((201811,202309,202604,202605,201409,201410),h.map(ra,(201811,202309,202604,202605,201409,201410))): print(m,x,flush=True)
        for d,x in zip(ds,h.map(wm,ds)):
            if x[:2]!='ya': print(d.date(),x,flush=True)
