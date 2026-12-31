import glob,pickle; from estilo import *
G='#52514e'; V=DATOS; r=[x for f in glob.glob(V+'atras_*.pkl') for x in pickle.load(open(f,'rb')) if not isinstance(x[3],str)]; r=list({(x[0],x[1]):x for x in r}.values()); H=(6,12,24,48,72,96,120); X=np.arange(7)
g=lambda k,h:np.array([o[k] for x in r for o in x[3] if o['h']==h],float); et=[f'−{h} h' for h in H]
fig,axs=plt.subplots(1,3,figsize=(16,5),gridspec_kw=dict(left=.045,right=.985,top=.68,bottom=.1,wspace=.2)); az,na,gr='#257de0','#f37130','#8a8980'
ax=axs[0]
for k,n,c,mk in (('err','Centro del backtrack',az,'o'),('movio','Suponer que no se ha movido',na,'s')): y=[np.median(g(k,h)) for h in H]; ax.plot(X,y,color=c,lw=2.4,marker=mk,ms=8,mec='w',mew=1.5,label=n); ax.text(6.15,y[-1],f'{y[-1]:.0f} mn'.replace('.',','),va='center',weight='bold')
ax.set_title('Millas de fallo (mediana)\n',fontsize=11.5); ax.set_ylim(0); ax.set_xlim(-.3,6.9)
ax=axs[1]
for k,n,c,mk,m in (('amplia','Amplia (promete 90 %)',az,'o',90),('prio','Prioritaria (promete 50 %)',na,'s',50)): y=[100*g(k,h).mean() for h in H]; ax.plot(X,y,color=c,lw=2.4,marker=mk,ms=8,mec='w',mew=1.5,label=n); ax.axhline(m,color=c,lw=1,ls='--',alpha=.7); [ax.text(i,y[i]+3,f'{y[i]:.0f} %',ha='center',weight='bold') for i in (0,2,4,6)]
ax.set_title('¿Estaba allí de verdad la boya?\n',fontsize=11.5); ax.set_ylim(0,112); ax.set_yticks([0,50,100]); ax.set_yticklabels(['0','50 %','100 %'])
ax=axs[2]; y=[np.median(g('a90',h)) for h in H]; ax.bar(X,y,.62,color=az); [ax.text(i,v+max(y)*.02,f'{v:,.0f}'.replace(',','.'),ha='center',weight='bold') for i,v in enumerate(y)]; ax.set_title('Zona amplia que sale, en mn²\n',fontsize=11.5); ax.set_ylim(0,max(y)*1.12)
for i,ax in enumerate(axs):
    ax.set_xticks(X); ax.set_xticklabels(et); ax.tick_params(length=0); ax.grid(axis='y',color='#e6e5de'); ax.set_axisbelow(True)
    if i<2: ax.legend(ncols=2,frameon=False,loc='upper left',bbox_to_anchor=(-.03,1.2),columnspacing=1,handletextpad=.4)
fig.text(.01,.93,sys.argv[1] if len(sys.argv)>1 else 'Hacia atrás',weight='bold',fontsize=16); fig.text(.01,.87,f'{len(r)} derivas reales al revés, {len({x[0] for x in r})} boyas en Baleares',color=G,fontsize=11); fig.savefig(V+'8_atras.png',dpi=140)
