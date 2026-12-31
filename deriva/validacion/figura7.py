import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *
# res_fijo.pkl: correr.py con memoria_corriente_h=0 y error_corriente_kt=0.3; mem/res.pkl: con los ajustes de ahora
G='#52514e'; a,b=(pickle.load(open(DATOS+f,'rb')) for f in ('res_fijo.pkl','mem/res.pkl')); H=(6,12,24,48); s=lambda r,k,h:np.array([o[k] for x in r for o in x[3] if o['h']==h],float)
fig,axs=plt.subplots(1,2,figsize=(13,5),gridspec_kw=dict(left=.055,right=.985,top=.7,bottom=.1,wspace=.16)); w=.36
for ax,k,f in ((axs[0],'amplia',lambda v:100*v.mean()),(axs[1],'a90',np.median)):
    for j,(r,n,c) in enumerate(((a,'Antes','#257de0'),(b,'Ahora, error con memoria','#00a383'))):
        y=[f(s(r,k,h)) for h in H]; ax.bar(np.arange(4)+(j-.5)*(w+.02),y,w,color=c,label=n); [ax.text(i+(j-.5)*(w+.02),v+(1.5 if k=='amplia' else 35),f'{v:.0f} %' if k=='amplia' else f'{v:,.0f}'.replace(',','.'),ha='center',weight='bold',bbox=dict(fc='w',ec='none',pad=.8)) for i,v in enumerate(y)]
    ax.set_xticks(range(4)); ax.set_xticklabels([f'+{h} h' for h in H]); ax.tick_params(length=0); ax.grid(axis='y',color='#e6e5de'); ax.set_axisbelow(True); ax.legend(ncols=2,frameon=False,loc='upper left',bbox_to_anchor=(-.02,1.27))
ax=axs[0]; ax.axhline(90,color='#0b0b0b',lw=1.2,ls='--'); ax.set_ylim(0,112); ax.set_yticks([0,50,90]); ax.set_yticklabels(['0','50 %','90 %']); ax.set_title('¿Estaba la boya dentro de la zona amplia? Debe ser el 90 %',fontsize=11.5)
axs[1].set_ylim(0,2550); axs[1].set_yticks([0,1000,2000]); axs[1].set_yticklabels(['0','1.000','2.000']); axs[1].set_title('Superficie que hay que buscar, en millas cuadradas',fontsize=11.5)
fig.text(.01,.945,'La zona amplia cumple mejor lo que promete, y a +48 h mide la mitad',weight='bold',fontsize=15); fig.text(.01,.89,f'{len(a)} derivas reales de {len({x[0] for x in a})} boyas en Baleares (2018, 2023 y 2026)',color=G); fig.savefig(DATOS+'7_memoria.png',dpi=140)
