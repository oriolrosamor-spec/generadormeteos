"""Error del viento medio de H horas, que es lo que mueve al objeto, y con qué error y memoria del motor se imita."""
from w2_base import *
P=pares(); HS=(1,3,6,12,24,36,48,72,96,120); sin='soller'
def medias(j,sesgo=1.0,boyas=None):
    o={H:[] for H in HS}
    for b in P:
        if b==sin or (boyas and b not in boyas): continue
        R=P[b]
        for h0 in np.unique(R[:,1].real):
            r=R[R[:,1].real==h0]; e=r[:,3+j]*sesgo-r[:,2]; h=r[:,0].real
            for H in HS:
                i=(h>0)&(h<=H)&np.isfinite(e)
                if i.sum()>=.85*H: o[H].append((h0,e[i].mean()))
    return {H:np.array(v) for H,v in o.items()}
def ef(s,T,t): return s*np.sqrt(2*(T/t)**2*(t/T-1+np.exp(-t/T)))
if __name__=='__main__':
    for j,k in enumerate(KS):
        m=medias(j); r={H:np.median(abs(m[H][:,1])) for H in HS if len(m[H])>30}; p90={H:np.percentile(abs(m[H][:,1]),90) for H in r}
        print(k,*[f'{H}h {r[H]:.1f} ({p90[H]:.1f}, n{len(m[H])})' for H in r])
        hh=np.array([H for H in r if H>=6 and H<=(48 if k!='ecmwf' else 72)]); y=np.array([r[H] for H in hh]); best=min((float(((ef(s,T,hh)/y-1)**2).sum()),s,T) for s in np.arange(2,7.1,.1) for T in (2,3,4,6,8,10,12,16,24,48,1e4)); print('   mejor sigma %.1f memoria %g h'%best[1:],'->',dict(zip(hh.tolist(),ef(best[1],best[2],hh).round(1).tolist())),'| hoy, 3 kt fijos')
    # mezclas y escala de ECMWF, ajustada en una boya y probada en las otras (archivo)
    B=base(); bs=[b for b in B if b!=sin]; q=lambda e:np.median(abs(e))
    esc=lambda b,k:np.vdot(B[b][2][k],B[b][1]).real/np.vdot(B[b][2][k],B[b][2][k]).real
    for b in bs:
        z,M=B[b][1],B[b][2]; f={k:np.mean([esc(x,k) for x in bs if x!=b]) for k in KS}
        print(N[b],{k:(round(q(M[k]-z),2),'escalado por las otras x%.2f'%f[k],round(q(f[k]*M[k]-z),2)) for k in KS},'arome+arpege',round(q((M['arome']+M['arpege'])/2-z),2),'los tres',round(q(sum(M.values())/3-z),2))
    for b in bs:
        z,M=B[b][1],B[b][2]; i=abs(M['ecmwf'])>10; print(N[b],'más de 10 kt',{k:round(abs(z[i]).mean()/abs(M[k][i]).mean(),2) for k in KS})
