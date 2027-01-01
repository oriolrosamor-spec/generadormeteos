"""El informe de métricas en PDF, desde metricas.pkl. Uso: l3_informe.py salida.pdf"""
import sys,io,os,pickle,warnings; from estilo import *; from l2_metricas import V,DIAS,SEM,NS,ND; from datetime import datetime,timezone; from types import SimpleNamespace; from deriva.accion import NAVY,TEAL,MORADO,ROJO,_componer,_datos,_fichas,_fuentes,_ojo,_p,_titulo; from deriva.hoja_deriva import _rayada; from reportlab.platypus import Image,Spacer; warnings.simplefilter('ignore')
from matplotlib.patches import Patch; from scipy.interpolate import PchipInterpolator
R=pickle.load(open(V+'apr/metricas.pkl','rb')); C,W=R['corriente'],R['viento']
COL={'SOCIB':'#2f4fa8','SMOC':'#00a28f','Mezcla fija':'#8a3f6b','Mezcla adaptativa':'#dd6b14','Quieta':'#9a9a93','AROME':'#2f4fa8','ARPEGE':'#00a28f','ECMWF':'#8a3f6b','Media de los tres':'#dd6b14','Radar de Ibiza':'#16222b','Boyas con viento':'#16222b'}
LW=1.3  # un solo grosor para todas las curvas
NIV=(('Alta','70 % o más','#1a8f3c'),('Media','de 50 a 70 %','#f6d04d'),('Baja','de 30 a 50 %','#ee8434'),('Nula','menos de 30 %','#a81e1e')); GRIS='#dfe2e0'
ERR={'c':((.2,'≤ 0,2 kt'),(.3,'0,2 a 0,3'),(.5,'0,3 a 0,5'),(99,'> 0,5')),'v':((3,'≤ 3 kt'),(5,'3 a 5'),(8,'5 a 8'),(999,'> 8'))}
T={n:x[:,:8] for n,x in C['E'].items()}; U={n:x for n,x in W['E'].items()}  # primeras 24 h
def ac(x,u,minimo=1):
    g=np.isfinite(x); return 100*(x[g]<=u).mean() if g.sum()>=minimo else np.nan
dia=lambda E,u,minimo:{n:np.array([ac(x[d],u,minimo) for d in range(ND)]) for n,x in E.items()}
sem=lambda E,u:{n:np.array([ac(x[SEM==s],u) for s in range(NS)]) for n,x in E.items()}
DC,DV=dia(T,.3,100),dia(U,5,24); SC,SV=sem(T,.3),sem(U,5); ET=[f'{DIAS[7*s].day}/{DIAS[7*s].month}' for s in range(NS)]; X=np.arange(NS); nivel=lambda v:0 if v>=70 else 1 if v>=50 else 2 if v>=30 else 3
def saca(f,alto):
    b=io.BytesIO(); f.savefig(b,dpi=220); plt.close(f); b.seek(0); return Image(b,width=505,height=alto*505/481)
def lienzo(alto,**k): return plt.subplots(figsize=(481/72,alto/72),**k)
def suave(s,v):
    """Curva sin picos que pasa por cada punto y no se sale de ellos."""
    g=np.isfinite(v); s,v=np.asarray(s,float)[g],np.asarray(v,float)[g]; q=np.linspace(s[0],s[-1],40*len(s)); return q,PchipInterpolator(s,v)(q)
def eje(x,y=(0,100),u=' %'):
    x.set(xticks=X,xlim=(-.3,NS+1.9),ylim=y); x.set_xticklabels(ET,fontsize=7.5); x.tick_params(labelsize=7.5,length=0); x.grid(axis='y',color='#ecebe6',lw=.8); x.set_axisbelow(True); x.spines['left'].set_visible(False); x.yaxis.set_major_formatter(lambda v,_:f'{v:.0f}{u}')
def rotulos(x,D,sep):
    """Nombres al final de cada línea, separados para que no se pisen."""
    o=sorted(D,key=lambda n:D[n][-1]); y=[D[n][-1] for n in o]
    for i in range(1,len(y)): y[i]=max(y[i],y[i-1]+sep)
    d=np.mean([y[i]-D[n][-1] for i,n in enumerate(o)])
    for n,v in zip(o,y): x.plot([NS-1,NS-.7],[D[n][-1],v-d],color=COL[n],lw=LW*.8,clip_on=False); x.text(NS-.62,v-d,n,va='center',fontsize=7.5,color='#16222b',weight='bold' if n=='Mezcla adaptativa' else 'normal'); x.plot(NS-1,D[n][-1],'o',color=COL[n],ms=2.8)
def aprendizaje():
    f,x=lienzo(205); a,b=SC['Mezcla fija'],SC['Mezcla adaptativa']; x.axvspan(-.3,1.5,color='#f3f2ee',lw=0); x.text(.6,71,'Fase inicial',ha='center',fontsize=7.5,color='#52514e')
    Q,A=suave(X,a); _,B=suave(X,b); x.fill_between(Q,A,B,where=B>=A,interpolate=True,color='#dd6b14',alpha=.13,lw=0); x.fill_between(Q,A,B,where=B<A,interpolate=True,color='#a81e1e',alpha=.13,lw=0); x.plot(Q,A,color=COL['Mezcla fija'],lw=LW); x.plot(Q,B,color=COL['Mezcla adaptativa'],lw=LW); x.plot(X,a,'o',color=COL['Mezcla fija'],ms=2.8); x.plot(X,b,'o',color=COL['Mezcla adaptativa'],ms=2.8)
    for s in X: x.text(s,max(a[s],b[s])+2.6,(f'{b[s]-a[s]:+.0f}' if round(b[s]-a[s]) else '0'),ha='center',fontsize=8,weight='bold',color='#b4470b' if b[s]>=a[s] else '#a81e1e')
    eje(x,(25,75)); rotulos(x,{'Mezcla fija':a,'Mezcla adaptativa':b},4); f.tight_layout(pad=.4); return saca(f,205)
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
    f,x=lienzo(17); x.axis('off'); h=[Patch(fc=NIV[i][2],label=t) for i,t in enumerate(textos)]+list(extra); x.legend(handles=h,ncol=len(h),loc='center left',bbox_to_anchor=(0,.5),frameon=False,fontsize=7.2,handlelength=1,handleheight=1,handletextpad=.5,columnspacing=1,borderpad=0,borderaxespad=0); f.subplots_adjust(0,0,1,1); return saca(f,17)
def carrera():
    o=['SOCIB','SMOC','Mezcla fija','Mezcla adaptativa']; f,x=lienzo(150); P=np.array([SC[n] for n in o]); r=(-P).argsort(0).argsort(0)+1
    for n,y in zip(o,r):
        x.plot(*suave(X,y),color=COL[n],lw=LW,solid_capstyle='round'); x.plot(X,y,'o',color=COL[n],ms=13.5,mec='white',mew=1.5); [x.text(s,y[s],f'{SC[n][s]:.0f}',ha='center',va='center',fontsize=7.5,color='white' if n in ('SOCIB','Mezcla fija') else '#101010',weight='bold') for s in X]; x.text(NS-.6,y[-1],n,va='center',fontsize=8,weight='bold' if 'adaptativa' in n else 'normal')
    x.set(ylim=(4.5,.5),xlim=(-.5,NS+2.2),xticks=X,yticks=(1,2,3,4)); x.set_yticklabels(['1.º','2.º','3.º','4.º'],fontsize=8); x.set_xticklabels(ET,fontsize=7.5); x.tick_params(length=0); [s.set_visible(False) for s in x.spines.values()]; f.tight_layout(pad=.4); return saca(f,150),{n:int((y==1).sum()) for n,y in zip(o,r)}
def lineas(D,orden,y,alto,sep,u=' %'):
    f,x=lienzo(alto); D={n:np.asarray(D[n],float) for n in orden}
    for n in orden: x.plot(*suave(X,D[n]),color=COL[n],lw=LW); x.plot(X,D[n],'o',color=COL[n],ms=2.2)
    eje(x,y,u); rotulos(x,D,sep); f.tight_layout(pad=.4); return saca(f,alto)
def plazos(D,y,alto,sep):
    """Acierto según las horas transcurridas desde la emisión, en tramos de 3 h. Cada curva acaba donde acaba su previsión."""
    f,x=lienzo(alto); t=np.arange(24)*3+1.5
    for n,v in D.items(): x.plot(*suave(t,v),color=COL[n],lw=LW); x.plot(t,v,'o',color=COL[n],ms=1.8)
    eje(x,y); x.set(xticks=range(0,73,12),xlim=(-1,87)); x.set_xticklabels([f'{h} h' for h in range(0,73,12)],fontsize=7.5); [x.axvline(h,color='#c3c2b7',lw=.8,ls=(0,(3,3))) for h in (24,48)]
    for fin in {int(np.flatnonzero(np.isfinite(v))[-1]) for v in D.values()}:
        o=sorted((n for n,v in D.items() if np.flatnonzero(np.isfinite(v))[-1]==fin),key=lambda n:D[n][fin]); v=[D[n][fin] for n in o]
        for i in range(1,len(v)): v[i]=max(v[i],v[i-1]+sep)
        for n,w in zip(o,v): x.plot([t[fin],t[fin]+1.7],[D[n][fin],w+(0 if fin==23 else sep)],color=COL[n],lw=LW*.8); x.text(t[fin]+2.1,w+(0 if fin==23 else sep),nom(n),va='center',fontsize=7.5,color='#16222b',weight='bold' if n=='Mezcla adaptativa' else 'normal')
    f.tight_layout(pad=.4); return saca(f,alto)
est=lambda S:{n:np.r_[np.nan,100-abs(np.diff(v))] for n,v in S.items() if n!='Quieta'}
dis=lambda d:{n:np.array([100*np.mean(np.array(v,float)[SEM==s]) for s in range(NS)]) for n,v in d.items()}
tot={n:ac(x,.3) for n,x in T.items()}; tov={n:ac(x,5) for n,x in U.items()}; z=lambda v:f'{v:.0f} %'; mn={n:np.nanmedian(x[:,0]) for n,x in C['E24'].items()}; co=lambda v,d=1:f'{v:.{d}f}'.replace('.',','); mil=lambda v:f'{v:,}'.replace(',','.')
_fuentes(); tx=lambda t:_p(t,8.6,11.8); pq=lambda t:_p(t,7.4,10,'#5b6273'); sub=lambda t:_p(t,8.4,12,'#16222b','Inter-Bold'); hu=lambda k=4:Spacer(1,k); oc=['SOCIB','SMOC','Mezcla fija','Mezcla adaptativa']; ov=['AROME','ARPEGE','ECMWF','Media de los tres']
def err(E,c):
    o=[]
    for n,x in E.items():
        v=x[np.isfinite(x)]; b=[0,*(a for a,_ in ERR[c])]; o.append(('Sin corriente' if n=='Quieta' else n,[100*((v>a)&(v<=q) if a else v<=q).mean() for a,q in zip(b,b[1:])]))
    return o
def tabla(D,disp,orden):
    f=[]
    for n in orden:
        q,k=cuenta(D)[n]; l=np.array(disp[n] if n in disp else np.all([np.array(disp[m])>0 for m in disp if m in D],0),float); f.append([_p(n,8.2,None,'#16222b','Inter-Bold'),*(_p(t,8.2) for t in (z(100*np.mean(l>0)),f'{k} de {ND}',*(f'{t} %' for t in redondea(q))))])
    return f
ult=C['W'][-1]; G=C['mejora']; RC,RV=C['partes'],W['partes']; im,g=carrera(); es,ev=est(SC),est(SV); LE=lambda:leyenda([f'{a}: {b}' for a,b,_ in NIV],[Patch(fc=GRIS,label='Sin comparar'),Patch(fc='white',ec='#8a8a84',hatch='/////',label='No recibida')]); orden=lambda e,o:', '.join(f'{n}, {np.nanmean(e[n]):.0f} %' for n in sorted(o,key=lambda n:-np.nanmean(e[n])))
p1=[_fichas(((z(tot['Mezcla fija']),'Corriente, mezcla fija','Current, fixed blend'),(z(tot['Mezcla adaptativa']),'Corriente, adaptativa','Current, learning blend'),(z(tov['AROME']),'Viento, AROME','Wind, AROME'),(z(100*np.mean([C['disp']['SOCIB'],C['disp']['SMOC']])),'Pasadas recibidas','Current runs received'))),hu(),
 _titulo(1,'Curva de aprendizaje','Learning curve',NAVY),tx('El peso diario de cada modelo se ajusta con su error en los 30 días anteriores, sin utilizar datos posteriores a la previsión. Cifras: diferencia de acierto, en puntos, entre la mezcla adaptativa y la mezcla fija a partes iguales.'),aprendizaje(),
 tx(f"El error mediano del desplazamiento a 24 h se reduce de {co(mn['Mezcla fija'])} a {co(mn['Mezcla adaptativa'])} millas. El ajuste atenúa sobre todo la intensidad de la corriente, debido al error frecuente de rumbo de los modelos. Pesos al cierre de diciembre: SOCIB, {100*ult[0]:.0f} %; SMOC, {100*ult[1]:.0f} %. Cálculo retrospectivo, no incorporado a GARBÍ."),
 _titulo(2,'Distribución del error de la corriente','Current error, every measurement',NAVY),leyenda([t for _,t in ERR['c']]),apiladas(err(T,'c'),98),pq(f"Error en nudos, en tramos de 3 h. Acierto: error de 0,3 nudos o menos (verde y amarillo). Muestra: {mil(np.isfinite(T['SOCIB']).sum())} medidas en {C['puntos']} puntos del canal de Ibiza, común a todas las fuentes.")]
p2=[_titulo(3,'Calendario de precisión','Daily accuracy calendar',TEAL),tx('Precisión diaria: porcentaje de aciertos en las primeras 24 h de previsión.'),hu(3),LE(),sub('Corriente'),calendario(DC,C['disp'],oc,128),hu(3),sub('Viento'),calendario(DV,W['disp'],ov,128),
 _titulo(4,'Disponibilidad y precisión diarias','Availability and accuracy, days',TEAL),_rayada(('FUENTE','DISPONIBLE','COMPARADOS','ALTA','MEDIA','BAJA','NULA'),[*tabla(DC,C['disp'],oc),*tabla(DV,W['disp'],ov)],(.27,.15,.16,.105,.105,.105,.105)),hu(3),
 pq('Porcentajes de precisión calculados sobre los días comparados. Se excluyen los días sin medidas o sin alguno de los modelos. Umbral de acierto: 0,3 nudos en corriente y 5 nudos en viento; ambos resultados no son comparables entre sí.')]
p3=[_titulo(5,'Clasificación semanal','Weekly ranking',MORADO),tx('Orden de las fuentes según su acierto semanal, con el porcentaje en cada marcador. Semanas en primera posición: '+', '.join(f'{n}, {k}' for n,k in sorted(g.items(),key=lambda q:-q[1]))+'.'),im,
 _titulo(6,'Estabilidad','Stability',MORADO),tx('Estabilidad: 100 % menos la variación del acierto respecto a la semana anterior, en puntos. Una estabilidad alta no implica un acierto alto.'),lineas(es,oc,(60,101),130,4.8),pq('Estabilidad media: '+orden(es,oc)+'.'),
 _titulo(7,'Disponibilidad','Availability',MORADO),tx('Porcentaje de pasadas recibidas sobre las previstas y de horas con medida del radar en el centro de su zona.'),lineas(dis(C['disp']),['SOCIB','SMOC','Radar de Ibiza'],(40,103),118,7)]
p4=[_titulo(8,'Contraste del viento con boyas','Wind against buoys',ROJO),tx('Acierto: error de 5 nudos o menos. Boyas de Canal de Ibiza, Bahía de Palma y Porto Colom, con muestra común a todos los modelos.'),lineas(SV,ov,(25,90),150,5.5),leyenda([t for _,t in ERR['v']]),apiladas(err(U,'v'),80),pq(f"Error en nudos. Estabilidad media: {orden(ev,ov)}. {mil(np.isfinite(U['AROME']).sum())} horas medidas. Porto Colom, excluida en octubre por fallo del sensor.")]
neg=lambda t:_p(t,8.2,None,'#16222b','Inter-Bold'); ce=lambda t:_p(t,8.2); nom=lambda n:'Sin corriente' if n=='Quieta' else n; sg=lambda v,d:('+' if round(v,d)>0 else '−' if round(v,d)<0 else '')+co(abs(v),d); oq=['Quieta',*oc]
PC={n:np.array([ac(C['E'][n][:,k],.3) for k in range(24)]) for n in oq}; PV={n:np.array([ac(W['E72'][k//8][n][:,k%8*3:k%8*3+3],5) if n in W['E72'][k//8] else np.nan for k in range(24)]) for n in ov}
horC=[[neg(nom(n)),*(ce(z(ac(C['E'][n][:,h*8:h*8+8],.3))) for h in range(3)),*(ce(co(np.nanmedian(C['E24'][n][:,h]))+' mn') for h in range(3))] for n in oq]
horV=[[neg(n),*(ce(z(ac(W['E72'][h][n],5)) if n in W['E72'][h] else '–') for h in range(3)),*(ce(co(np.nanmedian(W['E72'][h][n]))+' kt' if n in W['E72'][h] else '–') for h in range(3))] for n in ov]
rum=lambda P,o,d:[[neg(n),ce(f'{np.nanmedian(abs(a)):.0f}°'),ce(z(100*np.mean(abs(a[np.isfinite(a)])>90))),ce(co(np.nanmedian(abs(b)),d)+' kt'),ce(sg(np.nanmean(b),d)+' kt')] for n in o for a,b in [P[n]]]
sr=lambda P,o:{n:np.array([np.nanmedian(abs(P[n][0][SEM==s])) for s in range(NS)]) for n in o}
AN=(.24,.15,.11,.11,.15,.12,.12); CB=('FUENTE','ACIERTO 0–24 H','24–48 H','48–72 H','ERROR 0–24 H','24–48 H','48–72 H'); AR=(.24,.18,.16,.21,.21); CR=('FUENTE','ERROR DE RUMBO','RUMBO > 90°','ERROR DE INTENSIDAD','SESGO DE INTENSIDAD'); md=lambda P,n:np.nanmedian(abs(P[n][0])); sb=lambda P,n:np.nanmean(P[n][1])
p5=[_titulo(9,'Corriente: precisión según el horizonte','Current accuracy by forecast horizon',TEAL),tx('Acierto en función de las horas transcurridas desde la emisión, en tramos de 3 h.'),plazos(PC,(20,65),150,3.6),hu(5),_rayada(CB,horC,AN),
 pq(f"Error: desplazamiento mediano en cada período de 24 h. Ahorro medio de la mezcla adaptativa frente a la fija: {', '.join(f'{co(a,2)} mn ({co(b,2)} a {co(c,2)}) de {24*h} a {24*h+24} h' for h,(a,b,c) in enumerate(G))}; entre paréntesis, intervalo del 95 %."),hu(3),
 _titulo(10,'Viento: precisión según el horizonte','Wind accuracy by forecast horizon',TEAL),plazos(PV,(35,80),140,3.9),hu(5),_rayada(CB,horV,AN),pq('Error mediano, en nudos. AROME finaliza a las 51 h: de 48 a 72 h solo se comparan ARPEGE y ECMWF.')]
p6=[_titulo(11,'Corriente: error de rumbo y de intensidad','Current direction and speed error',MORADO),tx('Error mediano de rumbo por semanas, en grados. Primeras 24 h de previsión.'),lineas(sr(RC,oc),oc,(0,115),150,8.5,'°'),hu(5),_rayada(CR,rum(RC,oc,2),AR),
 tx(f"Error mediano de rumbo elevado: {md(RC,'SOCIB'):.0f}° en SOCIB y {md(RC,'SMOC'):.0f}° en SMOC. La mezcla adaptativa subestima la intensidad en {co(-sb(RC,'Mezcla adaptativa'),2)} nudos de media: la atenuación reduce el error total, no el de intensidad."),hu(3),
 _titulo(12,'Viento: error de rumbo y de intensidad','Wind direction and speed error',MORADO),tx('Error mediano de dirección por semanas, en grados. Primeras 24 h de previsión.'),lineas(sr(RV,ov),ov,(0,40),130,3.4,'°'),hu(5),_rayada(CR,rum(RV,ov,1),AR),
 pq('Errores medianos. Sesgo: media de lo previsto menos lo medido; un valor negativo indica una previsión inferior a la medida. Rumbo calculado con medidas de 0,2 nudos o más en corriente y de 5 nudos o más en viento.')]
K=pickle.load(open(V+'apr/modelos.pkl','rb')); KF,KQ=K['filas'],K['calidad']; MO=['IAMSAR teórico','SARMAP (aprox.)','SAROPS (aprox.)','GARBÍ']; FU=dict(zip(MO,('SOCIB','SOCIB','HYCOM','SOCIB y SMOC'))); CM=dict(zip(['Sin deriva',*MO],('#9a9a93','#2f4fa8','#00a28f','#8a3f6b','#dd6b14')))
ke=lambda m,h:np.array([r[4] for r in KF if r[3]==m and r[2]==h]); kz=lambda m,h,i:[r[i] for r in KF if r[3]==m and r[2]==h]; HK=(6,12,24,48)
CQ=(('Alta y media','50 % o más',50,101),('Baja','de 30 a 50 %',30,50),('Nula','menos de 30 %',0,30))
def kc(m,a,b):
    """Errores a 24 h y días en los que la fuente del modelo tuvo ese acierto."""
    q=[r for r in KF if r[3]==m and r[2]==24 and a<=KQ[FU[m]][r[0]]<b]; return np.array([r[4] for r in q]),len({r[0] for r in q})
def por_modelo(alto=122):
    f,x=lienzo(alto); D={'Sin deriva':'Sin deriva','IAMSAR teórico':'IAMSAR y SARMAP (aprox.)','SAROPS (aprox.)':'SAROPS (aprox.)','GARBÍ':'GARBÍ'}; t=(0,*HK); Y={m:[0,*(np.mean(ke(m,h)) for h in HK)] for m in D}
    for m in D: x.plot(*suave(t,Y[m]),color=CM[m],lw=LW); x.plot(t[1:],Y[m][1:],'o',color=CM[m],ms=2.8)
    o=sorted(D,key=lambda m:Y[m][-1]); v=[Y[m][-1] for m in o]
    for i in range(1,len(v)): v[i]=max(v[i],v[i-1]+1.05)
    d=np.mean([b-Y[m][-1] for b,m in zip(v,o)])
    for m,b in zip(o,v): x.plot([48,49.3],[Y[m][-1],b-d],color=CM[m],lw=LW*.8,clip_on=False); x.text(49.7,b-d,D[m],va='center',fontsize=7.5,color='#16222b',weight='bold' if m=='GARBÍ' else 'normal')
    x.yaxis.set_major_locator(plt.MultipleLocator(2)); x.set(xlim=(0,63),ylim=(0,None),xticks=t); x.set_xticklabels([f'{h} h' for h in t],fontsize=7.5); x.tick_params(labelsize=7.5,length=0); x.grid(axis='y',color='#ecebe6',lw=.8); x.set_axisbelow(True); x.spines['left'].set_visible(False); x.yaxis.set_major_formatter(lambda v,_:f'{v:.0f} mn'); f.tight_layout(pad=.4); return saca(f,alto)
def por_calidad(alto=112):
    f,x=lienzo(alto); w=.19
    for i,(c,_,a,b) in enumerate(CQ):
        for j,m in enumerate(MO):
            e,n=kc(m,a,b)
            if n>=3: v=np.mean(e); x.bar(i+(j-1.5)*(w+.02),v,w,color=CM[m]); x.text(i+(j-1.5)*(w+.02),v+.12,co(v),ha='center',fontsize=7.5,color='#16222b')
            else: x.text(i+(j-1.5)*(w+.02),.12,'–',ha='center',fontsize=8,color='#52514e')
    x.yaxis.set_major_locator(plt.MultipleLocator(2)); x.set(xticks=range(3),xlim=(-.55,2.55)); x.set_xticklabels([f'Precisión {c.lower()}: {d}' for c,d,_,_ in CQ],fontsize=8); x.tick_params(labelsize=7.5,length=0); x.grid(axis='y',color='#ecebe6',lw=.8); x.set_axisbelow(True); x.spines['left'].set_visible(False); x.yaxis.set_major_formatter(lambda v,_:f'{v:.0f} mn'); x.legend(handles=[Patch(fc=CM[m],label=m) for m in MO],ncol=4,loc='lower left',bbox_to_anchor=(-.02,1),frameon=False,fontsize=7.5,handlelength=1,handleheight=1); f.tight_layout(pad=.4); return saca(f,alto)
kd={}
for m in ('IAMSAR teórico','SAROPS (aprox.)'):
    for h in (24,48):
        ko,kg={r[:2]:r[4] for r in KF if r[3]==m and r[2]==h},{r[:2]:r[4] for r in KF if r[3]=='GARBÍ' and r[2]==h}; ds=sorted({k[0] for k in kg}); q=[[ko[k]-kg[k] for k in kg if k[0]==s] for s in ds]; rg=np.random.default_rng(0); b=[np.mean(np.concatenate([q[j] for j in rg.integers(0,len(ds),len(ds))])) for _ in range(3000)]; kd[m,h]=(np.mean(np.concatenate(q)),*np.percentile(b,[2.5,97.5]))
iv=lambda v:f"{sg(v[0],2)} mn ({sg(v[1],2)} a {sg(v[2],2)})"; nf=lambda m:[neg(m),*(ce(co(np.mean(ke(m,h)))) for h in HK),*([ce('–')]*2 if m=='Sin deriva' else [ce(z(100*np.mean(kz(m,24,7)))),ce(co(np.median(kz(m,24,8)),0 if np.median(kz(m,24,8))>=10 else 1)+' mn²')])]
def nc(m):
    f=[kc(m,a,b) for _,_,a,b in CQ]; e=[np.mean(x) for x,_ in f]; return [neg({'IAMSAR teórico':'IAMSAR y SARMAP (aprox.)'}.get(m,m)),ce(FU[m]),*(ce(f'{co(v)} mn · {n} d' if n>=3 else f'– · {n} d') for v,(_,n) in zip(e,f)),ce(sg(e[1]-e[0],1)+' mn'),ce(sg(e[2]-e[0],1)+' mn' if f[2][1]>=3 else '–')]
p7=[_titulo(13,'Error de deriva según el modelo','Drift error by model',ROJO),tx(f"Distancia entre la posición calculada y la deriva medida por el radar de Ibiza, con un objeto sin abatimiento. Error medio de {len(ke('GARBÍ',24))} derivas en {len({r[0] for r in KF})} días. SARMAP y SAROPS: aproximaciones a su método, no resultados de esos programas."),por_modelo(),hu(4),
 _rayada(('MODELO','6 H, MN','12 H','24 H','48 H','CONTIENE, 24 H','ÁREA, 24 H'),[nf(m) for m in ('Sin deriva','IAMSAR teórico','IAMSAR, mínimo 0,3 kt/h','SARMAP (aprox.)','SAROPS (aprox.)','GARBÍ')],(.28,.11,.1,.1,.1,.16,.15)),
 tx(f"Error medio de GARBÍ inferior al de IAMSAR teórico y SARMAP (aprox.): diferencia de {iv(kd['IAMSAR teórico',24])} a 24 h y de {iv(kd['IAMSAR teórico',48])} a 48 h. Frente a SAROPS (aprox.), sin diferencia demostrada: {iv(kd['SAROPS (aprox.)',24])} a 24 h. Entre paréntesis, intervalo del 95 %. Medianas a 24 h casi iguales: la ventaja procede de los errores grandes."),
 pq(f"Contiene: porcentaje de derivas dentro del área calculada (zona amplia en SAROPS (aprox.) y GARBÍ). Muestra a 48 h: {len(ke('GARBÍ',48))} derivas. IAMSAR teórico y SARMAP (aprox.) comparten posición central y difieren en el área."),hu(3),
 _titulo(14,'Error por falta de calidad de los datos','Drift error by data quality',ROJO),tx('Error medio a 24 h según la precisión, ese día, de la corriente utilizada por cada modelo.'),por_calidad(),hu(4),
 _rayada(('MODELO','CORRIENTE','ALTA Y MEDIA','BAJA','NULA','BAJA: +','NULA: +'),[nc(m) for m in MO if 'SARMAP' not in m],(.24,.14,.14,.14,.13,.105,.105)),pq('Signo +: error añadido respecto a los días de precisión alta y media. d: días. Precisión nula, con 5 días o menos por modelo: orientativa; no se calcula con menos de 3. Los días de cada clase difieren entre modelos.')]
AB=pickle.load(open(V+'apr/abanico.pkl','rb')); TON=('#dd6b14','#eda66d','#f6d3b4'); HZ3=('0 a 24 h','24 a 48 h','48 a 72 h')
def onda(t,v):
    """Curva redondeada: media móvil 1-2-1 de las medias de 3 h (unas 9 h) y trazo continuo por encima."""
    from scipy.interpolate import Akima1DInterpolator
    w=np.array([1,2,1]); v=np.convolve(v,w,'same')/np.convolve(np.ones(len(v)),w,'same'); q=np.linspace(t[0],t[-1],20*len(t)); return q,np.maximum(Akima1DInterpolator(t,v,method='makima')(q),0)
def abanico(D,s,u,alto=97):
    """Una semana: lo medido en negro y cada previsión diaria en naranja, más claro cuanto más lejos de su emisión. Mismo suavizado para todas; sin medida, hueco."""
    f,x=lienzo(alto); a=7*s*24; b=min(a+168,len(D['o'])*3); tope=0
    for k in (2,1,0) if u=='c' else (1,0):
        for d in range(max(0,7*s-2),min(ND,7*s+7)):
            v=abs(D['p'][d])
            if np.isfinite(v).sum()<4: continue
            h=np.isfinite(v); q,y=onda((d*24+np.arange(24)*3+1.5)[h],v[h]); g=(q>=d*24+k*24)&(q<=d*24+k*24+24+1.5)&(q>=a)&(q<=b); x.plot(q[g],y[g],color=TON[k],lw=1.1,solid_capstyle='round',zorder=4-k); tope=max(tope,y[g].max() if g.any() else 0)
    t=np.arange(len(D['o']))*3+1.5; w=(t>=a)&(t<=b); o=np.where(w,abs(D['o']),np.nan); g=np.flatnonzero(np.isfinite(o))
    for z in np.split(g,np.flatnonzero(np.diff(g)>2)+1):
        if len(z)>2: q,y=onda(t[z],o[z]); x.plot(q,y,color='#16222b',lw=1.5,solid_capstyle='round',zorder=6); tope=max(tope,y.max())
    x.set(xlim=(a,b),ylim=(0,{'c':.92,'v':23}[u]),xticks=range(a,b,24)); x.set_xticklabels([f'{DIAS[h//24].day}/{DIAS[h//24].month}' for h in range(a,b,24)],fontsize=7.5); x.tick_params(labelsize=7.5,length=0); x.grid(color='#ecebe6',lw=.8); x.set_axisbelow(True); x.spines['left'].set_visible(False); x.yaxis.set_major_locator(plt.MultipleLocator(.2 if u=='c' else 5)); assert tope<=x.get_ylim()[1],tope; x.yaxis.set_major_formatter(lambda v,_:f'{co(v,0 if u=="v" else 1)} kt'); f.tight_layout(pad=.4); return saca(f,alto)
def clave(medida,n=3):
    from matplotlib.lines import Line2D
    f,x=lienzo(17); x.axis('off'); x.legend(handles=[Line2D([],[],color='#16222b',lw=1.5,label=medida)]+[Line2D([],[],color=k,lw=1.3,label='Previsión, '+h) for k,h in zip(TON[:n],HZ3)],ncol=4,loc='center left',bbox_to_anchor=(0,.5),frameon=False,fontsize=7.5,handlelength=1.6,borderpad=0,borderaxespad=0,columnspacing=1.6); f.subplots_adjust(0,0,1,1); return saca(f,17)
qs=lambda D,k:sub(f"Semana del {ET[D[k]]}, de {'mayor' if k=='mejor' else 'menor'} acierto: {z(D['ac'][D[k]])}"); AC,AV=AB['corriente'],AB['viento']
apz=lambda D,d,u:f"con apertura de hasta {co(D['limites'][0],d)} kt, error mediano de {co(D['tercios'][0],d)} kt; por encima de {co(D['limites'][1],d)} kt, {co(D['tercios'][2],d)} kt"
p8=[_titulo(15,'Abanico de previsiones de corriente','Current forecast fan',TEAL),tx('Intensidad prevista por SOCIB en cada emisión diaria y medida por el radar de Ibiza en el centro de su zona. Un tono más claro indica una previsión emitida con mayor antelación.'),clave('Radar de Ibiza'),qs(AC,'mejor'),abanico(AC,AC['mejor'],'c'),qs(AC,'peor'),abanico(AC,AC['peor'],'c'),hu(3),
 _titulo(16,'Abanico de previsiones de viento','Wind forecast fan',TEAL),tx('Intensidad prevista por AROME en sus primeras 48 h y medida por la boya del Canal de Ibiza.'),clave('Boya del Canal de Ibiza',2),qs(AV,'mejor'),abanico(AV,AV['mejor'],'v'),qs(AV,'peor'),abanico(AV,AV['peor'],'v'),
 pq(f"Apertura: diferencia entre dos previsiones consecutivas para la misma hora. Viento: {apz(AV,1,'v')}. Corriente: {apz(AC,2,'c')}. Una apertura reducida no garantiza un error reducido. Semanas elegidas entre las que tienen medida en el 80 % o más de las horas; acierto de las primeras 24 h. Curvas suavizadas con una media móvil de unas 9 h, que atenúa los máximos; el acierto se calcula sin suavizar.")]
p9=[_titulo(17,'Metodología de comparación y estudio','Comparison method',NAVY),_datos([('Período','Del 1 de octubre al 31 de diciembre de 2026: 92 días en 13 semanas (la última, de 8 días).'),
 ('Previsiones','Pasada de las 00 UTC de cada día, según su emisión original. Primeras 24 h, salvo en los apartados 9 y 10. Corriente: SOCIB (2 km) y SMOC (9 km). Viento: AROME, ARPEGE y ECMWF.'),
 ('Referencia',f"Corriente: radar HF de Ibiza, {C['puntos']} puntos con medida en más del 50 % de las horas y control de calidad favorable. Viento: boyas de SOCIB, con la medida trasladada a 10 m."),
 ('Emparejamiento','Interpolación de cada modelo a la posición y la hora de la medida. Solo se consideran los instantes con datos de todas las fuentes: la muestra es idéntica para todas.'),
 ('Error y acierto','Error: módulo de la diferencia vectorial entre previsión y medida. Corriente, en medias de 3 h; viento, hora a hora. Acierto: 0,3 nudos o menos en corriente y 5 o menos en viento.'),
 ('Rumbo e intensidad','Rumbo: ángulo entre los vectores previsto y medido. Intensidad: diferencia entre sus módulos.'),
 ('Precisión diaria','Porcentaje de aciertos del día: alta, 70 % o más; media, de 50 a 70 %; baja, de 30 a 50 %; nula, menos de 30 %. Mínimo de 100 medidas en corriente y 24 en viento.'),
 ('Estabilidad y disponibilidad','100 % menos la variación semanal del acierto, en puntos. Pasadas recibidas sobre previstas; en el radar, horas con medida.'),
 ('Desplazamiento','Diferencia entre la corriente media prevista y la medida en 24 h, expresada en millas. Mínimo de 18 h medidas.'),
 ('Mezcla adaptativa','Pesos por mínimos cuadrados, regularizados hacia partes iguales, con los 30 días anteriores. Solo se utilizan períodos cerrados antes de cada pasada.'),
 ('Modelos de deriva','Referencia: trayectoria integrada en la corriente del radar, desde 5 puntos a las 00 UTC. IAMSAR teórico: SOCIB y error de 1/8 de la deriva. SARMAP (aprox.): SOCIB y fórmula de suma. SAROPS (aprox.): Monte Carlo con HYCOM (análisis, no previsión: ventaja a su favor) y los errores de GARBÍ, al no disponer de los suyos. GARBÍ: Monte Carlo con SOCIB y SMOC a partes iguales. 5.000 partículas.'),
 ('Significación',f"Remuestreo por semanas. Mejora media de la mezcla adaptativa en 24 h: {co(G[0][0],2)} mn (intervalo del 95 %: {co(G[0][1],2)} a {co(G[0][2],2)}).")],NAVY,parte=.2),
 _titulo(18,'Métricas no incluidas','Metrics not included',NAVY),_rayada(('MÉTRICA','MOTIVO'),[[_p(a,8.2,None,'#16222b','Inter-Bold'),_p(b,8.2)] for a,b in (('Corriente MEDSEA','Las previsiones anteriores no se conservan'),('Zona de búsqueda con boyas a la deriva','Sin boyas localizadas en el período: se utiliza el radar'),('Abatimiento de personas, balsas y embarcaciones','Sin medidas reales disponibles'),
 ('Radares del Ebro y de Cataluña','Fuera de la zona de estudio; evaluados aparte'),('Ola, temperatura del agua y visibilidad','Evaluadas aparte, en otros períodos'))],(.42,.58)),hu(7),
 _ojo(['Corriente contrastada únicamente en el canal de Ibiza, zona de cobertura del radar. El ajuste puede no ser aplicable al este de Mallorca o al sur de Cabrera.','MEDSEA, utilizada por GARBÍ, no está incluida: sus previsiones anteriores no se conservan. La mezcla evaluada (SOCIB y SMOC) difiere de la operativa.','El radar presenta un error propio de unos 0,16 nudos frente a boyas a la deriva, incluido en los resultados.','La mezcla adaptativa es un ensayo retrospectivo. Las diez variantes evaluadas mejoraron el resultado en las primeras 24 h; se presenta la de 30 días.','El acierto de la corriente se evalúa en tramos de 3 h. En períodos de 24 h, parte de los errores se compensa.'],'LIMITACIONES')]
H4=((NAVY,'GARBÍ: metodología de aprendizaje','Learning curve · surface current','Primeras 24 h de cada previsión, según su emisión original',p1),(TEAL,'Precisión diaria de los datos','Daily accuracy · current and wind','Corriente y viento: precisión alta, media, baja y nula',p2),(MORADO,'Corriente: análisis comparativo','Ranking, stability and availability','SOCIB, SMOC y mezclas, contrastadas con el radar de Ibiza',p3),(ROJO,'Viento: análisis comparativo','Wind forecast against buoys','AROME, ARPEGE y ECMWF, contrastados con las boyas de SOCIB',p4),(TEAL,'Horizonte de previsión','Accuracy by forecast horizon','Corriente y viento: previsión de 0 a 72 h',p5),(MORADO,'Rumbo e intensidad','Direction and speed error','Corriente y viento: componentes del error',p6),(ROJO,'Error de deriva por modelo','Drift error by model and data quality','IAMSAR, SARMAP (aprox.), SAROPS (aprox.) y GARBÍ',p7),(TEAL,'Abanico de previsiones','Forecast fan against observations','Corriente y viento: previsiones sucesivas frente a la medida',p8),(NAVY,'Metodología y limitaciones','Method and limitations','Comparación, estudio y métricas no incluidas',p9))
hojas=[{'color':c,'tipo':None,'serie':'MÉTRICAS','antetitulo':'Calidad de los datos','titulo':t,'ingles':i,'lema':l,'partes':q} for c,t,i,l,q in H4]
open(sys.argv[1],'wb').write(_componer(hojas,SimpleNamespace(nombre='1 oct. a 31 dic. 2026',simulacion=False),(39.62,1.75),datetime.now(timezone.utc).replace(tzinfo=None),'GARBÍ · Métricas de octubre a diciembre de 2026')); print(tot,tov,mn,'pesos',ult,g)
