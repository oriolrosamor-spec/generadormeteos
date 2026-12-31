import sys,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from campos import *; from omfiles import OmFileReader
F=np.load(V+'forz.npy'); T=F[:,8]+F[:,1]*3600+5400; la,lo=F[:,9],F[:,10]; R=F[:,2]+1j*F[:,3]; C=F[:,4]+1j*F[:,5]; W=F[:,6]+1j*F[:,7]
B0='https://thredds.socib.es/thredds/dodsC/hf_radar/hf_radar_ibiza-scb_codarssproc001/L1/'
ej=[None]
def radar(ym):
    y,m=divmod(ym,100); n=int((datetime(y+m//12,m%12+1,1)-datetime(y,m,1)).days*24); u=f'{B0}{y}/dep0001_hf-radar-ibiza_scb-codarssproc001_L1_{y}-{m:02d}.nc'
    import re
    try:
        t0=D._sesion().get(u+'.dds',timeout=30).text; n=int(re.search(r'time = (\d+)',t0).group(1)); a,b=map(int,re.search(r'U\[time = \d+\]\[lat = (\d+)\]\[lon = (\d+)\]',t0).groups())
        t,y1,x1=D._opendap(u,('time',(n,),'>f8'),('LAT',(a,),'>f8'),('LON',(b,),'>f8'))
        U,Vv=(D._opendap(u,(v,(n,a,b),'>f8'))[0].astype(float)/KT for v in 'UV')
        r=D._sesion().get(f'{u}.dods?QC_U,QC_V',timeout=60).content.partition(b'\nData:\n')[2]; N=n*a*b; pad=(4-N%4)%4
        q1=np.frombuffer(r,'i1',N,8).reshape(n,a,b); q2=np.frombuffer(r,'i1',N,8+N+pad+8).reshape(n,a,b)
        z=U+1j*Vv; z[~(np.isin(q1,(1,2))&np.isin(q2,(1,2)))|~np.isfinite(z)]=np.nan; return ym,t.astype(float),y1.astype(float),x1.astype(float),z
    except Exception as e: return ym,repr(e)[:150]
def smoc(k):
    i0,i1,j0,j1=int(117.4*12),int(121.9*12),int(178.7*12),int(185.3*12); o=[]
    for c in 'uv':
        u=f'https://openmeteo.s3.amazonaws.com/data/meteofrance_currents/ocean_{c}_current/chunk_{k}.om'; o.append(OmFileReader.from_fsspec(D._fichero(u),u)[i0:i1,j0:j1,:])
    return k,np.arange(i0,i1)/12-80,np.arange(j0,j1)/12-180,(o[0]+1j*o[1])/KT
def bil(y,x,z,a,b):
    if not(y[0]<=a<=y[-1] and x[0]<=b<=x[-1]): return np.nan
    i,j=np.searchsorted(y,a)-1,np.searchsorted(x,b)-1; i,j=max(i,0),max(j,0); f,g=(a-y[i])/(y[i+1]-y[i]),(b-x[j])/(x[j+1]-x[j]); s=z[i:i+2,j:j+2]; w=np.outer([1-f,f],[1-g,g]); ok=np.isfinite(s)
    return (np.where(ok,s,0)*w).sum()/w[ok].sum() if w[ok].sum()>.6 else np.nan
H=np.full(len(R),np.nan+0j); S=H.copy()
with ThreadPoolExecutor(4) as h:
    rr=[h.submit(radar,int(x)) for x in np.unique(F[:,0])]; ks=np.unique((T[T>1.7e9]//(360*3600)).astype(int)); ss=[h.submit(smoc,int(k)) for k in ks]
    for x in rr:
        x=x.result()
        if len(x)==2: print(x); continue
        ym,t,y,xx,z=x; o=np.argsort(y); y,z=y[o],z[:,o]; n=0
        for i in np.flatnonzero(F[:,0]==ym):
            m=np.flatnonzero(abs(t-T[i])<=5400); v=[bil(y,xx,z[k],la[i],lo[i]) for k in m]; v=[q for q in v if np.isfinite(q)]
            if len(v)>=2: H[i]=np.mean(v); n+=1
        print('radar',ym,'puntos',n)
    for x in ss:
        k,y,xx,z=x.result(); 
        for i in np.flatnonzero((T//(360*3600)).astype(int)==k):
            a=T[i]/3600-k*360; j=[int(a)+d for d in (-1,0,1,2) if 0<=int(a)+d<360]; S[i]=np.nanmean([bil(y,xx,z[:,:,q],la[i],lo[i]) for q in j])
np.savez(V+'contraste.npz',R=R,C=C,W=W,H=H,S=S,T=T,ym=F[:,0],k=F[:,1])
def e(n,c,m): r=R[m];c=c[m]; print(f'  {n:14} n={m.sum()} error mediano {np.median(abs(r-c)):.2f} kt corr {np.corrcoef(np.r_[r.real,r.imag],np.r_[c.real,c.imag])[0,1]:.2f} rumbo<45 {np.mean(abs(np.degrees(np.angle(c/r)))<45):.0%} fuerza {abs(c).mean():.2f} vs {abs(r).mean():.2f}')
m=np.isfinite(H); print('donde ve el radar'); e('radar',H,m); e('WMOP',C,m); e('quieto',0*C+1e-9,m)
m=np.isfinite(S); print('2026'); e('SMOC',S,m); e('WMOP',C,m); e('media',(S+C)/2,m)
m=np.isfinite(S)&np.isfinite(H); print('2026 con radar'); e('radar',H,m); e('SMOC',S,m); e('WMOP',C,m)
