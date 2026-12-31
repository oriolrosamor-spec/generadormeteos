import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import pickle,numpy as np; V=DATOS
r=pickle.load(open(V+'res.pkl','rb')); X=Y=.1
for h in (6,12,24,48):
    q=[(x[0],o) for x in r for o in x[3] if o['h']==h]; dd=[];De=[]
    for _,o in q:
        c=np.mean(o['vi'],0); p=o['real']; dy=(p[0]-c[0])*60; dx=(p[1]-c[1])*60*np.cos(np.radians(c[0]))
        a=np.array(o['vi']); e=(a[1]-a[0])*[1,np.cos(np.radians(c[0]))]; t=np.arctan2(e[1],e[0]); dd.append(max(abs(dy*np.cos(t)+dx*np.sin(t)),abs(-dy*np.sin(t)+dx*np.cos(t)))); E=np.sqrt(o['ai'])/2/1.1; De.append(np.sqrt(max(E**2-X*X-Y*Y,0)))
    dd,De=np.array(dd),np.array(De); L=De*8; f=lambda R:f'{np.mean(dd<R*1.1):.0%}'
    s=lambda d:np.sqrt(d*d+X*X+Y*Y)
    print(f"+{h} hoy 1/8 {f(s(L/8))} | 1/3 {f(s(L/3))} | 0,3 kt por hora {f(s(np.full_like(L,.3*h)))} area {4*(1.1*.3*h)**2:.0f} | 0,3 kt con fs 1,6 {np.mean(dd<s(.3*h)*1.6):.0%} | recorrido previsto med {np.median(L):.1f} ")
