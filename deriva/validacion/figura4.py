import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,glob; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *; from contraste_f import bil
V=DATOS; G='#52514e'
z=np.load(V+'contraste.npz'); R,C,W,H,S,T=[z[k] for k in 'RCWHST']; F=np.load(V+'forz.npy'); Y=np.full(len(R),np.nan+0j)
for f in glob.glob(V+'h_2*.npz'):
    q=np.load(f); d0=np.datetime64(f'{f[-12:-8]}-{f[-8:-6]}-{f[-6:-4]}').astype('datetime64[s]').astype(float)+21600
    for i in np.flatnonzero(F[:,8]==d0):
        t=q['t']; k=np.searchsorted(t,T[i])
        if 0<k<len(t): g=(T[i]-t[k-1])/(t[k]-t[k-1]); Y[i]=(1-g)*bil(q['la'],q['lo'],q['z'][k-1],F[i,9],F[i,10])+g*bil(q['la'],q['lo'],q['z'][k],F[i,9],F[i,10])
dia=F[:,8]; rng=np.random.default_rng(1)
def e(c,m):
    x=abs(R-c); u=np.unique(dia[m]); g=[x[m&(dia==a)] for a in u]; b=[np.median(np.concatenate([g[i] for i in rng.integers(len(g),size=len(g))])) for _ in range(500)]
    co=lambda a,b:np.corrcoef(np.r_[a.real,a.imag],np.r_[b.real,b.imag])[0,1]; return np.median(x[m]),*np.percentile(b,(2.5,97.5)),co(R[m],c[m]) if abs(c[m]).max()>0 else np.nan,m.sum(),len(u)
fin=np.isfinite; gr=[('Zona del radar de Ibiza',fin(H),[('Radar HF de Ibiza',H),('SOCIB WMOP',C),('Sin corriente',0*C)]),('Primavera de 2026',fin(S),[('Media SOCIB + SMOC',(S+C)/2),('SMOC (Copernicus)',S),('SOCIB WMOP',C),('Sin corriente',0*C)]),('Fechas con HYCOM (2023 y 2026)',fin(Y),[('HYCOM (US Navy)',Y),('SOCIB WMOP',C),('Media SOCIB + HYCOM',(Y+C)/2),('Sin corriente',0*C)])]
fig,axs=plt.subplots(1,3,figsize=(15,4.3),gridspec_kw=dict(left=.115,right=.985,top=.72,bottom=.13,wspace=.52))
for ax,(t,m,fs) in zip(axs,gr):
    print(t,m.sum()); v=sorted([(n,*e(c,m)) for n,c in fs],key=lambda q:q[1]); [print('  ',*[x if isinstance(x,str) else round(float(x),2) for x in q]) for q in v]
    for i,(n,a,lo,hi,co,k,u) in enumerate(v):
        ax.barh(i,a,.62,color={'R':'#00b894','M':'#00b894'}.get('R' if n[0]=='R' else '', '#b9b8b0' if n[:3]=='Sin' else '#257de0'),zorder=2); ax.plot([lo,hi],[i,i],color='#0b0b0b',lw=1.1,zorder=3); ax.text(max(a,hi)+.012,i,f'{a:.2f} kt'.replace('.',','),va='center',weight='bold')
    ax.set_yticks(range(len(v))); ax.set_yticklabels([q[0] for q in v]); ax.invert_yaxis(); ax.set_xlim(0,.55); ax.set_xticks([0,.2,.4]); ax.set_xticklabels(['0','0,2','0,4 kt']); ax.set_title(f'{t}\n',fontsize=11.5); ax.text(0,1.03,f'{m.sum()} medidas en {len(np.unique(dia[m]))} fechas',transform=ax.transAxes,fontsize=9,color=G); ax.tick_params(length=0)
fig.text(.01,.93,'Medir la corriente gana a predecirla',weight='bold',fontsize=15); fig.text(.01,.865,'Error mediano frente a lo que hizo la boya en el mismo sitio, en tramos de 3 h. Menos es mejor. La raya negra es el margen del 95 %.',color=G)
fig.savefig(V+'4_modelos.png',dpi=140)
