import sys,pickle,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos
from datetime import datetime; from concurrent.futures import ThreadPoolExecutor as T
B=pickle.load(open(__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'ola','')+'boyas.pkl','rb')); N={'portocolom':0,'canaldeibiza':1,'bahiadepalma':2}
def f(m):
    try: return [(b,u) for b,us in datos._boyas_ficheros(2026,m).items() for u in us if b in N]
    except Exception as e: return []
F=[x for m in range(1,13) for x in f(m)]
def g(x):
    try: return x[0],datos._boya_leer(datos.BOYAS_RAIZ+x[1],datetime(2026,1,1),datetime(2027,1,1))
    except Exception as e: return x[0],None
W={k:{} for k in N}
with T(4) as p:
    for b,r in p.map(g,F):
        if r: W[b].update({int(datos._segundos(t)//3600):abs(z) for t,z in r[3].items()})
P=[]
for b,la,lo,s,h,q in B:
    k=next((n for n in N if n in b),None)
    if not k: continue
    v=np.isin(q,(1,2))&np.isfinite(h); H=np.round(s/3600).astype(int)
    for t in np.unique(H[v]):
        if int(t) in W[k]: P.append((N[k],W[k][int(t)],h[v&(H==t)].mean()))
P=np.array(P); np.save(__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'ola','')+'vo.npy',P); a=np.digitize(P[:,1],(15,25),right=True); o=np.digitize(P[:,2],(1,1.5),right=True); print(len(F),len(P)); f=np.array([1,.5,.25])
print('viento(fila) x ola(col), %'); print(np.array([[100*((a==i)&(o==j)).mean() for j in range(3)] for i in range(3)]).round(1))
print('la ola empeora el factor',100*(o>a).mean(),'% | exceso medio de barrido en esas',(f[a]/f[o])[o>a].mean()); 
for n,k in N.items(): m=P[:,0]==k; print(n,m.sum(),100*(o>a)[m].mean())
