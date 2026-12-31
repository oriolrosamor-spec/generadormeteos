import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,json,re,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from deriva import datos as D
V=DATOS
M=[(u,d,e) for u,d,e in json.load(open(V+'meta.json')) if re.search('carthe|hereon',u)]
def uno(x):
    u,d,e=x; n=int(re.search(r'time = (\d+)',e).group(1))
    try:
        unidad=re.search(r'String units "([^"]*since[^"]*)"',d).group(1)
        t,la,lo=D._opendap('https://thredds.socib.es/thredds/dodsC/'+u,*[(v,(n,),'>f8') for v in ('time','LAT','LON')])
        return re.search(r'(carthe|hereon)\d+',u.split('/')[2]).group(0),unidad,t.astype(float),la.astype(float),lo.astype(float)
    except Exception as ex: return u[-60:],repr(ex)[:100],None,None,None
with ThreadPoolExecutor(6) as h: r=list(h.map(uno,M))
pickle.dump(r,open(V+'boyas_crudo.pkl','wb'))
for n,u,t,la,lo in r:
    if t is None: print('MAL',n,u); continue
    d=np.diff(t); print(n,u[:32],datetime(1970,1,1)+timedelta(seconds=t[0]),len(t),'paso med %.0f max %.1fh'%(np.median(d) if len(d) else 0,max(d,default=0)/3600),'lat %.1f-%.1f lon %.1f-%.1f nan %d'%(np.nanmin(la),np.nanmax(la),np.nanmin(lo),np.nanmax(lo),np.isnan(la).sum()))
