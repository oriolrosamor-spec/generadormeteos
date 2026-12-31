import sys,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from campos import *; import requests; from contraste_f import bil
H0=datetime(2000,1,1); S='https://tds.hycom.org/thredds/dodsC/'
def od(u,*p):
    for i in (0,1):
        try: r=requests.get(f"{S}{u}.dods?"+",".join(q[0] for q in p).replace("[","%5B").replace("]","%5D"),timeout=100); r.raise_for_status(); break
        except Exception:
            if i: raise
    c=r.content.partition(b'\nData:\n')[2]; o,k=[],0
    for e,f,t in p: n=int(np.prod(f)); assert c[k:k+8]==n.to_bytes(4,'big')*2,(e,c[k:k+8]); o.append(np.frombuffer(c,t,n,k+8).reshape(f)); k+=8+n*np.dtype(t).itemsize
    return o
F=np.load(V+'forz.npy'); T=F[:,8]+F[:,1]*3600+5400
EJ={}
def ejes(y):
    b='GLBy0.08/expt_93.0/uv3z' if y==2023 else f'ESPC-D-V02/u3z/{y}'; n=16809 if y==2023 else 2888
    (t,),(la,),(lo,)=(od(b,q) for q in (('time',(n,),'>f8'),('lat',(4251,),'>f8'),('lon',(4500,),'>f8'))); return b,t.astype(float),la.astype(float),lo.astype(float)
def dia(d):
    f=V+f'h_{d:%Y%m%d}.npz'
    if os.path.exists(f): return 'ya'
    try:
        b,t,la,lo=EJ[d.year]; h=(d-H0).total_seconds()/3600; k=np.flatnonzero((t>=h+3)&(t<=h+57)); i=np.flatnonzero((la>=B[0])&(la<=B[1]))
        J=[np.flatnonzero(lo>=360+B[2]),np.flatnonzero(lo<=B[3])]; z=[]
        for v in 'uv':
            q=b if v=='u' or d.year==2023 else b.replace('u3z','v3z'); w=[]
            for j in J:
                a,=od(q,(f'water_{v}.water_{v}[{k[0]}:1:{k[-1]}][0:1:0][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]',(len(k),1,len(i),len(j)),'>i4')); w.append(a[:,0])
            a=np.concatenate(w,2).astype(float); a[a<=-29999]=np.nan; z.append(a*.001/KT)
        np.savez(f,t=(t[k]*3600+(H0-E0).total_seconds()),la=la[i],lo=np.r_[lo[J[0]]-360,lo[J[1]]],z=z[0]+1j*z[1]); return f'ok {z[0].shape} hueco {np.isnan(z[0]).mean():.2f}'
    except Exception as e: return repr(e)[:160]
if __name__=='__main__':
    ds=sorted({E0+timedelta(seconds=float(s))-timedelta(hours=6) for s in F[:,8]}); ds=[d for d in ds if d.year in (2023,2026)]
    for y in (2023,2026): EJ[y]=ejes(y)
    ds=ds[::3]
    with ThreadPoolExecutor(3) as h:
        for d,r in zip(ds,h.map(dia,ds)): print(d.date(),r,flush=True)
