import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import re,requests,json,collections
from concurrent.futures import ThreadPoolExecutor
T='https://thredds.socib.es/thredds/catalog/drifter/surface_drifter/'; s=requests.Session()
def cat(p):
    try: t=s.get(T+p+'catalog.xml',timeout=20).text
    except Exception as e: return [],[]
    return re.findall(r'xlink:href="([^"]+)catalog.xml"',t), re.findall(r'urlPath="([^"]+)"',t)
with ThreadPoolExecutor(12) as h:
    raiz,_=cat(''); print(len(raiz),raiz[:4],raiz[-60:])
    n2=[a+b for a,(d,_) in zip(raiz,h.map(cat,raiz)) for b in d]; print(len(n2),collections.Counter(x.split('/')[1] for x in n2))
    l1=[x for x in n2 if '/L1' in x] or n2
    n3=[]; fich=[]
    for a,(d,f) in zip(l1,h.map(cat,l1)): n3+=[a+b for b in d]; fich+=f
    for a,(d,f) in zip(n3,h.map(cat,n3)): fich+=f
fich=sorted(set(fich)); print(len(fich)); json.dump(fich,open(DATOS+'fich.json','w'))
print(collections.Counter(re.search(r'(20\d\d)-?\d\d',f.split('/')[-1]).group(1) if re.search(r'(20\d\d)-?\d\d',f.split('/')[-1]) else '?' for f in fich)); print(*fich[-25:],sep='\n')
