import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *; from datetime import datetime,timedelta
V=DATOS
b=[x for x in pickle.load(open(V+'boyas_l.pkl','rb')) if len(x[2])>200]
fig,axs=plt.subplots(1,3,figsize=(15,5.1),constrained_layout=True)
for ax,t,años in zip(axs,('Otoño de 2018','Primavera y septiembre de 2023','Primavera de 2026'),(2018,2023,2026)):
    costa(ax,37.9,41.6,-.9,5); g=[x for x in b if (datetime(1970,1,1)+timedelta(seconds=x[2][0])).year==años]
    for n,_,T,la,lo,m in g:
        # Fuera lo que hizo a bordo de un barco o en tierra.
        k=np.array([m.size==0 or np.abs(m-x).min()>1800 for x in T]); T,la,lo=T[k],la[k],lo[k]
        h=np.flatnonzero(np.diff(T)>10800)+1
        ax.plot(np.insert(lo,h,np.nan),np.insert(la,h,np.nan),lw=.8,color='#257de0',alpha=.75,zorder=3); ax.plot(lo[0],la[0],'o',ms=6,color='#f47230',mec='white',zorder=4)
    ax.set_title(f'{t} · {len(g)} boyas'); ax.xaxis.set_major_formatter('{x:g}°'); ax.yaxis.set_major_formatter('{x:g}°')
    for s,x,y in (('Mallorca',2.98,39.6),('Menorca',4.1,39.97),('Ibiza',1.43,38.98)): ax.text(x,y,s,fontsize=8,color='#52514e',ha='center',zorder=5)
axs[0].plot([],[],'o',color='#f47230',mec='white',label='Suelta'); axs[0].plot([],[],color='#257de0',label='Recorrido real (GPS)'); axs[0].legend(loc='upper left',frameon=True,fontsize=9)
fig.suptitle('Por dónde fueron de verdad las boyas de superficie\n',x=.01,ha='left',weight='bold',fontsize=15)
fig.text(.01,.92,'Boyas CARTHE y HEREON, que siguen el agua del primer medio metro. Datos abiertos de SOCIB.',color='#52514e')
fig.savefig(V+'1_trayectorias.png',dpi=130)
