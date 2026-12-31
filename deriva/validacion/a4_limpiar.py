import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,json,re,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent)); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np; from concurrent.futures import ThreadPoolExecutor; from deriva import datos as D
V=DATOS; import os
M=[(u,e) for u,d,e in json.load(open(V+'meta.json')) if re.search('carthe|hereon',u)]
def qc(x):
    u,e=x; n=int(re.search(r'time = (\d+)',e).group(1)); from urllib.parse import quote
    r=D._sesion().get(f'https://thredds.socib.es/thredds/dodsC/{u}.ascii?QC_LAT,QC_LON',timeout=30).text
    f=[np.array([int(v) for v in re.sub(r'\s','',b).split(',') if v]) for b in re.findall(r'QC_L(?:AT|ON)\[\d+\]\n([-\d,\s]+)',r)]
    return f if len(f)==2 and all(len(a)==n for a in f) else None
with ThreadPoolExecutor(6) as h: q=list(h.map(qc,M))
r=pickle.load(open(V+'boyas_crudo.pkl','rb')); out=[]; from collections import Counter; print('QC',Counter(int(v) for f in q if f for v in f[0]),'sin QC',sum(f is None for f in q))
from opendrift.readers.reader_global_landmask import get_mask
for (n,u,t,la,lo),f in zip(r,q):
    if len(t)<200: continue
    ok=np.isfinite(la)&np.isfinite(lo)
    if f: ok&=(np.isin(f[0],(0,1,2)))&(np.isin(f[1],(0,1,2)))
    a=ok.sum(); T,A,O=t[ok],la[ok],lo[ok]
    # Fuera los puntos a los que solo se llega a mas de 4 nudos, comparando con la mediana de sus vecinos.
    for _ in range(3):
        if len(T)<10: break
        k=np.arange(len(T)); w=np.array([[max(0,min(len(T)-1,i+j)) for j in range(-4,5)] for i in k]); ma,mo=np.median(A[w],1),np.median(O[w],1)
        d=np.hypot((A-ma)*60,(O-mo)*60*np.cos(np.radians(A))); dt=np.maximum((T[w[:,-1]]-T[w[:,0]])/7200,.4); b=d<np.maximum(4*dt,.5); T,A,O=T[b],A[b],O[b]
    # Tramos malos: mas de 3,5 nudos sostenidos una hora (va en un barco) o en tierra.
    H=np.arange(T[0],T[-1],600.); a1,o1=np.interp(H,T,A),np.interp(H,T,O); v=np.hypot(a1[6:]-a1[:-6],(o1[6:]-o1[:-6])*np.cos(np.radians(39.5)))*60 if len(H)>6 else np.zeros(0)
    malo=np.concatenate([H[:len(v)][v>3.5]+1800,T[get_mask().contains_many(O,A)]]); hueco=T[1:][np.diff(T)>5400]
    print(n,'puntos',len(t),'->',len(T),'| horas en barco/tierra %.0f de %.0f'%((v>3.5).sum()/6+get_mask().contains_many(O,A).mean()*(T[-1]-T[0])/3600,(T[-1]-T[0])/3600))
    out.append((n,u,T,A,O,np.sort(malo)))

pickle.dump(out,open(V+'boyas_l.pkl','wb'))
