"""Lo ajustado con las previsiones de octubre a diciembre de 2026, probado con el archivo de antes (de julio de 2025 a septiembre de 2026)."""
from w4_memoria import *; X=np.load(V+'casos.npy'); B=base()
# 1. error y memoria, los tres modelos juntos
r=[]; 
for j in range(3):
    m=medias(j); r+=[(H,np.median(abs(m[H][:,1]))) for H in HS if 6<=H<=48]
r=np.array(r); f=lambda r:min((float(((ef(s,T,r[:,0])/r[:,1]-1)**2).sum()),round(s,1),T) for s in np.arange(2,7.1,.1) for T in (3,4,6,8,10,12,16,24,48)); print('previsiones',f(r)); a=[]; C=[]
for b,(h,z,M,ms) in B.items():
    if b=='soller': continue
    v=(ms>='2025-07')&(ms<='2026-09'); h,z=h[v],z[v]; ix=dict(zip(h,range(len(h)))); K=np.array([M[k][v] for k in KS])
    for h0 in range(int(h[0]//24*24),int(h[-1]),24):
        for H in (6,12,24,48):
            i=[ix[x] for x in range(h0+1,h0+H+1) if x in ix]
            if len(i)<.85*H: continue
            a+=[(j,H,abs((K[j,i]-z[i]).mean())) for j in range(3)]
            if H==24:
                pre=[ix[x] for x in range(h0-6,h0+1) if x in ix]
                for j in range(3): d=[np.mean(abs(K[j,i]-K[q,i])) for q in range(3) if q!=j]; C.append((j,min(d),max(d),np.mean(abs(K[j,i]-z[i])<=5),np.median(abs(K[j,pre]-z[pre])) if len(pre)>=5 else np.nan))
a=np.array(a); r2=np.array([(H,np.median(a[(a[:,0]==j)&(a[:,1]==H),2])) for j in range(3) for H in (6,12,24,48)]); print('archivo',f(r2)); print([(int(H),round(y,1)) for H,y in r2])
for s,T in ((3,1e4),(3.5,8),(3.2,12)): print('error',s,'memoria',T,'cubre el 50 %: previsiones',{H:round(100*np.mean(np.concatenate([abs(medias(j)[H][:,1]) for j in range(3)])<=ef(s,T,H))) for H in (6,12,24,48)},'archivo',{H:round(100*(a[a[:,1]==H,2]<=ef(s,T,H)).mean()) for H in (6,12,24,48)})
C=np.array(C); co=(3,4,5,7)
for t,D,c,y in (('previsiones',X[X[:,3]==0],5,9),('previsiones +24-48',X[X[:,3]==24],5,9),('archivo',C,2,3)):
    g=np.digitize(D[:,c],co); print(t,'difiere del más distinto <3 <4 <5 <7 >7:',[(int((g==i).sum()),round(100*D[g==i,y].mean())) for i in range(5)])
p=np.r_[X[:,7],C[:,4]]; d=np.r_[X[:,5],C[:,2]]; y=np.r_[X[:,9],C[:,3]]; ok=np.isfinite(p)
print('con la boya (filas: diferencia entre modelos; columnas: fallo en la boya <3 3-5 5-7 >7)'); g=np.digitize(d,co); h=np.digitize(p,(3,5,7)); print(np.array([[round(100*y[ok&(g==i)&(h==q)].mean()) for q in range(4)] for i in range(5)])); print(np.array([[(ok&(g==i)&(h==q)).sum() for q in range(4)] for i in range(5)]))
