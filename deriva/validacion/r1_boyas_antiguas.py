import sys,json,re,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np, requests; from concurrent.futures import ThreadPoolExecutor; from datetime import datetime,timedelta; from deriva import datos as D
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); f=[x for x in json.load(open(V+'fich.json')) if 2012<=int(x[-13:-9])<=2017]; s=requests.Session(); B='https://thredds.socib.es/thredds/dodsC/'
def uno(u):
    try:
        d,e=s.get(B+u+'.das',timeout=25).text,s.get(B+u+'.dds',timeout=25).text; n=int(re.search(r'time = (\d+)',e).group(1)); vs=re.findall(r'Float64 (\w+)\[time',e); la=next(v for v in vs if v.upper().startswith('LAT')); lo=next(v for v in vs if v.upper().startswith('LON'))
        g=lambda v:D._opendap(B+u,(v,(n,),'>f8'))[0].astype(float); return u.split('/')[2],n,g('time'),g(la),g(lo),re.findall(r'(?:abstract|summary|instrument_type|title) "([^"]*)',d)
    except Exception as x: return u.split('/')[2],repr(x)[:60]
with ThreadPoolExecutor(8) as h: r=list(h.map(uno,f))
pickle.dump(r,open(V+'viejas.pkl','wb')); seen=set()
for x in r:
    if len(x)<5: print('MAL',x); continue
    n,k,t,la,lo,tx=x; m=(la>38.3)&(la<39.1)&(lo>.55)&(lo<1.4); tipo=re.match(r'drifter_([a-z]+)|(idrifter)',n).group(0)
    if m.sum()>20: print(n[:34],k,datetime(1970,1,1)+timedelta(seconds=t[0]),'en radar h %.0f'%(np.diff(t)[m[1:]].clip(0,7200).sum()/3600))
    if tipo not in seen: seen.add(tipo); print('  >>',tipo,[z[:260] for z in tx[:3]])
