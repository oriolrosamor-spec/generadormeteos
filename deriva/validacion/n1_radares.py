"""Radares del Delta del Ebro y de Cataluña (Copernicus) frente a las boyas a la deriva de 2026, en los tramos de contraste.py."""
import sys,os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import requests,numpy as np,netCDF4 as N; from concurrent.futures import ThreadPoolExecutor; V=os.path.join(os.environ['DERIVA_VALIDACION'],''); KT=.514444; import threading; L=threading.Lock()  # netCDF no admite hilos
U='https://s3.waw3-1.cloudferro.com/mdl-native-03/native/INSITU_GLO_PHY_UV_DISCRETE_NRT_013_048/cmems_obs-ins_glo_phy-cur_nrt_radar-total_irr_202211/monthly/HF/'
def mes(r,m):
    f=V+f'rad_{r}_{m}.npz'
    if not os.path.exists(f):
        c=requests.get(f'{U}{m}/GL_TV_HF_HFR-{r}-Total_{m}.nc',timeout=100); c.raise_for_status(); L.acquire(); d=N.Dataset('x',memory=c.content)
        g=lambda k:np.ma.filled(d[k][:,0].astype('f4'),np.nan); z=(g('EWCT')+1j*g('NSCT'))/KT; z[~np.isin(np.ma.filled(d['QCflag'][:,0],9),(1,2))]=np.nan
        np.savez_compressed(f,t=np.round((np.array(d['TIME'][:])-7305)*24*2)/2,la=np.array(d['LATITUDE'][:]),lo=np.array(d['LONGITUDE'][:]),z=z.astype('complex64'),mb=len(c.content)/1e6); L.release()
    return dict(np.load(f))
def en(x,t,a,o):
    """Media de la hora t-1 a t+2 en la celda más próxima."""
    la,lo=x['la'],x['lo']
    if not(la.min()<=a<=la.max() and lo.min()<=o<=lo.max()): return np.nan
    k=(x['t']>=t-1)&(x['t']<=t+2); q=x['z'][k,abs(la-a).argmin(),abs(lo-o).argmin()]; q=q[np.isfinite(q)]; return q.mean() if len(q)>=2 else np.nan
if __name__=='__main__':
    n=np.load(V+'contraste.npz'); F=np.load(V+'forz.npy'); T,R,C,S=(n[k] for k in 'TRCS'); a,o=F[:,9],F[:,10]; M=np.load(V+'medsea.npz')['M']; q=T.astype('datetime64[s]').astype('datetime64[M]').astype(str)
    for r,ms in (('DeltaEbro','2023-04 2023-05 2023-06 2023-07 2023-09 2026-04 2026-05 2026-06'),('ICATMAR','2023-05 2023-06 2023-07 2023-09 2026-06')):
        Q=np.full(len(R),np.nan+0j); ms=ms.split()
        for m in ms:
            x=mes(r,m.replace('-',''))
            for i in np.flatnonzero(q==m): Q[i]=en(x,T[i]/3600,a[i],o[i])
        np.save(V+f'radar_{r}.npy',Q)
        for t,k in (('todo',np.isfinite(Q)&np.isfinite(C)),('2026',np.isfinite(Q)&np.isfinite(C)&np.isfinite(M))):
            if k.sum()<5: continue
            print(r,t,'tramos',k.sum(),'meses',{m:int((k&(q==m)).sum()) for m in ms})
            for w,c in (('radar',Q),('SOCIB',C),('SMOC',S),('MEDSEA',M),('quieta',0*C)):
                j=k&np.isfinite(c); d=abs(R-c)[j]
                if j.sum()>4: print(f'   {w:8} n={j.sum()} error mediano {np.median(d):.2f} kt, <=0,3: {np.mean(d<=.3):.0%}')
