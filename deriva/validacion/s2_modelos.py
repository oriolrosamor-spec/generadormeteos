import sys,glob; sys.path[:0]=[str(__import__('pathlib').Path(__file__).resolve().parent),str(__import__('pathlib').Path(__file__).resolve().parents[2])]
V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'')
import numpy as np; from contraste_f import bil
z=np.load(V+'contraste.npz'); R,C,S,T=[z[k] for k in 'RCST']; F=np.load(V+'forz.npy'); yr=np.load(V+'factores.npz')['yr']; dia=F[:,8]; Y=np.full(len(R),np.nan+0j)
for f in glob.glob(V+'h_2*.npz'):
    q=np.load(f); d0=np.datetime64(f'{f[-12:-8]}-{f[-8:-6]}-{f[-6:-4]}').astype('datetime64[s]').astype(float)+21600
    for i in np.flatnonzero(dia==d0):
        t=q['t']; k=np.searchsorted(t,T[i])
        if 0<k<len(t): g=(T[i]-t[k-1])/(t[k]-t[k-1]); Y[i]=(1-g)*bil(q['la'],q['lo'],q['z'][k-1],F[i,9],F[i,10])+g*bil(q['la'],q['lo'],q['z'][k],F[i,9],F[i,10])
# caso = tramos seguidos de la misma boya y salida
caso=np.cumsum(np.r_[True,(np.diff(dia)!=0)|(np.diff(F[:,1])<0)]); print('casos',caso.max())
def tabla(n,O,M,m,corte=(.2,.3,.4)):
    m=m&np.isfinite(O)&np.isfinite(M)&np.isfinite(R); D=[];A=[];P=[];K=[]
    for c in np.unique(caso[m]):
        i=m&(caso==c)
        if i.sum()<4: continue
        D.append(abs(O-M)[i].mean()); A.append(abs(M)[i].mean()); P.append((abs(R-M)[i]<=.3).mean()); K.append(dia[i][0])
    D,A,P,K=map(np.array,(D,A,P,K)); print(f'{n}: {len(D)} casos, {len(np.unique(K))} fechas, acierto {100*P.mean():.0f}% corr desacuerdo {np.corrcoef(D,P)[0,1]:+.2f} fuerza {np.corrcoef(A,P)[0,1]:+.2f}')
    for nom,x in (('desacuerdo',D),('fuerza',A)):
        b=np.digitize(x,corte); print('   ',nom,[(('<%.1f'%corte[0],*('%.1f-%.1f'%p for p in zip(corte,corte[1:])),'>%.1f'%corte[-1])[i],int((b==i).sum()),len(np.unique(K[b==i])),f'{100*P[b==i].mean():.0f}%') for i in range(len(corte)+1) if (b==i).any()])
    return D,A,P,K
a=yr>0
tabla('2026 WMOP vs SMOC',S,C,yr==2026); tabla('2026 SMOC vs WMOP',C,S,yr==2026); tabla('2023 WMOP vs HYCOM',Y,C,yr==2023); tabla('2023 HYCOM vs WMOP',C,Y,yr==2023); tabla('2026 WMOP vs HYCOM',Y,C,yr==2026); tabla('2023 toda, solo fuerza',C,C,yr==2023)
