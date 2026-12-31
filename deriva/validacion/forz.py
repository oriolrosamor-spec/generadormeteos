"""Velocidad real de la boya frente a la corriente y el viento de los ficheros, en su mismo sitio y hora."""
import sys,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from campos import *; from correr import campo
bo={}; [bo.setdefault(b[0],[]).append(b) for b in B_]
F=[]; mem={}
for n,t,ps in casos():
    d=t.replace(hour=0)
    if not all(os.path.exists(V+f'{q}_{d:%Y%m%d}.npz') for q in 'cv'): continue
    if d not in mem: mem={d:(campo(d,'c'),campo(d,'v'))}
    c,v=mem[d]
    for k in range(0,48,3):
        a=t+timedelta(hours=k); m=a+timedelta(hours=1.5)
        if a+timedelta(hours=3)>c.tiempos[-1]: break
        for b in bo[n]:
            p,q,r=en(b,a),en(b,a+timedelta(hours=3)),en(b,m)
            if p and q and r: break
        else: continue
        re_=((q[1]-p[1])*60*np.cos(np.radians(p[0]))/3,(q[0]-p[0])*20)
        cu=[float(x[0]) for x in c.en(m,*r)]; w=[float(x[0]) for x in v.en(m,*r)]
        F.append((d.year*100+d.month,k,*re_,*cu,*w,(t-E0).total_seconds(),r[0],r[1]))
F=np.array(F,float); np.save(V+'forz.npy',F)
R,C,W=[F[:,i]+1j*F[:,i+1] for i in (2,4,6)]; e=R-C
def fila(nom,m):
    r,c,w=R[m],C[m],W[m]; x=r-c; k=np.vdot(w,x)/np.vdot(w,w)
    ang=np.degrees(np.angle(c/r)); 
    print(f'{nom:16} n={m.sum():5} real {np.abs(r).mean():.2f} kt | fichero {np.abs(c).mean():.2f} | error medio {np.abs(x).mean():.2f} probable(50%) {np.median(np.abs(x)):.2f} | corr {np.corrcoef(np.r_[r.real,r.imag],np.r_[c.real,c.imag])[0,1]:.2f} | rumbo a <45 {np.mean(np.abs(ang)<45):.0%} | viento {np.abs(w).mean():.0f} kt | desliza {abs(k)*100:.2f}% a {-np.degrees(np.angle(k)):.0f} der | sin fichero {np.median(np.abs(r)):.2f}')
fila('todo',F[:,0]>0)
for a in np.unique(F[:,0]): fila(str(int(a)),F[:,0]==a)
for lo,hi in ((0,12),(12,24),(24,48)): fila(f'+{lo}-{hi}h',(F[:,1]>=lo)&(F[:,1]<hi))
for lo,hi in ((0,8),(8,14),(14,40)): fila(f'viento {lo}-{hi}',(np.abs(W)>=lo)&(np.abs(W)<hi))
