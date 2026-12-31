import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *
V=DATOS; G='#52514e'; q={(x[1],x[2]):x[3]['quieto'] for x in pickle.load(open(V+'ensayo.pkl','rb'))}; r=[(y,t,n,{**e,'quieto':q[t,n]}) for y,t,n,e in pickle.load(open(V+'motor_radar.pkl','rb'))]
S=[('modelo','Solo el modelo de SOCIB','#257de0','-'),('quieto','Si no se moviera','#f37130','-'),('prev','Con radar, previsión','#00a383','-'),('med','Con radar, horas ya medidas','#00a383','--')]
rng=np.random.default_rng(1); fig,axs=plt.subplots(1,2,figsize=(13,5),sharey=True,gridspec_kw=dict(left=.055,right=.985,top=.68,bottom=.1,wspace=.08))
for ax,(ys,t) in zip(axs,(((2018,2023,2026),'Con las que se eligió el método'),((2014,),'Comprobación con otras boyas'))):
    g=[x for x in r if x[0] in ys]; dia=np.array([x[1]//86400 for x in g]); u=np.unique(dia); print(t,len(g))
    A={k:np.array([x[3][k] for x in g]) for k,*_ in S}
    for k,n,c,l in S:
        m=np.r_[0,np.median(A[k],0)]; ax.plot([0,6,12,24],m,l,color=c,lw=2.4,marker='o',ms=7,mec='w',mew=1.5,label=n); ax.text(24.5,m[-1]+(.16 if k=='quieto' else -.16 if k=='prev' else 0),f'{m[-1]:.1f}'.replace('.',','),va='center',weight='bold')
        b=[np.median((A[k]-A['modelo'])[i],0) for i in (np.concatenate([np.flatnonzero(dia==d) for d in rng.choice(u,len(u))]) for _ in range(800))]
        dif=lambda o:np.percentile([np.median(A[k][i,2])-np.median(A[o][i,2]) for i in (np.concatenate([np.flatnonzero(dia==d) for d in rng.choice(u,len(u))]) for _ in range(800))],(2.5,97.5)).round(2)
        print('  ',k,m.round(2),'+24 h menos modelo',dif('modelo'),'menos quieto',dif('quieto'))
    ax.set_title(f'{t}\n',fontsize=11.5); ax.text(0,1.03,f'{len(g)} derivas, {len({x[2] for x in g})} boyas, {len(u)} días, {", ".join(map(str,ys))}',transform=ax.transAxes,color=G)
    ax.set_xticks([0,6,12,24]); ax.set_xticklabels(['0','+6 h','+12 h','+24 h']); ax.set_xlim(0,26.5); ax.set_ylim(0,7.8); ax.grid(axis='y',color='#e6e5de'); ax.tick_params(length=0)
axs[0].set_ylabel('millas'); h,l=axs[0].get_legend_handles_labels(); fig.legend(h,l,ncols=4,loc='upper left',bbox_to_anchor=(.045,.86),frameon=False)
fig.text(.01,.945,'El radar de Ibiza acerca el punto central a la boya',weight='bold',fontsize=15); fig.text(.01,.88,'Error mediano del centro previsto, con salida dentro de la zona del radar. Menos es mejor.',color=G); fig.savefig(V+'5_radar.png',dpi=140)
