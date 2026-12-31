import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *
G='#52514e'; s=np.load(DATOS+'z1.npy'); r=np.load(DATOS+'z2.npy'); q=np.where(s[:,0]==2026,s[:,3],s[:,4]); ok=np.isfinite(q); s,k=s[ok],np.digitize(q[ok],(.3,.4)); H=(6,12,24,48)
fig,axs=plt.subplots(1,2,figsize=(13,5),gridspec_kw=dict(left=.055,right=.985,top=.66,bottom=.1,wspace=.16))
ax=axs[0]
for i,(n,c,mk) in enumerate((('Menos de 0,3 kt','#257de0','o'),('De 0,3 a 0,4 kt','#8a8980','s'),('Más de 0,4 kt','#f37130','^'))):
    y=[100*np.percentile(s[(k==i)&(s[:,2]==h),6],90) for h in H]; ax.plot(range(4),y,color=c,lw=2.4,marker=mk,ms=8,mec='w',mew=1.5,label=n); ax.text(3.08,y[-1]+(-3,3,0)[i],f'{y[-1]:.0f} %',va='center',weight='bold')
ax.axhline(100,color='#0b0b0b',lw=1.2,ls='--'); ax.text(3.45,102,'zona con error fijo',ha='right',va='bottom',fontsize=9,color=G); ax.set_xticks(range(4)); ax.set_xticklabels([f'+{h} h' for h in H]); ax.set_xlim(-.2,3.5); ax.set_ylim(0,155); ax.set_yticks([0,50,100,150]); ax.set_yticklabels(['0','50 %','100 %','150 %'])
ax.set_title('Lado que necesita la zona amplia para contener 9 de cada 10\n',fontsize=11.5); ax.text(0,1.03,f'{(s[:,2]==6).sum()} derivas de 2023 y 2026, según lo que difieren los modelos',transform=ax.transAxes,color=G); ax.legend(ncols=3,frameon=False,loc='upper left',bbox_to_anchor=(-.02,1.33))
ax=axs[1]; w=.36
for j,(n,c,o) in enumerate((('Solo el modelo','#257de0',5),('Con radar','#00a383',17))):
    y=[100*(r[:,o+4*i]<=1).mean() for i in range(3)]; ax.bar(np.arange(3)+(j-.5)*(w+.02),y,w,color=c,label=n); [ax.text(i+(j-.5)*(w+.02),v+1.5,f'{v:.0f} %',ha='center',weight='bold') for i,v in enumerate(y)]
ax.set_xticks(range(3)); ax.set_xticklabels(['+6 h','+12 h','+24 h']); ax.set_ylim(0,112); ax.set_yticks([0,50,100]); ax.set_yticklabels(['0','50 %','100 %']); ax.set_title('¿Estaba la boya dentro del área IAMSAR?\n',fontsize=11.5); ax.text(0,1.03,f'{len(r)} derivas, {len(np.unique(r[:,1]))} días. La misma superficie en los dos casos',transform=ax.transAxes,color=G); ax.legend(ncols=2,frameon=False,loc='upper left',bbox_to_anchor=(-.02,1.33))
for ax in axs: ax.tick_params(length=0); ax.grid(axis='y',color='#e6e5de'); ax.set_axisbelow(True)
fig.text(.01,.945,'Con error fijo, la zona se quedaba corta al principio y sobraba al final. Con radar, acierta más',weight='bold',fontsize=15); fig.savefig(DATOS+'6_zonas.png',dpi=140)
