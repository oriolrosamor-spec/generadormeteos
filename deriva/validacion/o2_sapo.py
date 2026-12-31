import sys,numpy as np,pickle,time
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos
from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor as T
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'ola',''); R='https://thredds.socib.es/thredds/dodsC/operational_models/oceanographical/wave/sapo_ib/'
P=((39.865058,2.665055),(39.403056,3.286667),(38.813817,.808467),(39.498883,2.702133)); la=np.linspace(38.472218,40.222218,127); lo=np.linspace(.4722222,4.5555553,295); I=[(abs(la-a).argmin(),abs(lo-b).argmin()) for a,b in P]
def uno(d):
    u=f'{R}{d:%Y/%m}/sapo_ib_swan_{d:%Y%m%d}000000.nc'; o=[]
    for i,j in I:
        try: o.append(datos._opendap(u,(f'significant_wave_height.significant_wave_height[0:1:72][{i}:1:{i+1}][{j}:1:{j+1}]',(73,2,2),'>i4'))[0].copy())
        except Exception as e: return d,repr(e)[:100]
    return d,np.array(o)
D=[datetime(2025,1,2)+timedelta(days=k) for k in range(0,728)]; t0=time.time(); r=[]
with T(14) as p:
    for x in p.map(uno,D):
        r.append(x)
pickle.dump(r,open(V+'sapo.pkl','wb')); ok=[x for x in r if not isinstance(x[1],str)]; print(len(ok),'de',len(D),round(time.time()-t0),'s',[x for x in r if isinstance(x[1],str)][:3]); print(ok[-1][0],ok[-1][1][:,:3,0,0])
