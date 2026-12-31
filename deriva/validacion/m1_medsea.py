"""MEDSEA frente a las boyas a la deriva de 2026, en los mismos puntos y horas que contraste.py."""
import sys,os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import requests,numpy as np; from numcodecs import Blosc; from concurrent.futures import ThreadPoolExecutor; V=os.path.join(os.environ['DERIVA_VALIDACION'],''); KT=.514444
U='https://s3.waw3-1.cloudferro.com/mdl-arco-geo-033/arco/MEDSEA_ANALYSISFORECAST_PHY_006_013/cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m_202611/geoChunked.zarr/'; s=requests.Session(); b=Blosc(); T0=1730419200//3600
def g(k):
    r=s.get(U+k,timeout=30)
    if r.status_code in (403,404): return np.full((3696,16,16),np.nan,'f4')  # trozo entero en tierra: no se guarda
    r.raise_for_status(); return np.frombuffer(b.decode(r.content),'<f4').reshape(3696,16,16)
def campo(bloques=(3,),I=range(10,18),J=range(24,39)):
    la=30.1875+np.arange(I[0]*16,I[-1]*16+16)/24; lo=-17.2916667+np.arange(J[0]*16,J[-1]*16+16)/24
    with ThreadPoolExecutor(24) as h:
        z=[np.concatenate([np.concatenate([np.concatenate([x.result() for x in f],2) for f in m],1) for m in
           [[[h.submit(g,f'{w}/{k}.{i}.{j}') for j in J] for i in I] for k in bloques]]) for w in ('uo','vo')]
    z=(z[0]+1j*z[1])/KT; z[abs(z)>1e3]=np.nan; return T0+bloques[0]*3696,la,lo,z
def bil(la,lo,z,a,o):
    f,c=(a-la[0])*24,(o-lo[0])*24; i,j=int(f),int(c); f,c=f-i,c-j; q=z[...,i:i+2,j:j+2]; w=np.outer([1-f,f],[1-c,c]); ok=np.isfinite(q); n=(w*ok).sum((-1,-2)); return np.where(n>.6,(np.where(ok,q,0)*w).sum((-1,-2))/np.maximum(n,1e-9),np.nan)
if __name__=='__main__':
    n=np.load(V+'contraste.npz'); F=np.load(V+'forz.npy'); T,R,C,S,H,W=(n[k] for k in 'TRCSHW'); a,o=F[:,9],F[:,10]; print('2026:',np.datetime64(int(T[T>1.7e9].min()),'s'),np.datetime64(int(T.max()),'s'))
    h=(T/3600-T0); B=tuple(range(int(h[T>1.7e9].min()//3696),int(h.max()//3696)+1)); t0,la,lo,z=campo(B); M=np.full(len(R),np.nan+0j)
    for i in np.flatnonzero(T>1.7e9): k=int(T[i]/3600-t0); M[i]=np.nanmean(bil(la,lo,z[k-1:k+3],a[i],o[i]))
    np.savez(V+'medsea.npz',M=M,t0=t0,la=la,lo=lo,z=z.astype('complex64'))
    def e(n,c,m): r=R[m];c=c[m]; d=abs(r-c); print(f'  {n:26} n={m.sum()} error mediano {np.median(d):.2f} kt  <=0,3 kt {np.mean(d<=.3):.0%} corr {np.corrcoef(np.r_[r.real,r.imag],np.r_[c.real,c.imag])[0,1]:.2f} fuerza {abs(c).mean():.2f} vs {abs(r).mean():.2f}')
    m=np.isfinite(S)&np.isfinite(M)&np.isfinite(C); print('2026, donde están los tres'); [e(x,y,m) for x,y in (('SOCIB',C),('SMOC',S),('MEDSEA',M),('SOCIB+SMOC',(C+S)/2),('SOCIB+MEDSEA',(C+M)/2),('SMOC+MEDSEA',(S+M)/2),('los tres',(C+S+M)/3),('quieta',0*C))]
    for q in (4,5,6): k=m&(np.array([int(str(np.datetime64(int(t),'s'))[5:7]) for t in T])==q); k.sum() and (print('mes',q),[e(x,y,k) for x,y in (('SOCIB',C),('SMOC',S),('MEDSEA',M))])
    k=m&np.isfinite(H); print('con radar'); [e(x,y,k) for x,y in (('SOCIB',C),('SMOC',S),('MEDSEA',M),('radar',H))]
