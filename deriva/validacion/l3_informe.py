"""El informe de métricas en PDF, desde metricas.pkl. Uso: l3_informe.py salida.pdf"""
import sys,io,os,pickle,warnings; from estilo import *; from l2_metricas import V,DIAS,SEM,NS,ND; from datetime import datetime,timezone; from types import SimpleNamespace; from deriva.accion import NAVY,TEAL,MORADO,ROJO,_componer,_fichas,_fuentes,_ojo,_p,_titulo; from deriva.hoja_deriva import _rayada; from reportlab.platypus import Image,Spacer; warnings.simplefilter('ignore')
from matplotlib.patches import Patch
R=pickle.load(open(V+'apr/metricas.pkl','rb')); C,W=R['corriente'],R['viento']
COL={'SOCIB':'#257de0','SMOC':'#f47230','Mezcla fija':'#00a085','Mezcla que aprende':'#6a4ce2','Quieta':'#9a9a93','AROME':'#257de0','ARPEGE':'#f47230','ECMWF':'#00a085','Media de los tres':'#6a4ce2','Radar de Ibiza':'#16222b','Boyas con viento':'#16222b'}
NIV=(('Alta','70 % o más','#1a8f3c'),('Media','de 50 a 70 %','#f6d04d'),('Baja','de 30 a 50 %','#ee8434'),('Nula','menos de 30 %','#a81e1e')); GRIS='#dfe2e0'
ERR={'c':((.2,'hasta 0,2 kt'),(.3,'0,2 a 0,3'),(.5,'0,3 a 0,5'),(99,'más de 0,5')),'v':((3,'hasta 3 kt'),(5,'3 a 5'),(8,'5 a 8'),(999,'más de 8'))}
T={n:x[:,:8] for n,x in C['E'].items()}; U={n:x for n,x in W['E'].items()}  # primeras 24 h
def ac(x,u,minimo=1):
    g=np.isfinite(x); return 100*(x[g]<=u).mean() if g.sum()>=minimo else np.nan
dia=lambda E,u,minimo:{n:np.array([ac(x[d],u,minimo) for d in range(ND)]) for n,x in E.items()}
sem=lambda E,u:{n:np.array([ac(x[SEM==s],u) for s in range(NS)]) for n,x in E.items()}
DC,DV=dia(T,.3,100),dia(U,5,24); SC,SV=sem(T,.3),sem(U,5); ET=[f'{DIAS[7*s].day}/{DIAS[7*s].month}' for s in range(NS)]; X=np.arange(NS); nivel=lambda v:0 if v>=70 else 1 if v>=50 else 2 if v>=30 else 3
def saca(f,alto):
    b=io.BytesIO(); f.savefig(b,dpi=220); plt.close(f); b.seek(0); return Image(b,width=505,height=alto*505/481)
def lienzo(alto,**k): return plt.subplots(figsize=(481/72,alto/72),**k)
def eje(x,y=(0,100)):
    x.set(xticks=X,xlim=(-.3,NS+1.9),ylim=y); x.set_xticklabels(ET,fontsize=7.5); x.tick_params(labelsize=7.5,length=0); x.grid(axis='y',color='#ecebe6',lw=.8); x.set_axisbelow(True); x.spines['left'].set_visible(False); x.yaxis.set_major_formatter(lambda v,_:f'{v:.0f} %')
def rotulos(x,D,sep):
    """Nombres al final de cada línea, separados para que no se pisen."""
    o=sorted(D,key=lambda n:D[n][-1]); y=[D[n][-1] for n in o]
    for i in range(1,len(y)): y[i]=max(y[i],y[i-1]+sep)
    d=np.mean([y[i]-D[n][-1] for i,n in enumerate(o)])
    for n,v in zip(o,y): x.text(NS-.8,v-d,n,va='center',fontsize=7.5,color='#16222b',weight='bold' if n=='Mezcla que aprende' else 'normal'); x.plot(NS-1,D[n][-1],'o',color=COL[n],ms=4)
def aprendizaje():
    f,x=lienzo(205); a,b=SC['Mezcla fija'],SC['Mezcla que aprende']; x.axvspan(-.3,1.5,color='#f3f2ee',lw=0); x.text(.6,71,'Calentando',ha='center',fontsize=7.5,color='#52514e')
    x.fill_between(X,a,b,where=b>=a,interpolate=True,color='#6a4ce2',alpha=.16,lw=0); x.fill_between(X,a,b,where=b<a,interpolate=True,color='#a81e1e',alpha=.16,lw=0); x.plot(X,a,color=COL['Mezcla fija'],lw=2); x.plot(X,b,color=COL['Mezcla que aprende'],lw=2.8)
    for s in X: x.text(s,max(a[s],b[s])+2.6,(f'{b[s]-a[s]:+.0f}' if round(b[s]-a[s]) else '0'),ha='center',fontsize=8,weight='bold',color='#6a4ce2' if b[s]>=a[s] else '#a81e1e')
    eje(x,(25,75)); rotulos(x,{'Mezcla fija':a,'Mezcla que aprende':b},4); f.tight_layout(pad=.4); return saca(f,205)
def calendario(D,disp,orden,alto):
    f,x=lienzo(alto); x.set(xlim=(-1,ND+1),ylim=(len(orden)-.35,-1.6)); x.axis('off')
    for i,n in enumerate(orden):
        x.text(0,i-.47,n,fontsize=8,weight='bold',va='bottom',color='#16222b'); llega=np.array(disp[n] if n in disp else np.all([disp[k] for k in disp if k in D],0),float)
        for d,v in enumerate(D[n]):
            no=llega[d]==0; x.add_patch(plt.Rectangle((d+.07,i-.42),.86,.46,fc='white' if no else GRIS if np.isnan(v) else NIV[nivel(v)][2],ec='#8a8a84' if no else 'none',lw=.6,hatch='/////' if no else None))
    for d in range(ND):
        if DIAS[d].day in (1,8,15,22): x.text(d,-1.12,f'{DIAS[d].day}/{DIAS[d].month}',fontsize=7,color='#52514e',va='bottom'); x.plot([d,d],[-1.08,-.96],color='#c3c2b7',lw=.7)
    f.subplots_adjust(0,0,1,1); return saca(f,alto)
def cuenta(D):
    o={}
    for n,v in D.items(): k=v[np.isfinite(v)]; q=np.array([nivel(y) for y in k]); o[n]=[100*(q==i).mean() for i in range(4)],len(k)
    return o
def apiladas(filas,alto,pie=None):
    """filas: [(nombre,[4 %])]."""
    f,x=lienzo(alto); x.axis('off'); x.set(xlim=(-27,100.5),ylim=(len(filas)-.4,-.6))
    for i,(n,p) in enumerate(filas):
        x.text(-1.5,i,n,ha='right',va='center',fontsize=8,color='#16222b'); a=0; ent=redondea(p)
        for k,(w,t) in enumerate(zip(p,ent)):
            x.barh(i,max(w-.35,0),left=a,height=.66,color=NIV[k][2])
            if w>=4.5: x.text(a+w/2,i,f'{t} %',ha='center',va='center',fontsize=7.5,weight='bold',color='#16222b' if k in (1,2) else 'white')
            a+=w
    f.subplots_adjust(0,0,1,1); return saca(f,alto)
def redondea(p):
    """Enteros que suman 100."""
    b=np.floor(p).astype(int); r=int(100-b.sum()); b[np.argsort(-(np.array(p)-b))[:r]]+=1; return b
def leyenda(textos,extra=()):
    f,x=lienzo(17); x.axis('off'); h=[Patch(fc=NIV[i][2],label=t) for i,t in enumerate(textos)]+list(extra); x.legend(handles=h,ncol=len(h),loc='center left',bbox_to_anchor=(0,.5),frameon=False,fontsize=7.5,handlelength=1,handleheight=1,columnspacing=1.2,borderpad=0,borderaxespad=0); f.subplots_adjust(0,0,1,1); return saca(f,17)
def carrera():
    o=['SOCIB','SMOC','Mezcla fija','Mezcla que aprende']; f,x=lienzo(150); P=np.array([SC[n] for n in o]); r=(-P).argsort(0).argsort(0)+1
    for n,y in zip(o,r):
        x.plot(X,y,color=COL[n],lw=3,solid_capstyle='round'); x.plot(X,y,'o',color=COL[n],ms=15,mec='white',mew=1.5); [x.text(s,y[s],f'{SC[n][s]:.0f}',ha='center',va='center',fontsize=7.5,color='white' if n in ('SOCIB','Mezcla que aprende') else '#101010',weight='bold') for s in X]; x.text(NS-.6,y[-1],n,va='center',fontsize=8,weight='bold' if 'aprende' in n else 'normal')
    x.set(ylim=(4.5,.5),xlim=(-.5,NS+2.2),xticks=X,yticks=(1,2,3,4)); x.set_yticklabels(['1.º','2.º','3.º','4.º'],fontsize=8); x.set_xticklabels(ET,fontsize=7.5); x.tick_params(length=0); [s.set_visible(False) for s in x.spines.values()]; f.tight_layout(pad=.4); return saca(f,150),{n:int((y==1).sum()) for n,y in zip(o,r)}
def lineas(D,orden,y,alto,sep):
    f,x=lienzo(alto); D={n:np.asarray(D[n],float) for n in orden}
    for n in orden: x.plot(np.arange(NS)[-len(D[n]):],D[n],color=COL[n],lw=2.6 if 'aprende' in n else 2)
    eje(x,y); rotulos(x,D,sep); f.tight_layout(pad=.4); return saca(f,alto)
est=lambda S:{n:np.r_[np.nan,100-abs(np.diff(v))] for n,v in S.items() if n!='Quieta'}
dis=lambda d:{n:np.array([100*np.mean(np.array(v,float)[SEM==s]) for s in range(NS)]) for n,v in d.items()}
tot={n:ac(x,.3) for n,x in T.items()}; tov={n:ac(x,5) for n,x in U.items()}; z=lambda v:f'{v:.0f} %'; mn={n:np.nanmedian(x[:,0]) for n,x in C['E24'].items()}; co=lambda v,d=1:f'{v:.{d}f}'.replace('.',','); mil=lambda v:f'{v:,}'.replace(',','.')
_fuentes(); tx=lambda t:_p(t,8.6,11.8); pq=lambda t:_p(t,7.4,10,'#5b6273'); sub=lambda t:_p(t,8.4,12,'#16222b','Inter-Bold'); hu=lambda k=4:Spacer(1,k); oc=['SOCIB','SMOC','Mezcla fija','Mezcla que aprende']; ov=['AROME','ARPEGE','ECMWF','Media de los tres']
def err(E,c):
    o=[]
    for n,x in E.items():
        v=x[np.isfinite(x)]; b=[0,*(a for a,_ in ERR[c])]; o.append(('Suponer que no hay' if n=='Quieta' else n,[100*((v>a)&(v<=q) if a else v<=q).mean() for a,q in zip(b,b[1:])]))
    return o
def tabla(D,disp,orden):
    f=[]
    for n in orden:
        q,k=cuenta(D)[n]; l=np.array(disp[n] if n in disp else np.all([np.array(disp[m])>0 for m in disp if m in D],0),float); f.append([_p(n,8.2,None,'#16222b','Inter-Bold'),*(_p(t,8.2) for t in (z(100*np.mean(l>0)),f'{k} de {ND}',*(f'{t} %' for t in redondea(q))))])
    return f
ult=C['W'][-1]; im,g=carrera(); es,ev=est(SC),est(SV); LE=lambda:leyenda([f'{a}: {b}' for a,b,_ in NIV],[Patch(fc=GRIS,label='Sin comparar'),Patch(fc='white',ec='#8a8a84',hatch='/////',label='No llegó')]); orden=lambda e,o:', '.join(f'{n}, {np.nanmean(e[n]):.0f} %' for n in sorted(o,key=lambda n:-np.nanmean(e[n])))
p1=[_fichas(((z(tot['Mezcla fija']),'Corriente, mezcla fija','Current, fixed blend'),(z(tot['Mezcla que aprende']),'Corriente, aprendiendo','Current, learning blend'),(z(tov['AROME']),'Viento, AROME','Wind, AROME'),(z(100*np.mean([C['disp']['SOCIB'],C['disp']['SMOC']])),'Pasadas que llegaron','Current runs received'))),hu(),
 _titulo(1,'La curva de aprendizaje','Learning curve',NAVY),tx('En esta prueba, cada día se mira cuánto falló cada modelo en los 30 anteriores y se decide cuánto fiarse de él, sin ver nunca lo que vino después. El número es lo que gana o pierde, en puntos de acierto, frente a mezclar siempre a partes iguales.'),aprendizaje(),
 tx(f"Aprender acerca el centro: de {co(mn['Mezcla fija'])} a {co(mn['Mezcla que aprende'])} millas de fallo mediano tras 24 h. Lo que más aprende es a frenar: como el rumbo de los modelos falla a menudo, sale mejor fiarse menos de su fuerza. A final de diciembre usa un {100*ult[0]:.0f} % de SOCIB y un {100*ult[1]:.0f} % de SMOC. Está calculado a posteriori, no está puesto en GARBÍ."),
 _titulo(2,'De qué color fue cada medida de corriente','Current error, every measurement',NAVY),leyenda([t for _,t in ERR['c']]),apiladas(err(T,'c'),98),pq(f"Nudos de fallo en tramos de 3 h. Acertar es verde más amarillo: 0,3 nudos o menos. Son {mil(np.isfinite(T['SOCIB']).sum())} medidas en {C['puntos']} puntos del canal de Ibiza, las mismas para todos.")]
p2=[_titulo(3,'El calendario','Daily accuracy calendar',TEAL),tx('La precisión de un día es el porcentaje de medidas acertadas en sus primeras 24 h.'),hu(3),LE(),sub('Corriente'),calendario(DC,C['disp'],oc,128),hu(3),sub('Viento'),calendario(DV,W['disp'],ov,128),
 _titulo(4,'Días disponibles y precisión','Availability and accuracy, days',TEAL),_rayada(('FUENTE','DISPONIBLE','COMPARADOS','ALTA','MEDIA','BAJA','NULA'),[*tabla(DC,C['disp'],oc),*tabla(DV,W['disp'],ov)],(.27,.15,.16,.105,.105,.105,.105)),hu(3),
 pq('Alta, media, baja y nula se reparten los días comparados. Los demás (sin radar o boya, o sin alguno de los modelos) no cuentan como fallo. La corriente acierta con 0,3 nudos y el viento con 5: no se pueden comparar entre sí.')]
p3=[_titulo(5,'La carrera, semana a semana','Weekly ranking',MORADO),tx('Quién acierta más cada semana. Dentro de la bola, su % de acierto. Semanas ganadas: '+', '.join(f'{n}, {k}' for n,k in sorted(g.items(),key=lambda q:-q[1]))+'.'),im,
 _titulo(6,'Estabilidad','Stability',MORADO),tx('100 % es acertar lo mismo que la semana anterior. Cada punto que cambia el acierto, arriba o abajo, resta uno. Ser estable no es ser bueno.'),lineas(es,oc,(60,101),130,4.8),pq('De media: '+orden(es,oc)+'.'),
 _titulo(7,'Disponibilidad','Availability',MORADO),tx('Pasadas que llegaron de las que tocaban, y horas en que el radar midió algo en el centro de su zona.'),lineas(dis(C['disp']),['SOCIB','SMOC','Radar de Ibiza'],(40,103),118,7)]
p4=[_titulo(8,'El viento, frente a las boyas','Wind against buoys',ROJO),tx('Acertar es fallar 5 nudos o menos. Canal de Ibiza, Bahía de Palma y Porto Colom; las mismas horas para todos.'),lineas(SV,ov,(25,90),150,5.5),leyenda([t for _,t in ERR['v']]),apiladas(err(U,'v'),80),pq(f"Nudos de fallo. Estabilidad media: {orden(ev,ov)}. {mil(np.isfinite(U['AROME']).sum())} horas medidas. Porto Colom no cuenta en octubre: su sensor medía mal."),hu(8),
 _ojo(['La corriente está comprobada en un solo sitio, el canal de Ibiza, que es donde mide el radar. Lo aprendido allí puede no servir al este de Mallorca o al sur de Cabrera.','Falta MEDSEA, que GARBÍ sí usa: sus previsiones antiguas no se conservan. La mezcla de aquí es SOCIB y SMOC, no la de la aplicación.','El radar también falla: unos 0,16 nudos frente a boyas a la deriva. Una parte del error es suya.','Aprender es una prueba a posteriori. Se probaron diez variantes y todas mejoraron las primeras 24 h; aquí se enseña la de 30 días.','El acierto de la corriente es exigente: se juzga en tramos de 3 h. En 24 h seguidas, parte de los errores se compensa.'],'HASTA DÓNDE LLEGA')]
H4=((NAVY,'Cómo aprende GARBÍ','Learning curve · surface current','Previsión de las primeras 24 h, tal como salió cada día',p1),(TEAL,'Cada día, de su color','Daily accuracy · current and wind','Alta, media, baja y nula',p2),(MORADO,'La carrera de la corriente','Ranking, stability and availability','SOCIB, SMOC y sus mezclas, frente al radar de Ibiza',p3),(ROJO,'El viento','Wind forecast against buoys','AROME, ARPEGE y ECMWF, frente a las boyas de SOCIB',p4))
hojas=[{'color':c,'tipo':None,'serie':'MÉTRICAS','antetitulo':'Calidad de los datos','titulo':t,'ingles':i,'lema':l,'partes':q} for c,t,i,l,q in H4]
open(sys.argv[1],'wb').write(_componer(hojas,SimpleNamespace(nombre='1 oct. a 31 dic. 2026',simulacion=False),(39.0,1.62),datetime.now(timezone.utc).replace(tzinfo=None),'GARBÍ · Métricas de octubre a diciembre de 2026')); print(tot,tov,mn,'pesos',ult,g)
