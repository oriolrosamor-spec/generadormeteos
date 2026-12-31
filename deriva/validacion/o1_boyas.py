import sys,re,numpy as np,pickle
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos
from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor as T
C='https://thredds.socib.es/thredds/catalog/'; D='https://thredds.socib.es/thredds/dodsC/'; S=datos._sesion(); V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'ola','')
get=lambda u:(lambda r:r.text if r.status_code==200 else '')(S.get(u,timeout=30))
# boyas, todo 2026
bs=re.findall(r'href="(buoy_[\w-]+)/catalog\.xml"',get(C+'mooring/waves_recorder/catalog.xml')); F=[(b,u) for b in bs for y in (2025,2026) for u in re.findall(r'urlPath="([^"]+_L1_\d{4}-\d\d\.nc)"',get(C+f'mooring/waves_recorder/{b}/L1/{y}/catalog.xml'))]
def lee(f):
    b,u=f
    try:
        s=datos._ejes(D+u,'time')[0]; n=len(s); h,q=datos._opendap(D+u,(f'WAV_HEI_SIG[0:1:{n-1}]',(n,),'>f8'),(f'QC_WAV_HEI_SIG[0:1:{n-1}]',(n,),'i1')); t=S.get(D+u+'.das',timeout=30).text
        a=lambda k:float(re.search(rf'geospatial_{k}_min (\S+);',t)[1]); return b,a('lat'),a('lon'),s,h,q
    except Exception as e: return b,u,repr(e)[:80]
with T(12) as p: R=list(p.map(lee,F))
B=[r for r in R if len(r)==6]; print(len(F),'ficheros',len(B),'leidos',[r for r in R if len(r)==3][:4]); pickle.dump(B,open(V+'boyas.pkl','wb'))
for b in bs:
    x=[r for r in B if r[0]==b]
    if x: h=np.concatenate([r[4][np.isin(r[5],(1,2))] for r in x]); print(b,x[0][1:3],len(h),np.nanpercentile(h,(5,50,95)).round(2),{int(k):int(v) for k,v in zip(*np.unique(np.concatenate([r[5] for r in x]),return_counts=True))})
