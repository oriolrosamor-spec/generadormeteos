"""La ola de MFWAM (archivo de Open-Meteo), Copernicus MEDSEA y Puertos del Estado en las boyas y horas de o3_oleaje.py. Uso: o5_otras_olas.py baja|puertos|tabla"""
import sys,os,pickle,time,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos as D, oleaje as O
from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor as T; V=os.path.join(os.environ['DERIVA_VALIDACION'],'ola','')
P=((39.865058,2.665055),(39.403056,3.286667),(38.813817,.808467),(39.498883,2.702133)); E=datetime(1970,1,1); H=timedelta(hours=1)
A,Z=datetime(2025,1,1),datetime(2026,12,31); N=int((Z-A)/H); a0=int((A-E)/H)
def bil(f,i,j,q):
    """q: [hora,2,2]; con las esquinas de mar que haya."""
    w=np.outer([1-i,i],[1-j,j]); ok=np.isfinite(q); n=(w*ok).sum((1,2)); return np.where(n>.2,(np.where(ok,q,0)*w).sum((1,2))/np.maximum(n,1e-9),np.nan)
def medsea():
    u='https://s3.waw3-1.cloudferro.com/mdl-arco-geo-034/arco/MEDSEA_ANALYSISFORECAST_WAV_006_017/cmems_mod_med_wav_anfc_4.2km_PT1H-i_202311/geoChunked.zarr'
    m=D._json(u+'/.zmetadata')['metadata']; t,la,lo=(D._zarr_eje(u,m,e) for e in ('time','latitude','longitude')); C=m['VHM0/.zarray']; k0=int(np.searchsorted(t,a0*3600)); o=np.full((4,N),np.nan); c={}
    I=[(np.searchsorted(la,a)-1,np.searchsorted(lo,b)-1) for a,b in P]; q={(k,(i+x)//16,(j+y)//16) for i,j in I for x in (0,1) for y in (0,1) for k in range(k0//3216,(k0+N-1)//3216+1)}
    with T(12) as h: c=dict(zip(q,h.map(lambda z:D._zarr_trozo(f'{u}/VHM0/{z[0]}.{z[1]}.{z[2]}',C['chunks'],C['dtype']),q)))
    for n,((i,j),(a,b)) in enumerate(zip(I,P)):
        s=np.full((N,2,2),np.nan)
        for x in (0,1):
            for y in (0,1):
                e=np.concatenate([(lambda z:np.full(3216,np.nan) if z is None else np.where(z[:,(i+x)%16,(j+y)%16]<0,np.nan,z[:,(i+x)%16,(j+y)%16]/1000.))(c[k,(i+x)//16,(j+y)//16]) for k in range(k0//3216,(k0+N-1)//3216+1)]); s[:,x,y]=e[k0%3216:k0%3216+N]
        o[n]=bil(None,(a-la[i])/(la[i+1]-la[i]),(b-lo[j])/(lo[j+1]-lo[j]),s)
    return o
def mfwam():
    M=O.MFWAM; caja=(int((38+80)*12),int((40.5+80)*12),int(180*12),int(184.5*12)); ts=[A+k*H for k in range(0,N,3)]; o=np.full((4,N),np.nan)
    g={}; [g.setdefault((t-E)//(M.trozo_h*H),[]).append(t) for t in ts]
    def f(x):
        try: return x,D._banda(M,'wave_height',x[0],len(x),caja[:2],caja[2:])*D.KT
        except OSError as e: return x,None
    with T(16) as h:
        for x,z in h.map(f,g.values()):
            if z is None: continue
            z=D._rellenar(np.moveaxis(z,2,0)[:,None])[:,0]; z=np.moveaxis(z,0,2)  # la costa, como el motor: con el mar más próximo
            for n,(a,b) in enumerate(P):
                i,j=(a+80)*12-caja[0],(b+180)*12-caja[2]; q=np.moveaxis(z[int(i):int(i)+2,int(j):int(j)+2],2,0); v=bil(None,i%1,j%1,q); o[n,[(t-A)//H for t in x][:len(v)]]=v
    return o
def puertos():
    I=[(abs(O.SAPO_LATS-a).argmin(),abs(O.SAPO_LONS-b).argmin()) for a,b in P]; ds=[A+timedelta(days=k) for k in range(3,728,12)]; R='https://opendap.puertos.es/thredds/dodsC/wave_regional_bal/'
    def f(d):
        u=f'{R}{d:%Y/%m}/HW-{d:%Y%m%d}01-{d+3*24*H:%Y%m%d}00-B{d:%Y%m%d}00-FC.nc'; o=[]
        for i,j in I:
            for v in (0,1,2):
                try: o.append(D._opendap(u,(f'VHM0.VHM0[0:1:71][{i}:1:{i+1}][{j}:1:{j+1}]',(72,2,2),'>i4'))[0].copy()); break
                except Exception as e: x=repr(e)[:110]
            else: return d,x
        return d,np.array(o)
    with T(5) as h: return list(h.map(f,ds))
if sys.argv[1]=='baja':
    a=time.time()
    with T(2) as h: r=[h.submit(x) for x in (medsea,mfwam)]; z=[x.result() for x in r]
    np.savez(V+'otras.npz',medsea=z[0],mfwam=z[1]); print([np.isfinite(x).mean(1).round(2) for x in z],round(time.time()-a),'s')
if sys.argv[1]=='puertos':
    r=pickle.load(open(V+'puertos.pkl','rb')) if os.path.exists(V+'puertos.pkl') else puertos(); pickle.dump(r,open(V+'puertos.pkl','wb')); ok=[x for x in r if not isinstance(x[1],str)]; print(len(ok),'de',len(r),[x for x in r if isinstance(x[1],str)][:2])
    s={d:z for d,z in pickle.load(open(V+'sapo.pkl','rb')) if not isinstance(z,str)}; q=[(z[:,:60],s[d][:,13:73]) for d,z in ok if d in s]  # el de SAPO empieza 12 h antes de la pasada
    if q: a,b=(np.concatenate([x[k].ravel() for x in q]).astype(float) for k in (0,1)); m=(a>=0)&(b>=0); d=abs(a-b)[m]/100; print(len(q),'pasadas comunes; iguales',f'{np.mean(d==0):.1%}','diferencia media',d.mean().round(3),'máxima',d.max())
if sys.argv[1]=='tabla':
    o=np.load(V+'pares.npy'); o=o[(o[:,2]>=0)&(o[:,2]<24)]; z=np.load(V+'otras.npz'); k,h=o[:,0].astype(int),(o[:,1]+o[:,2]).astype(int)-a0; g=(h>=0)&(h<N); o,k,h=o[g],k[g],h[g]
    X={'SAPO':o[:,3],'MFWAM':z['mfwam'][k,h],'MEDSEA':z['medsea'][k,h]}; r=o[:,4]; g=np.all([np.isfinite(x) for x in X.values()],0); r=r[g]; X={n:x[g] for n,x in X.items()}; k=k[g]; dia=(o[g][:,1]//24).astype(int); X['SAPO y MEDSEA']=(X['SAPO']+X['MEDSEA'])/2; X['las tres']=(X['SAPO']+X['MFWAM']+X['MEDSEA'])/3
    c=lambda x:np.digitize(x,(1,1.5),right=True); print(len(r),'parejas',len(set(dia)),'días')
    def di(t,m):
        print(t,m.sum()); f=c(r[m])>0
        for n,x in X.items(): p=x[m]; q=c(p)-c(r[m]); print(f'   {n:14} media {np.mean(p-r[m]):+.2f} error mediano {np.median(abs(p-r[m])):.2f} p90 {np.percentile(abs(p-r[m]),90):.2f} | tramo {np.mean(q==0):.0%} | más de 1 m: tramo {np.mean(q[f]==0):.0%} corta {np.mean(q[f]<0):.0%}')
    di('todas',k>=0); [di(n,k==i) for i,n in enumerate(('Sóller','Porto Colom','Canal de Ibiza','Bahía de Palma'))]
    u=np.unique(dia); G=[np.flatnonzero(dia==q) for q in u]; R=np.random.default_rng(0); E={n:(c(x)==c(r)).astype(float) for n,x in X.items()}
    for n,o_ in [*((n,'SAPO') for n in list(X)[1:]),('MEDSEA','MFWAM')]: D_=np.array([(E[n]-E[o_])[g].sum() for g in G]); C_=np.array([len(g) for g in G]); b=[(lambda q:D_[q].sum()/C_[q].sum())(R.integers(0,len(G),len(G))) for _ in range(2000)]; print(n,'-',o_,'tramo:',(E[n]-E[o_]).mean().round(3),np.percentile(b,(2.5,97.5)).round(3))
