"""Abanico de previsiones contra lo medido: cada pasada de 00 UTC con sus 72 h, en medias de 3 h. Corriente: SOCIB y radar de Ibiza. Viento: AROME y boya del Canal de Ibiza.
Deja abanico.pkl."""
from .calculo import *
def tres(x): return media(x[...,None],np.isfinite(x[...,None]),3,2)[...,0]
def corriente3(la=38.69,lo=.95):
    """En un solo punto, el centro de la zona del radar: la media de muchos puntos compensa errores y daría un acierto que ningún objeto a la deriva nota."""
    rla,rlo,rz,_,_=medido_radar(); i,j=abs(rla-la).argmin(),abs(rlo-lo).argmin(); R=rz[:,i,j]
    F=leer('socib.pkl'); return np.stack([puntos(F[q],q,rla[i:i+1],rlo[j:j+1])[:,0] if q in F else np.full(72,np.nan+0j) for q in DIAS]),R[:(ND+2)*24]
def viento3():
    P,O=leer('viento.pkl')['arome'],medido_boyas((ND+2)*24)['canaldeibiza'][0]; x=np.full((ND,72),np.nan+0j)
    for d,q in enumerate(DIAS):
        if q in P: v=np.asarray(P[q]['canaldeibiza'])[:72]; x[d,:len(v)]=v
    return x,O
def resumen(P,O,u):
    """Medias de 3 h, acierto por semanas de la propia serie, semana mejor y peor, y cuánto dice la apertura del abanico sobre el error."""
    p,o=tres(P),tres(O[None])[0]; v=np.array([o[d*8:d*8+24] if d*8+24<=len(o) else np.full(24,np.nan) for d in range(ND)]); e=abs(p-v); ac=[];hay=[]
    for s in range(NS): y=e[SEM==s][:,:8]; g=np.isfinite(y); hay.append(g.mean()); ac.append(100*(y[g]<=u).mean() if g.any() else np.nan)
    c=[s for s in range(NS) if hay[s]>=.8] or [s for s in range(NS) if hay[s]>=.5]
    if not c: return None
    mejor,peor=max(c,key=lambda s:ac[s]),min(c,key=lambda s:ac[s])
    ap=np.full((ND,8),np.nan); ap[1:]=abs(p[:-1,8:16]-p[1:,:8]); g=np.isfinite(ap)&np.isfinite(e[:,:8]); a,b=ap[g],e[:,:8][g]; q=np.percentile(a,[33.3,66.7]); dia=np.repeat(np.arange(ND),8).reshape(ND,8)[g]
    r=np.random.default_rng(0); ds=np.unique(dia); f=lambda a,b:np.corrcoef(a,b)[0,1]; bs=[f(a[k],b[k]) for _ in range(1000) for k in [np.concatenate([np.flatnonzero(dia==x) for x in r.choice(ds,len(ds))])]]
    return dict(p=p,o=o,ac=np.array(ac),hay=np.array(hay),mejor=mejor,peor=peor,tercios=[float(np.median(b[w])) for w in (a<=q[0],(a>q[0])&(a<=q[1]),a>q[1])],limites=q,n=len(a),corr=(f(a,b),*np.percentile(bs,[2.5,97.5])))
def todo():
    r=dict(corriente=resumen(*corriente3(),.3))
    try: r['viento']=resumen(*viento3(),5)
    except KeyError: r['viento']=None   # sin esa boya en el período
    return dejar('abanico.pkl',r)
