import os; DATOS=os.path.join(os.environ['DERIVA_VALIDACION'],'')
import sys,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from estilo import *; from datetime import timedelta
import warnings; warnings.filterwarnings('ignore')
V=DATOS; A,O,Q,G='#257de0','#f47230','#00b894','#52514e'
r=pickle.load(open(V+'res.pkl','rb')); ra=pickle.load(open(V+'res_antes.pkl','rb')); HH=(6,12,24,48); sel=lambda h,k:np.array([o[k] for x in r for o in x[3] if o['h']==h],float)
if 'a' in sys.argv[1]:
    fig,(a,b)=plt.subplots(1,2,figsize=(13,5.2),gridspec_kw=dict(wspace=.22,left=.055,right=.985,top=.74,bottom=.12))
    x=np.arange(4); 
    for ax,k1,k2,n1,n2,m in ((a,'amplia','iam','Zona amplia (Monte Carlo)','Área IAMSAR, corregida',90),):
        for d,k,c in ((-.2,k1,A),(.2,k2,O)):
            v=[sel(h,k).mean()*100 for h in HH]; ax.bar(x+d,v,.38,color=c,zorder=2)
            for i,y in enumerate(v): ax.text(i+d,y+1.5,f'{y:.0f} %',ha='center',weight='bold',zorder=5,bbox=dict(fc='white',ec='none',pad=.6))
        antes=[np.mean([o['iam'] for x in ra for o in x[3] if o['h']==h])*100 for h in HH]
        for i,y in enumerate(antes): ax.plot([i+.01,i+.39],[y,y],color='#0b0b0b',lw=2,zorder=4)
        ax.plot([],[],color='#0b0b0b',lw=2,label='IAMSAR, antes')
        ax.axhline(m,color=G,lw=1.2,ls=(0,(4,3)),zorder=3); ax.text(3.62,m+1.2,'90 %: lo que promete la zona amplia',ha='right',va='bottom',fontsize=8.5,color=G,bbox=dict(fc='white',ec='none',pad=.4),zorder=4) if False else None
        ax.set_ylim(0,112); ax.set_yticks([0,25,50,75,90,100]); ax.set_yticklabels(['0','25','50','75','90','100 %']); ax.set_xticks(x); ax.set_xticklabels([f'+{h} h\n{len(sel(h,"err"))} casos' for h in HH])
        ax.set_title('¿Estaba la boya dentro?',fontsize=12,pad=34); ax.plot([],[],'s',ms=9,color=A,label=n1); ax.plot([],[],'s',ms=9,color=O,label=n2); ax.plot([],[],color=G,lw=1.2,ls=(0,(4,3)),label='90 %'); ax.legend(ncols=4,loc='lower left',bbox_to_anchor=(-.02,1),frameon=False,fontsize=8.6,columnspacing=1,handletextpad=.4)
    t=np.array((0,)+HH)
    for k,c,n in (('err',A,'Error del centro previsto'),('movio',O,'Si no se moviera')):
        md=[0]+[np.median(sel(h,k)) for h in HH]; b.plot(t,md,'o-',color=c,lw=2,ms=7,mec='white',label=n,zorder=3)
        if k=='err': b.fill_between(t,[0]+[np.percentile(sel(h,k),10) for h in HH],[0]+[np.percentile(sel(h,k),90) for h in HH],color=c,alpha=.13,lw=0,label='8 de cada 10 previsiones')
        for h,y in zip(HH,md[1:]): b.annotate(f'{y:.1f}'.replace('.',','),(h,y),(0,9 if k=='err' else -16),textcoords='offset points',ha='center',fontsize=9)
    b.set_xticks(t); b.set_xticklabels(['0']+[f'+{h} h' for h in HH]); b.set_ylim(0,22); b.set_yticks([0,5,10,15,20]); b.set_xlim(0,50); b.grid(axis='y',color='#e8e7e0',lw=.7); b.set_title('¿A cuántas millas del centro estaba?',fontsize=12,pad=34); b.legend(ncols=3,loc='lower left',bbox_to_anchor=(-.02,1),frameon=False,fontsize=8.6,columnspacing=1,handletextpad=.4); b.set_ylabel('millas')
    fig.text(.01,.945,'La zona acierta; el punto central, no',weight='bold',fontsize=15); fig.text(.01,.895,f'{len(r)} derivas reales de {len({x[0] for x in r})} boyas en Baleares (2018, 2023, 2026). Corriente: previsión de SOCIB de ese día. Viento: ERA5.',color=G)
    fig.savefig(V+'2_aciertos.png',dpi=140)
if 'b' in sys.argv[1]:
    from campos import B_,E0; from correr import campo
    c=[x for x in r if len(x[3])==4]; e=np.array([[o for o in x[3] if o['h']==24][0]['err'] for x in c]); fig,axs=plt.subplots(2,3,figsize=(15,10.9),gridspec_kw=dict(left=.04,right=.99,top=.87,bottom=.035,wspace=.13,hspace=.16)); orden=np.argsort(e); usados=set()
    for ax,p in zip(axs.flat,(5,25,50,75,90,98)):
        i0=int(p/100*(len(e)-1)); j=next(orden[k] for d in range(80) for k in (i0+d,i0-d) if 0<=k<len(e) and c[orden[k]][0] not in usados); n,t,lk,o,pista=c[j]; usados.add(n); o=[z for z in o if z['h']==24][0]
        b=next(b for b in B_ if b[0]==n and b[2][0]<=(t-E0).total_seconds()<=b[2][-1]); s=(t-E0).total_seconds(); m=(b[2]>=s)&(b[2]<=s+86400)
        va=np.array(o['va']+o['va'][:1]); vp=np.array(o['vp']+o['vp'][:1]); vi=np.array(o['vi']+o['vi'][:1]); la=np.r_[va[:,0],o['real'][0]]; lo=np.r_[va[:,1],o['real'][1]]; ce=(la.min()+la.max())/2,(lo.min()+lo.max())/2; R=max(np.ptp(la)/2,np.ptp(lo)/2*np.cos(np.radians(ce[0])))*1.12; w=R/np.cos(np.radians(ce[0]))
        costa(ax,ce[0]-R,ce[0]+R,ce[1]-w,ce[1]+w,400)
        cu=campo(t.replace(hour=0),'c'); y,x=np.meshgrid(np.linspace(ce[0]-R,ce[0]+R,13)[1:-1],np.linspace(ce[1]-w,ce[1]+w,13)[1:-1],indexing='ij'); u,v=cu.en(t+timedelta(hours=12),y.ravel(),x.ravel()); ax.quiver(x.ravel(),y.ravel(),u,v,color='#8fa3b5',scale=14,width=.0032,zorder=2)
        ax.fill(va[:,1],va[:,0],fc=A,alpha=.10,zorder=2); ax.plot(va[:,1],va[:,0],color=A,lw=1.6,zorder=3); ax.plot(vp[:,1],vp[:,0],color=A,lw=1.2,ls=(0,(4,2)),zorder=3); ax.plot(vi[:,1],vi[:,0],color='#6a4ce2',lw=1.8,zorder=4)
        ps=[z for z in pista if z[0].replace(tzinfo=None)<=t+timedelta(hours=24)]; ax.plot([z[2] for z in ps],[z[1] for z in ps],color=A,lw=2,zorder=4); ax.plot(b[4][m],b[3][m],color='white',lw=4.4,zorder=5); ax.plot(b[4][m],b[3][m],color=O,lw=2.4,zorder=5)
        ax.plot(lk[1],lk[0],'o',ms=8,color='#0b0b0b',mec='white',zorder=6); ax.plot(o['real'][1],o['real'][0],'o',ms=11,color=O,mec='white',mew=1.5,zorder=7)
        dentro='dentro de la zona' if o['amplia'] else 'FUERA de la zona'; ax.set_title(f"{'CARTHE' if n[0]=='c' else 'HEREON'} {n[-3:]} · {t:%d/%m/%Y} · error {o['err']:.1f} mn · {dentro}".replace('.',','),fontsize=10.5); ax.set_xticks([]); ax.set_yticks([])
        mn=5/60/np.cos(np.radians(ce[0])); X=ce[1]+w*.93; Yy=ce[0]-R*.93; ax.plot([X-mn,X],[Yy,Yy],color='#0b0b0b',lw=2,zorder=8); ax.text(X-mn/2,Yy+R*.025,'5 mn',ha='center',fontsize=8.5,zorder=8)
    from matplotlib.lines import Line2D as L; from matplotlib.patches import Patch
    fig.legend(handles=[L([],[],marker='o',ls='',color='#0b0b0b',ms=8,label='Última posición'),L([],[],color=O,lw=2.4,marker='o',ms=9,mec='white',label='Boya real, 24 h'),L([],[],color=A,lw=2,label='Deriva prevista'),Patch(fc='#e3eefb',ec=A,label='Zona amplia (90 %)'),L([],[],color=A,lw=1.2,ls=(0,(4,2)),label='Prioritaria (50 %)'),L([],[],color='#6a4ce2',lw=1.8,label='Área IAMSAR, corregida'),L([],[],marker=r'$\rightarrow$',ls='',ms=13,color='#8fa3b5',label='Corriente del fichero de SOCIB (+12 h)')],loc='upper left',bbox_to_anchor=(.032,.925),ncols=7,frameon=False,fontsize=9.5,columnspacing=1.4)
    fig.text(.04,.965,'Lo previsto y lo que pasó, a +24 h',weight='bold',fontsize=16); fig.text(.04,.94,'De los mejores aciertos a los peores fallos, elegidos por su error y no a dedo.',color=G)
    fig.savefig(V+'3_casos.png',dpi=130)
