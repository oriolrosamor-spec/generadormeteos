"""HYCOM en la zona del radar de Ibiza, octubre a diciembre de 2026, para l5_modelos.py. Es el análisis, no la previsión de cada día: HYCOM no la conserva."""
import os,sys,pickle,numpy as np; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from concurrent.futures import ThreadPoolExecutor as T; from datetime import datetime,timedelta
import requests; U='https://tds.hycom.org/thredds/dodsC/ESPC-D-V02/'; E=datetime(2000,1,1); KT=.514444
def od(u,c,f,t):
    for i in range(3):
        try: r=requests.get(f'{U}{u}.dods?{c}'.replace('[','%5B').replace(']','%5D'),timeout=90); r.raise_for_status(); break
        except requests.RequestException:
            if i==2: raise
    b=r.content.partition(b'\nData:\n')[2]; n=int(np.prod(f)); assert b[:8]==n.to_bytes(4,'big')*2; return np.frombuffer(b,t,n,8).reshape(f)
def ejes(y):
    n=int(requests.get(f'{U}u3z/{y}.dds',timeout=60).text.split('time = ')[1].split(']')[0]); return od(f'u3z/{y}','time',(n,),'>f8').astype(float)
la=od('u3z/2026','lat',(4251,),'>f8').astype(float); lo=od('u3z/2026','lon',(4500,),'>f8').astype(float); i=np.flatnonzero((la>=38)&(la<=39.5)); j=np.flatnonzero((lo>=.2)&(lo<=1.8)); h0=(datetime(2026,10,1)-E)/timedelta(hours=1)
def trozo(a):
    y,k=a; w=[]
    for v in 'uv': x=od(f'{v}3z/{y}',f'water_{v}.water_{v}[{k[0]}:1:{k[-1]}][0:1:0][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]',(len(k),1,len(i),len(j)),'>i4')[:,0].astype(float); x[x<=-29999]=np.nan; w.append(x*.001/KT)
    return w[0]+1j*w[1]
t=ejes(2026); k=np.flatnonzero((t>=h0)&(t<=h0+92*24+72)); P=[(2026,q) for q in np.array_split(k,max(1,len(k)//56))]; ts=[t[k]]
with T(4) as h: z=list(h.map(trozo,P))
pickle.dump(([E+timedelta(hours=float(x)) for x in np.concatenate(ts)],la[i],lo[j],np.concatenate(z).astype('complex64')),open(os.path.join(os.environ['DERIVA_VALIDACION'],'apr','hycom.pkl'),'wb'))
z=np.concatenate(z); print(z.shape,ts[0][[0,-1]]-h0,f'hueco {np.isnan(z).mean():.0%}',f'{np.nanmedian(abs(z)):.2f} kt')
