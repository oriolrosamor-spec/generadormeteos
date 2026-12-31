"""Desacuerdo de WMOP con SMOC (2026) y con HYCOM (2023 y 2026) en la última posición, y holgura de cada zona."""
import sys,os,glob,pickle; sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parents[2]),str(__import__('pathlib').Path(__file__).resolve().parent)]; V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'')
import numpy as np; from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor
from deriva import datos as D; from deriva.geo import a_plano,girar; from omfiles import OmFileReader; from contraste_f import bil
KT=D.KT; E0=datetime(1970,1,1); r=pickle.load(open(V+'res.pkl','rb'))
def smoc(k):
    i0,i1,j0,j1=int(117.4*12),int(121.9*12),int(178.7*12),int(185.3*12); o=[]
    for c in 'uv':
        u=f'https://openmeteo.s3.amazonaws.com/data/meteofrance_currents/ocean_{c}_current/chunk_{k}.om'; o.append(OmFileReader.from_fsspec(D._fichero(u),u)[i0:i1,j0:j1,:])
    return np.arange(i0,i1)/12-80,np.arange(j0,j1)/12-180,(o[0]+1j*o[1])/KT
seg=lambda t:(t-E0).total_seconds(); cks=sorted({int((seg(x[1])+h*3600)//1296000) for x in r if x[1].year==2026 for h in (0,48)})
with ThreadPoolExecutor(4) as h: SM=dict(zip(cks,h.map(smoc,cks)))
def en(q,y,x,z,t,a,b):
    k=np.searchsorted(q,t)
    if not 0<k<len(q): return np.nan
    g=(t-q[k-1])/(q[k]-q[k-1]); return (1-g)*bil(y,x,z[k-1],a,b)+g*bil(y,x,z[k],a,b)
sal=[]
for n,t,p0,o,_ in r:
    c=np.load(V+f'c_{t:%Y%m%d}.npz'); cs=np.array([seg(D.WMOP_EPOCA+timedelta(seconds=float(x))) for x in c['s']]); cz=c['u']+1j*c['v']; f=V+f'h_{t:%Y%m%d}.npz'; hy=np.load(f) if os.path.exists(f) else None; d=[];e=[];a=[]
    for h in range(0,49,3):
        s=seg(t)+h*3600; w=en(cs,c['la'],c['lo'],cz,s,*p0)
        if not np.isfinite(w): continue
        a.append(abs(w))
        if t.year==2026: k=int(s//1296000); y,x,z=SM[k]; d.append(abs(w-bil(y,x,z[:,:,int((s-k*1296000)//3600)],*p0)))
        if hy is not None: e.append(abs(w-en(hy['t'],hy['la'],hy['lo'],hy['z'],s,*p0)))
    m=lambda v:float(np.nanmean(v)) if len(v) and np.isfinite(v).sum()>=6 else np.nan
    for x in o:
        H=[]
        for v in ('va','vi'):
            q=np.array(x[v]); cen=q.mean(0); X,Y=a_plano(q[:,0],q[:,1],*cen); L=np.array([X[0]-X[3],Y[0]-Y[3]])/2; T=np.array([X[1]-X[0],Y[1]-Y[0]])/2; B=np.array([float(k) for k in a_plano(x['real'][0],x['real'][1],*cen)]); H.append(max(abs(B@L)/(L@L),abs(B@T)/(T@T)))
        sal.append((t.year,seg(t)//86400,x['h'],m(d),m(e),m(a),H[0],H[1],x['a90'],x['ai'],x['amplia'],x['iam']))
s=np.array(sal,float); print('coincide con lo guardado',np.mean((s[:,6]<=1)==s[:,10]),np.mean((s[:,7]<=1)==s[:,11])); np.save(V+'z1.npy',s)
for n,j,ys in (('2026 SMOC',3,(2026,)),('2023 HYCOM',4,(2023,))):
    m0=np.isin(s[:,0],ys)&np.isfinite(s[:,j])
    for h in (6,12,24,48):
        m=m0&(s[:,2]==h); b=np.digitize(s[:,j],(.3,.4)); print(n,h,'h',[(('<.3','.3-.4','>.4')[i],int((m&(b==i)).sum()),len(np.unique(s[m&(b==i),1])),'amplia %.0f%% iamsar %.0f%% factor90 %.2f'%(100*s[m&(b==i),10].mean(),100*s[m&(b==i),11].mean(),np.percentile(s[m&(b==i),6],90))) for i in range(3) if (m&(b==i)).any()],'corr %.2f'%np.corrcoef(s[m,j],s[m,6])[0,1])
