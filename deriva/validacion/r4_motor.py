"""Las mismas derivas, con las clases del motor."""
import sys; sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parents[2]),str(__import__('pathlib').Path(__file__).resolve().parent)]
from r3_ensayo import *; from deriva import datos as D
H=sorted(RT)
def uno2(a):
    d,t0,L=a; m=serie(d); o=[]; dt=lambda s:E0+timedelta(seconds=float(s)); h0=int(t0//3600)
    T=[dt(s) for s in m[2]]; C=D.Campo('w',dt(t0),tuple(T),m[0],m[1],np.nan_to_num(m[3].real),np.nan_to_num(m[3].imag))
    def rad(fin):
        hh=[h for h in range(h0-36,fin+1) if h in RT]; return D.Radar('r',[dt(h*3600) for h in hh],gla,glo,np.array([RT[h] for h in hh]))
    try: F={'prev':D.ConRadar(C,rad(h0)),'med':D.ConRadar(C,rad(h0+24)),'modelo':C}
    except (IndexError,ValueError): return o
    for n,ps in L:
        e={}
        for k,f in F.items():
            p,q=ps[0]; r=[]
            try:
                for i in range(48):
                    s=t0+i*1800; u,v=(float(x[0]) for x in f.en(dt(s),p,q)); u,v=(float(x[0]) for x in f.en(dt(s+900),p+v/240,q+u/240/np.cos(np.radians(p))))
                    p,q=p+v/120,q+u/120/np.cos(np.radians(p))
                    if i+1 in (12,24,48): x=ps[(12,24,48).index(i+1)+1]; r.append(np.hypot((x[0]-p)*60,(x[1]-q)*47))
            except D.SinDatos: r+= [np.nan]*(3-len(r))
            e[k]=r
        o.append((d.year,t0,n,e))
    return o
if __name__=='__main__':
    B=boyas(); A=[]
    for k in W:
        d=datetime.strptime(k,'%Y%m%d')
        for h in (6,12,18,24):
            t0=sec(d)+h*3600; L=[]
            for b in B:
                ps=[pos(b,t0+x*3600) for x in (0,6,12,24)]
                if None in ps or not(38.35<ps[0][0]<39.05 and .6<ps[0][1]<1.35) or ((b[4]>=t0)&(b[4]<=t0+86400)).any(): continue
                r=[bil(gla,glo,RT[q],*ps[0]) if (q:=int(t0//3600)-i) in RT else np.nan for i in range(24)]
                if np.isfinite(r).sum()>=12: L.append((b[0],ps))
            if L: A.append((d,t0,L))
    with Pool(4) as p: r=sum(p.map(uno2,A,chunksize=1),[])
    pickle.dump(r,open(V+'motor_radar.pkl','wb'))
    for y in ((2018,2023,2026),(2014,)):
        g=[x[3] for x in r if x[0] in y]; print(y,len(g))
        for k in g[0]: a=np.array([x[k] for x in g]); print('  ',k,np.round(np.nanmedian(a,0),2),np.round(np.nanmean(a,0),2),int(np.isfinite(a[:,2]).sum()))
