"""El backtrack como lo hace hoy la app, con SOCIB, MEDSEA y SMOC combinados, frente a SOCIB solo, en las boyas de 2026.
Y las mismas boyas hacia delante, para saber cuánto se pierde al ir al revés. De MEDSEA y SMOC se usa la serie final, ya corregida.
`k6_atras_mezcla.py bajar` trae SMOC; `k6_atras_mezcla.py I N` calcula una de cada N desde la I; `k6_atras_mezcla.py tabla`, el resumen."""
import glob; from k3_atras import *; from deriva.caso import Conjunto
CAJA=(1399,1465,2145,2224); INI,FIN=datetime(2026,4,11),datetime(2026,7,1)
def bajar():
    for k in range((FIN-INI).days):
        d=INI+timedelta(days=k); f=V+f'smoc/{d:%Y%m%d}.npz'
        if os.path.exists(f): continue
        with ThreadPoolExecutor(24) as h: r=D._archivo(D.SMOC,D.CORRIENTE,[d+timedelta(hours=x) for x in range(24)],CAJA,h)
        np.savez(f,s=[(x[1]-E0).total_seconds() for x in r],z=np.stack([x[2] for x in r]).astype('f4'))
def smoc(a,b):
    s=[];z=[]; d=a.replace(hour=0)
    while d<=b: q=np.load(V+f'smoc/{d:%Y%m%d}.npz'); s+=list(q['s']); z.append(q['z']); d+=timedelta(days=1)
    s,k=np.unique(s,return_index=True); u,v=np.moveaxis(D._rellenar(np.concatenate(z)[k]),1,0); m=D.SMOC
    return D.Campo(m.nombre,a,tuple(E0+timedelta(seconds=float(x)) for x in s),m.sur+np.arange(*CAJA[:2])*m.malla,m.oeste+np.arange(*CAJA[2:])*m.malla,u,v)
def medsea(a,b):
    k=int((a-E0).total_seconds()//3600)-int(M['t0']); n=int((b-a).total_seconds()//3600)+1; q=M['z'][k:k+n]
    if k<0 or len(q)<n: return None
    u,v=np.moveaxis(D._rellenar(np.stack([q.real,q.imag],1).astype('f4')),1,0); return D.Campo(D.MEDSEA,a,tuple(a+timedelta(hours=x) for x in range(n)),M['la'],M['lo'],u,v)
def corre(c):
    """(boya, hora, [fila por fuente, sentido y horizonte]). Delante: de la posición de hace 48 h a la de ahora."""
    n,t,ps=c; o=[]
    try:
        for sentido in (-1,1):
            if sentido<0: hs=HS[:len(ps)-1]; ini,sale=t,ps[0]; van=ps[1:]; atras=hs[-1]; delante=0
            else:
                b=next(x for x in B_ if x[0]==n); hs=(6,12,24,48); ini=t-timedelta(hours=48); sale=tuple(map(float,ps[1+HS.index(48)])) if len(ps)>4 else None
                if sale is None: continue
                van=[en(b,ini+timedelta(hours=h)) for h in hs]; atras,delante=0,48
                if None in van: continue
            a,z=ini-timedelta(hours=atras+1),ini+timedelta(hours=delante+2); a=a.replace(minute=0); s=corriente(t,int((t-a)/timedelta(hours=1))+1); m=medsea(a,z)
            if s is None or m is None: return n,t,'sin corriente'
            w=viento(t,int((t-a)/timedelta(hours=1))+1); q=smoc(a,z)
            for nombre,co in (('SOCIB',s),('mezcla',Conjunto((s,m,q),(1.,1.,1.)))):
                r=calcular(Caso(*map(float,sale),ini.replace(tzinfo=timezone.utc),('boya de deriva',),w,co,ajustes=Ajustes(horizontes_h=hs,particulas=1000,hacia_atras=sentido<0)))
                for h,p in zip(r.horizontes,van):
                    p=tuple(map(float,p)); la,lo=np.array([p[0]]),np.array([p[1]]); I=next(iter(h.iamsar.values()))['zona']; ce=(h.amplia.lat,h.amplia.lon)
                    o.append((nombre,sentido,int(h.horas),distancia((p,ce)),distancia((tuple(map(float,sale)),p)),*(bool(x.contiene(la,lo)[0]) for x in (h.amplia,h.prioritaria,I)),h.amplia.area_mn2,h.prioritaria.area_mn2,I.area_mn2))
        return n,t,o
    except Exception as e: return n,t,repr(e)[:200]
def tabla():
    R=[x for f in glob.glob(V+'mezcla_*.pkl') for x in pickle.load(open(f,'rb'))]; mal=[x[2] for x in R if isinstance(x[2],str)]; R=[x for x in R if not isinstance(x[2],str)]
    print(len(R),'boyas-fecha,',len({x[0] for x in R}),'boyas,',len({x[1] for x in R}),'fechas; sin calcular',len(mal),set(mal)); g=np.random.default_rng(0)
    for s in (-1,1):
        for h in HS:
            for q in ('SOCIB','mezcla'):
                y=[(x[1].timestamp(),*f[3:]) for x in R for f in x[2] if f[:3]==(q,s,h)]
                if not y: continue
                y=np.array(y,float); d=np.unique(y[:,0]); ix=[np.concatenate([np.flatnonzero(y[:,0]==u) for u in g.choice(d,len(d))]) for _ in range(300)]
                ic=lambda f:'[%.1f-%.1f]'%tuple(np.percentile([f(y[i]) for i in ix],(2.5,97.5))); me=lambda z:np.median(z[:,1]); am=lambda z:z[:,3].mean()*100; ga=lambda z:np.median(z[:,1])-np.median(z[:,2])
                print(f"{'+' if s>0 else '-'}{h:3} {q:7} n={len(y)} fallo {me(y):.1f} {ic(me)} p90 {np.percentile(y[:,1],90):.1f} | quieta {np.median(y[:,2]):.1f} dif {ga(y):+.1f} {ic(ga)} gana {np.mean(y[:,1]<y[:,2]):.0%} | amplia {am(y):.0f} {ic(am)} prior {y[:,4].mean():.0%} IAMSAR {y[:,5].mean():.0%} | mn2 {np.median(y[:,6]):.0f} {np.median(y[:,7]):.0f} {np.median(y[:,8]):.0f}")
if __name__=='__main__':
    if sys.argv[1]=='bajar': os.makedirs(V+'smoc',exist_ok=True); bajar(); sys.exit(print(len(os.listdir(V+'smoc')),'dias'))
    if sys.argv[1]=='tabla': sys.exit(tabla())
    M=dict(np.load(V+'medsea.npz')); M.pop('M',None); i,n=int(sys.argv[1]),int(sys.argv[2]); cs=[c for c in casos() if c[1].year==2026][i::n]; r=[]; f=V+f'mezcla_{i}_{n}.pkl'; t0=time.time()
    with Pool(3,maxtasksperchild=6) as p:
        for x in p.imap_unordered(corre,cs):
            r.append(x)
            if len(r)%10==0: pickle.dump(r,open(f,'wb')); print(len(r),'de',len(cs),round(time.time()-t0),'s',flush=True)
    pickle.dump(r,open(f,'wb')); print('hecho',len(r),round(time.time()-t0),'s')
