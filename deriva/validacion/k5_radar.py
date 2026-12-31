"""Backtrack de 24 h dentro de la zona del radar: el centro con y sin él. Hacia atrás, todas las horas ya están medidas."""
import sys; sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parents[2]),str(__import__('pathlib').Path(__file__).resolve().parent)]
from r3_ensayo import *; from deriva import datos as D
dt=lambda s:E0+timedelta(seconds=float(s))
def uno3(a):
    d,t0,L=a; m=serie(d); o=[]; h0=int(t0//3600)
    if m is None or m[2][0]>t0-24*3600 or m[2][-1]<t0: return o
    C=D.Campo('w',dt(t0),tuple(dt(s) for s in m[2]),m[0],m[1],np.nan_to_num(m[3].real),np.nan_to_num(m[3].imag)); hh=[h for h in range(h0-26,h0+2) if h in RT]
    try: F={'modelo':C,'radar':D.ConRadar(C,D.Radar('r',[dt(h*3600) for h in hh],gla,glo,np.array([RT[h] for h in hh])))}
    except (IndexError,ValueError): return o
    for n,ps in L:
        e={'quieta':[np.hypot((x[0]-ps[0][0])*60,(x[1]-ps[0][1])*47) for x in ps[1:]]}
        for k,f in F.items():
            p,q=ps[0]; r=[]
            try:
                for i in range(48):
                    s=t0-i*1800; u,v=(float(x[0]) for x in f.en(dt(s),p,q)); u,v=(float(x[0]) for x in f.en(dt(s-900),p-v/240,q-u/240/np.cos(np.radians(p)))); p,q=p-v/120,q-u/120/np.cos(np.radians(p))
                    if i+1 in (12,24,48): x=ps[(12,24,48).index(i+1)+1]; r.append(np.hypot((x[0]-p)*60,(x[1]-q)*47))
            except D.SinDatos: pass
            e[k]=r+[np.nan]*(3-len(r))
        o.append((d.year,t0,n,e))
    return o
if __name__=='__main__':
    B=boyas(); A=[]
    for k in W:
        d=datetime.strptime(k,'%Y%m%d')
        for h in (6,12,18):
            t0=sec(d)+h*3600; L=[]
            for b in B:
                ps=[pos(b,t0-x*3600) for x in (0,6,12,24)]
                if None in ps or not(38.35<ps[0][0]<39.05 and .6<ps[0][1]<1.35) or ((b[4]>=t0-86400)&(b[4]<=t0)).any(): continue
                r=[bil(gla,glo,RT[q],*ps[0]) if (q:=int(t0//3600)-i) in RT else np.nan for i in range(24)]
                if np.isfinite(r).sum()>=12: L.append((b[0],ps))
            if L: A.append((d,t0,L))
    r=sum(map(uno3,A),[]); print(len(A),'momentos')
    for y in ((2018,2023,2026),(2014,)):
        g=[x for x in r if x[0] in y]; print(y,len(g),'derivas',len({x[2] for x in g}),'boyas',len({x[1]//86400 for x in g}),'días')
        for k in ('quieta','modelo','radar'): z=np.array([x[3][k] for x in g]); print('  ',k,np.round(np.nanmedian(z,0),1),'p90',np.round(np.nanpercentile(z,90,0),1))
