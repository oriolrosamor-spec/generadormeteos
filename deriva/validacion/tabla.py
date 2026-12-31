import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import pickle,numpy as np,sys
r=pickle.load(open(DATOS+(sys.argv[1] if len(sys.argv)>1 else 'res.pkl'),'rb')); r=[x for x in r if not isinstance(x[3],str)]
print(len(r),'salidas',len({x[0] for x in r}),'boyas',len({x[1] for x in r}),'dias')
rng=np.random.default_rng(0)
for h in (6,12,24,48):
    q=[(x[1],[o for o in x[3] if o['h']==h][0]) for x in r if any(o['h']==h for o in x[3])]; d=np.array([a.timestamp() for a,_ in q]); g=lambda k:np.array([o[k] for _,o in q],float)
    ud=np.unique(d); ix=[np.concatenate([np.flatnonzero(d==u) for u in rng.choice(ud,len(ud))]) for _ in range(400)]
    ic=lambda v:'[%.0f-%.0f]'%tuple(np.percentile([v[i].mean()*100 for i in ix],(2.5,97.5)))
    e,m=g('err'),g('movio')
    print(f"+{h:2} n={len(q)} prioritaria(50) {g('prio').mean():.0%} {ic(g('prio'))} | amplia(90) {g('amplia').mean():.0%} {ic(g('amplia'))} | IAMSAR {g('iam').mean():.0%} {ic(g('iam'))} | error med {np.median(e):.1f} p90 {np.percentile(e,90):.1f} | se movio {np.median(m):.1f} p90 {np.percentile(m,90):.1f} | mejor que quieto {np.mean(e<m):.0%} | areas {np.median(g('a50')):.0f} {np.median(g('a90')):.0f} {np.median(g('ai')):.1f} varadas {g('varadas').mean():.2f}")
