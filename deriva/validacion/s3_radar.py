import sys; sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parents[2]),str(__import__('pathlib').Path(__file__).resolve().parent)]
from r3_ensayo import *; from deriva import datos as D
def uno3(a):
    d,t0,L=a; m=serie(d); o=[]; dt=lambda s:E0+timedelta(seconds=float(s)); h0=int(t0//3600)
    C=D.Campo('w',dt(t0),tuple(dt(s) for s in m[2]),m[0],m[1],np.nan_to_num(m[3].real),np.nan_to_num(m[3].imag)); hh=[h for h in range(h0-36,h0+1) if h in RT]
    try: X=D.ConRadar(C,D.Radar('r',[dt(h*3600) for h in hh],gla,glo,np.array([RT[h] for h in hh])))
    except (IndexError,ValueError): return o
    val=lambda f,s,p:complex(*(float(q[0]) for q in f.en(dt(s),*p)))
    B={b[0]:b for b in boyas_}
    for n,ps in L:
        v=[abs(RTp-val(C,h*3600,ps[0])) for h in hh if h>h0-24 and C.cubre(dt(h*3600)) and np.isfinite(RTp:=bil(gla,glo,RT[h],*ps[0]))]
        if len(v)<12: continue
        e=[]
        for k in range(0,24,3):
            s=t0+k*3600; p,q=pos(B[n],s),pos(B[n],s+10800); c=pos(B[n],s+5400)
            if None in (p,q,c): continue
            r=complex((q[1]-p[1])*60*np.cos(np.radians(c[0])),(q[0]-p[0])*60)/3
            try: e.append((abs(r-val(C,s+5400,c)),abs(r-val(X,s+5400,c)),abs(r),abs(val(C,s+5400,c))))
            except D.SinDatos: pass
        if len(e)>=6: o.append((d.year,int(t0//86400),np.mean(v),*(np.mean(np.array(e)[:,:2]<=.3,0)),np.mean(np.array(e)[:,2]<=.3),np.mean(np.array(e)[:,3])))
    return o
boyas_=boyas()
if __name__=='__main__':
    A=[]
    for k in W:
        d=datetime.strptime(k,'%Y%m%d')
        for h in (6,12,18,24):
            t0=sec(d)+h*3600; L=[]
            for b in boyas_:
                ps=[pos(b,t0+x*3600) for x in (0,6,12,24)]
                if None in ps or not(38.35<ps[0][0]<39.05 and .6<ps[0][1]<1.35) or ((b[4]>=t0)&(b[4]<=t0+86400)).any(): continue
                L.append((b[0],ps))
            if L: A.append((d,t0,L))
    with Pool(4) as p: r=np.array(sum(p.map(uno3,A,chunksize=1),[]),float)
    np.save(V+'luz_radar.npy',r)
    for n,m in (('2018-26',r[:,0]>2014),('2014',r[:,0]==2014)):
        x=r[m]; print(n,len(x),'casos',len(np.unique(x[:,1])),'dias | acierto 24 h siguientes: modelo %.0f%% con radar %.0f%% quieto %.0f%%'%tuple(100*x[:,3:6].mean(0)),'corr desvio previo->acierto modelo %+.2f, con radar %+.2f'%(np.corrcoef(x[:,2],x[:,3])[0,1],np.corrcoef(x[:,2],x[:,4])[0,1]))
        b=np.digitize(x[:,2],(.2,.3,.4)); print('  ',[(('<0.2','0.2-0.3','0.3-0.4','>0.4')[i],int((b==i).sum()),len(np.unique(x[b==i,1])),'modelo %.0f%% radar %.0f%%'%tuple(100*x[b==i,3:5].mean(0))) for i in range(4) if (b==i).any()])
