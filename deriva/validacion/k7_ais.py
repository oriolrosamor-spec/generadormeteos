"""¿Encuentra el cruce con AIS al barco bueno? Cada boya de 2026 se calcula hacia atrás con la mezcla de corrientes, como en la app.
Un barco inventado pasa por donde estaba de verdad la boya hace h horas, escondido entre tráfico inventado: ¿en qué puesto sale?
Las boyas y el mar son reales; los barcos, no. `k7_ais.py I N` calcula una de cada N desde la I; `k7_ais.py tabla`, el resumen."""
import zlib; import k6_atras_mezcla as k6; from k6_atras_mezcla import *; from deriva import ais; from deriva.geo import a_geo,a_plano
LLEVA=(6,12,24,48,72,96,120); TRAFICO=(20,60)
def recto(g,h,la,lo,fin,kt):
    s=np.arange(max(h-8,0),min(h+8,fin),1/12)[::-1]; r=g.uniform(0,2*np.pi); return s,*a_geo((h-s)*kt*np.sin(r),(h-s)*kt*np.cos(r),la,lo)
def corre(c):
    n,t,ps=c; hs=HS[:len(ps)-1]; o=[]
    try:
        ini=t; a,z=(t-timedelta(hours=hs[-1]+1)).replace(minute=0),t+timedelta(hours=2); H=int((t-a)/timedelta(hours=1))+1; s,m=corriente(t,H),k6.medsea(a,z)
        if s is None or m is None: return n,t,'sin corriente'
        r=calcular(Caso(*map(float,ps[0]),t.replace(tzinfo=timezone.utc),('boya de deriva',),viento(t,H),Conjunto((s,m,smoc(a,z)),(1.,1.,1.)),ajustes=Ajustes(horizontes_h=hs,particulas=1000,hacia_atras=True))).nube
        g=np.random.default_rng([zlib.crc32(str(n).encode()),int(t.timestamp())]); k=np.arange(0,len(r.lat),max(len(r.lat)//400,1))[:400]; la,lo=r.lat[k].T,r.lon[k].T; base=(t-datetime(1970,1,1)).total_seconds(); a0,o0=map(float,ps[0]); L=60.
        for h,p in zip(hs,ps[1:]):
            for nt in TRAFICO*3:
                bs=[]
                for i in range(nt+1):
                    if i==0: q=tuple(map(float,p)); hh=float(h)
                    else: hh=float(g.uniform(0,hs[-1])); q=tuple(float(v) for v in a_geo(g.uniform(-L,L),g.uniform(-L,L),a0,o0))
                    s_,x,y=recto(g,hh,*q,hs[-1],float(g.choice([4,6,9,13,20]))); bs.append(ais.Barco(str(i),'','',base-s_*3600,x,y))
                # Con ventana: se sabe la hora con un margen de un cuarto, como dirá un forense.
                for v,(d,f) in (('todo',(0,hs[-1])),('ventana',(h*.75,min(h*1.25,hs[-1])))):
                    l=ais.cruzar(bs,t,r.s,la,lo,d,f); w=[e['id'] for e in l]; o.append((h,nt,v,w.index('0')+1 if '0' in w else 0,len(l)))
        return n,t,o
    except Exception as e: return n,t,repr(e)[:200]
def tabla():
    R=[x for f in glob.glob(V+'ais_*.pkl') for x in pickle.load(open(f,'rb'))]; mal=[x[2] for x in R if isinstance(x[2],str)]; R=[x for x in R if not isinstance(x[2],str)]
    print('tres tráficos por caso;',len(R),'boyas-fecha,',len({x[0] for x in R}),'boyas,',len({x[1] for x in R}),'fechas; sin calcular',len(mal),set(mal))
    for nt in TRAFICO:
        for v in ('todo','ventana'):
            for h in LLEVA:
                y=np.array([f[3:] for x in R for f in x[2] if f[:3]==(h,nt,v)])
                if len(y): p=y[:,0]; print(f"{nt:3} barcos {v:8}{h:4} h n={len(y):3} primero {np.mean(p==1):.0%} entre 3 {np.mean((p>0)&(p<=3)):.0%} entre 5 {np.mean((p>0)&(p<=5)):.0%} sale {np.mean(p>0):.0%} | en lista {np.median(y[:,1]):.0f}")
if __name__=='__main__':
    if sys.argv[1]=='tabla': tabla(); sys.exit()
    M=dict(np.load(V+'medsea.npz')); M.pop('M',None); k6.M=M; i,n=int(sys.argv[1]),int(sys.argv[2]); cs=[c for c in casos() if c[1].year==2026][i::n]; r=[]; t0=time.time()
    with Pool(3,maxtasksperchild=6) as p:
        for x in p.imap_unordered(corre,cs): r.append(x); pickle.dump(r,open(V+f'ais_{i}_{n}.pkl','wb'))
    print('hecho',len(r),round(time.time()-t0),'s')
