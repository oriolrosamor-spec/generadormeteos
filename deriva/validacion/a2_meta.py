import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import json,re,requests,collections
from concurrent.futures import ThreadPoolExecutor
s=requests.Session(); V=DATOS
f=json.load(open(V+'fich.json')); f=[x for x in f if int(x[-13:-9])>=2018]
def uno(u):
    B='https://thredds.socib.es/thredds/dodsC/'+u
    try: return u,s.get(B+'.das',timeout=25).text,s.get(B+'.dds',timeout=25).text
    except Exception as e: return u,'',''
with ThreadPoolExecutor(12) as h: r=list(h.map(uno,f))
json.dump(r,open(V+'meta.json','w')); print(len(r))
at=lambda d,k:(re.findall(k+r' "([^"]*)"',d) or ['-'])[0]
n=0
for u,d,e in r:
    t=re.search(r'time = (\d+)',e)
    print(u.split('/')[-1][8:32],u[-13:-3],(t or [0,'?'])[1],at(d,'time_coverage_start')[:10],at(d,'time_coverage_end')[:10],at(d,'geospatial_lat_min')[:5],at(d,'geospatial_lat_max')[:5],at(d,'geospatial_lon_min')[:5],at(d,'geospatial_lon_max')[:5])
print(r[-1][2]); print(r[-1][1][:200])
for k in ('carthe','code','svpb','hereon'):
    x=next((y for y in r if k in y[0]),None)
    if x: print('=====',k); print('\n'.join(l for l in x[1].split('\n') if re.search('drogue|depth|instrument|title|summary|abstract|QC|project|citation|licen',l,re.I))[:1800])
