"""Viento de las boyas fijas y de los tres modelos en su punto: archivo de 2024 a 2026 y previsiones de los últimos 3 meses."""
import sys,os,pickle,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos as D
from datetime import datetime,timedelta; from concurrent.futures import ThreadPoolExecutor as T; from omfiles import OmFileReader
V=os.path.join(os.environ['DERIVA_VALIDACION'],'viento',''); R='https://openmeteo.s3.amazonaws.com/'; hh=lambda t:int(D._segundos(t)//3600)
# modelo: (chunk en horas, paso en horas, primer chunk, horas de las pasadas)
MOD={'arome':(D.AROME,108,1,4381,(0,12)),'arpege':(D.ARPEGE,186,1,2516,(0,12)),'ecmwf':(D.ECMWF,312,3,1519,(0,12))}
def boyas():
    F=[(b,u) for y in (2024,2025,2026) for m in range(1,13) for b,us in D._boyas_ficheros(y,m).items() for u in us]; W={}
    def g(x):
        for _ in range(3):
            try: return x[0],D._boya_leer(D.BOYAS_RAIZ+x[1],datetime(2024,1,1),datetime(2027,1,1))
            except Exception as e: k=repr(e)[:90]
        return x[0],k
    with T(6) as p:
        for b,r in p.map(g,F):
            if r is None or isinstance(r,str): print('sin leer',b,r); continue
            w=W.setdefault(b,dict(z={},pos=[])); w['z'].update({hh(t):z for t,z in r[3].items()}); w['pos'].append(r[:3])
    for b,w in W.items(): print(b,len(w['z']),'h',sorted({tuple(np.round(p,3)) for p in w['pos']})); w['lat'],w['lon'],w['alt']=np.median(np.array(w['pos']),0)
    return W
def punto(x,m,lat,lon,t=slice(None)):
    a,b=(lat-m.sur)/m.malla,(lon-m.oeste)/m.malla; i,j=int(a),int(b); f,g=a-i,b-j; n=m.columnas
    z=x[i:i+2,j:j+2,t] if len(x.shape)==3 else np.stack([x[(i+k)*n+j:(i+k)*n+j+2,t] for k in (0,1)])  # los trozos antiguos vienen en una sola fila
    return np.tensordot(np.outer([1-f,f],[1-g,g]),z,([0,1],[0,1]))
def abre(u):
    for _ in range(3):
        try: return OmFileReader.from_fsspec(D._fichero(u),u)
        except Exception as e: k=e
    return None
def archivo(a):
    k,c=a; m,n,p,_,_=MOD[k]; o=[]
    for v in 'uv':
        x=abre(f'{R}data/{m.clave}/wind_{v}_component_10m/chunk_{c}.om')
        if x is None: return k,c,None
        o.append({b:punto(x,m,w['lat'],w['lon']) for b,w in W.items()})
    return k,c,{b:(o[0][b]+1j*o[1][b])/D.KT for b in W}
def pasada(a):
    k,t=a; m=MOD[k][0]; o=[]
    for v in 'uv':
        x=abre(f'{R}data_run/{m.clave}/{t:%Y/%m/%d/%H%M}Z/wind_{v}_component_10m.om')
        if x is None: return k,t,None
        o.append({b:punto(x,m,w['lat'],w['lon']) for b,w in W.items()})
    return k,t,{b:(o[0][b]+1j*o[1][b])/D.KT for b in W}
if __name__=='__main__':
    f=V+'boyas.pkl'; W=pickle.load(open(f,'rb')) if os.path.exists(f) else boyas(); pickle.dump(W,open(f,'wb')); fin=hh(datetime.now()); A={k:{} for k in MOD}; P={k:{} for k in MOD}
    with T(24) as p:
        for k,c,r in p.map(archivo,[(k,c) for k,(m,n,s,c0,_) in MOD.items() for c in range(max(c0,hh(datetime(2024,1,1))//n),fin//n+1)]):
            if r: A[k][c]=r
        print({k:len(x) for k,x in A.items()},'trozos',flush=True); pickle.dump(A,open(V+'archivo.pkl','wb'))
        for k,t,r in p.map(pasada,[(k,datetime(2026,9,28)+timedelta(days=d,hours=h)) for k in MOD for d in range(95) for h in MOD[k][4]]):
            if r: P[k][t]=r
        print({k:len(x) for k,x in P.items()},'pasadas',{k:len(next(iter(next(iter(x.values())).values()))) for k,x in P.items()}); pickle.dump(P,open(V+'pasadas.pkl','wb'))
