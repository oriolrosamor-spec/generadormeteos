"""Error de deriva de cada modelo frente a la deriva medida por el radar de Ibiza. Objeto sin abatimiento: solo cuenta la corriente.
Los otros métodos SAR son aproximaciones con nuestro motor, no resultados de otros programas. Deja modelos.pkl."""
import os; from .calculo import *; from .periodo import paso; from datetime import timezone; from multiprocessing import Pool
from .. import Ajustes,Caso,calcular; from ..caso import Conjunto; from ..datos import Campo; from ..geo import a_plano
PTS=[(38.69+a,.95+b) for a,b in ((0,0),(.12,.15),(.12,-.15),(-.12,.15),(-.12,-.15))]; HZ=(6,12,24,48)
_R={}
def radar():
    """Radar hora a hora, con huecos de hasta 6 h rellenados en el tiempo."""
    if 'x' not in _R:
        a,o,y,_,_=medido_radar(); y=y.copy()
        for i in range(y.shape[1]):
            for j in range(y.shape[2]):
                g=np.flatnonzero(np.isfinite(y[:,i,j]))
                if len(g)<2: continue
                h=np.arange(g[0],g[-1]+1); k=np.searchsorted(g,h,'right')-1; hueco=g[np.minimum(k+1,len(g)-1)]-g[k]; v=np.interp(h,g,y[g,i,j].real)+1j*np.interp(h,g,y[g,i,j].imag); y[h,i,j]=np.where(hueco<=7,v,np.nan)
        _R['x']=(a,o,y)
    return _R['x']
def mide(h,la,lo):
    """Corriente medida, en nudos, o None."""
    a,o,y=radar(); i,j=np.searchsorted(a,la)-1,np.searchsorted(o,lo)-1; k=int(h)
    if not(0<=i<len(a)-1 and 0<=j<len(o)-1 and k+1<len(y)): return None
    f,c,g=(la-a[i])/(a[i+1]-a[i]),(lo-o[j])/(o[j+1]-o[j]),h-k; w=np.array([[(1-f)*(1-c),(1-f)*c],[f*(1-c),f*c]]); r=0
    for q,p in ((k,1-g),(k+1,g)):
        v=y[q,i:i+2,j:j+2]; ok=np.isfinite(v); s=(w*ok).sum()
        if s<.5: return None
        r+=p*(np.where(ok,v,0)*w).sum()/s
    return r
def deriva_real(h0,la,lo):
    o={}; p=.25
    for k in range(int(48/p)):
        u=mide(h0+k*p,la,lo)
        if u is None: break
        m=mide(h0+k*p+p/2,la+u.imag*p/120,lo+u.real*p/120/np.cos(np.radians(la)))
        if m is None: break
        la,lo=la+m.imag*p/60,lo+m.real*p/60/np.cos(np.radians(la))
        if (k+1)*p in HZ: o[int((k+1)*p)]=(la,lo)
    return o
def campo(n,x,d):
    """Con el hueco de tierra rellenado por el vecino: las salidas son de mar abierto."""
    t,a,o,z=x; z=np.array(z); q=[i for i,k in enumerate(t) if d-3*H<=k<=d+54*H]; z=z[q]; m=np.nanmean(z,(1,2),keepdims=True); z=np.where(np.isfinite(z),z,m); return Campo(n,d,tuple(t[i] for i in q),np.asarray(a,float),np.asarray(o,float),z.real.astype(float),z.imag.astype(float))
def minimo(i):
    """IAMSAR con el error mínimo de 0,3 kt por hora que aplica GARBÍ, en las mismas salidas de `dia`."""
    d=DIAS[i]; r=[]
    for la,lo in PTS:
        v={h:e for _,p,h,n,e,*_ in dia(i) if p==(la,lo) and n=='IAMSAR teórico'}
        if not v: continue
        x=campo('SOCIB',_R['f']['SOCIB'][d],d); real=deriva_real(i*24,la,lo)
        for h in calcular(Caso(la,lo,d.replace(tzinfo=timezone.utc),'boya de deriva',None,x,ajustes=Ajustes(horizontes_h=tuple(v),costa=False,metodos=('iamsar',)))).horizontes: z=next(iter(h.iamsar.values()))['zona']; k=(bool(np.ravel(z.contiene(*map(np.atleast_1d,real[h.horas])))[0]),z.area_mn2); r.append((i,(la,lo),h.horas,'IAMSAR, mínimo 0,3 kt/h',float(np.hypot(*a_plano(*real[h.horas],z.lat,z.lon))),*k,*k))
    return r
def llega(x,d):
    """Horas seguidas que cubre una fuente desde la hora d, sin huecos de más de 6 h."""
    t=[k for k in x[0] if d-3*H<=k<=d+54*H]
    if not t or t[0]>d: return -1
    for a,b in zip(t,t[1:]):
        if b-a>6*H: return (a-d)/H
    return (t[-1]-d)/H
def dia(i):
    try: return leer(f'deriva_{i}.pkl')
    except FileNotFoundError: r=un_dia(i); return dejar(f'deriva_{i}.pkl',r) if r else r   # un día sin nada se repite: puede que el dato llegue después
def un_dia(i):
    d=DIAS[i]; F=_R['f']; r=[]
    if any(d not in F[n] for n in ('SOCIB','SMOC')): return r
    C={n:campo(n,F[n][d],d) for n in ('SOCIB','SMOC')}; tope=min(llega(F['SOCIB'][d],d),llega(F['SMOC'][d],d),llega(F['HYCOM'],d))
    if tope<24: return r
    C['HYCOM']=campo('HYCOM',F['HYCOM'],d)
    for la,lo in PTS:
        v=deriva_real(i*24,la,lo); hz=tuple(h for h in HZ if h in v and h<=tope)
        if 24 not in hz: continue
        def corre(c,**k): return {h.horas:h for h in calcular(Caso(la,lo,d.replace(tzinfo=timezone.utc),'boya de deriva',None,c,ajustes=Ajustes(horizontes_h=hz,costa=False,**k))).horizontes}
        R={'IAMSAR teórico':corre(C['SOCIB'],metodos=('iamsar',),minimo_deriva_kt=0),'Otros métodos SAR (aprox.)':corre(C['SOCIB'],metodos=('iamsar',),formula_error='suma'),
           'SAROPS (aprox.)':corre(C['HYCOM'],metodos=('montecarlo',)),'GARBÍ':corre(Conjunto((C['SOCIB'],C['SMOC']),(1,1)),metodos=('montecarlo',))}
        for h in hz:
            real=v[h]; r.append((i,(la,lo),h,'Sin deriva',float(np.hypot(*a_plano(*real,la,lo))),None,None,None,None))
            for n,s in R.items():
                s=s[h]; zs=[next(iter(s.iamsar.values()))['zona']]*2 if s.iamsar else [s.prioritaria,s.amplia]; e=float(np.hypot(*a_plano(*real,zs[0].lat,zs[0].lon))); k=[(bool(np.ravel(z.contiene(*map(np.atleast_1d,real)))[0]),z.area_mn2) for z in zs]; r.append((i,(la,lo),h,n,e,*k[0],*k[1]))
    return r
def prepara():
    if 'f' not in _R: _R['f']={'SOCIB':leer('socib.pkl'),'SMOC':leer('smoc.pkl'),'HYCOM':leer('hycom.pkl')}; radar()
def los_dos(i): prepara(); return dia(i),minimo(i)
def calidad():
    """Acierto diario de cada fuente, como en el informe, también para HYCOM."""
    prepara(); rla,rlo,rz,_,_=medido_radar(); i,j=(q.ravel() for q in np.meshgrid(range(0,len(rla),3),range(0,len(rlo),3),indexing='ij')); k=np.isfinite(rz[:ND*24,i,j]).mean(0)>.5; i,j=i[k],j[k]; R=rz[:,i,j]
    O=np.stack([R[d*24:d*24+24] for d in range(ND)]); F=_R['f']; M={n:np.stack([puntos(F[n] if n=='HYCOM' else F[n][d],d,rla[i],rlo[j],24) if n=='HYCOM' or d in F[n] else np.full((24,len(i)),np.nan+0j) for d in DIAS]) for n in F}; M['SOCIB y SMOC']=(M['SOCIB']+M['SMOC'])/2
    ok=np.isfinite(O); o=media(O,ok,3,2); E={n:abs(media(x,ok,3,2)-o) for n,x in M.items()}; return {n:np.array([100*np.mean(y[np.isfinite(y)]<=.3) if np.isfinite(y).sum()>=100 else np.nan for y in x]) for n,x in E.items()}
def todo():
    a,b=[],[]
    with Pool(min(4,os.cpu_count() or 1)) as p:
        for k,(x,y) in enumerate(p.imap(los_dos,range(ND)),1):
            a+=x; b+=y
            if k%5==0 or k==ND: paso(f'Derivas: {k} de {ND} días')
    if len({r[0] for r in a})<10: return dejar('modelos.pkl',None)   # con menos días no se compara nada
    return dejar('modelos.pkl',dict(filas=a+b,calidad=calidad()))
