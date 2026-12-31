"""Las fuentes en gráficas: fiabilidad, puntualidad, cobertura, horizonte y archivo. Uso: d4_visual.py salida.pdf
Cifras de d1_puntualidad.py, d2_cobertura.py, m1_medsea.py, n5_hycom.py y README.md (31/12/2026)."""
import sys; from estilo import plt, np
from matplotlib.backends.backend_pdf import PdfPages; from matplotlib.patches import Rectangle as R, FancyBboxPatch as F
V,C,O,M='#257de0','#00b894','#f47230','#5b6570'; G,T,S,MARINO='#e6e8ea','#16222b','#5b6570','#1f2a6b'; LUZ={'●':('#a9e0b8','#0b5a26'),'▲':('#ffe08a','#5c4300'),'■':('#f6b3ad','#7a1410')}
def hoja(n,t,s):
    f=plt.figure(figsize=(11.69,8.27)); f.patches+=[R((0,.915),1,.085,transform=f.transFigure,color=MARINO),R((0,.909),1,.006,transform=f.transFigure,color='#2f8f94')]
    f.text(.035,.957,t,color='w',size=19,weight='bold',va='center'); f.text(.965,.957,'GARBÍ · Fuentes de datos',color='w',size=10,va='center',ha='right'); f.text(.035,.875,s,size=11,color=T,va='center')
    f.text(.965,.022,f'{n} de 5',size=8.5,color=S,ha='right'); return f
def pie(f,t): f.text(.035,.022,t,size=8.5,color=S,va='bottom',linespacing=1.4)
def eje(f,c,t,sub=''):
    x=f.add_axes(c); x.set_title(t,size=12.5,pad=22 if sub else 10); sub and x.text(0,1.02,sub,transform=x.transAxes,size=9,color=S,va='bottom'); x.spines['left'].set_visible(False); x.tick_params(length=0); return x
def queso(f,cx,cy,r,p,c,n,sub='',gr=17):
    x=f.add_axes([cx-r,cy-r*1.414,2*r,2*r*1.414]); x.pie([p,100-p],colors=[c,G],startangle=90,counterclock=False,wedgeprops=dict(width=.34,edgecolor='w',linewidth=2)); x.text(0,0,f'{p:.0f} %',ha='center',va='center',size=gr,weight='bold',color=T)
    f.text(cx,cy-r*1.414-.004,n,ha='center',va='top',size=10.5,weight='bold',color=T); sub and f.text(cx,cy-r*1.414-.03,sub,ha='center',va='top',size=8.5,color=S,linespacing=1.3)
def clave(f,y,L,x=.035):
    for c,t in L: f.patches.append(R((x,y-.007),.011,.0155,transform=f.transFigure,color=c)); f.text(x+.016,y,t,size=9.5,va='center'); x+=.03+.0075*len(t)
MAG=[(V,'Viento'),(C,'Corriente'),(O,'Ola')]
with PdfPages(sys.argv[1]) as pdf:
    # 1. Tabla general
    f=hoja(1,'Las fuentes, de un vistazo','Siempre hay algún modelo de viento y de corriente que cubre toda la zona del CCS Palma. Los huecos los tapa otra fuente.')
    for i,(a,b) in enumerate((('10','modelos en uso: 4 de viento,\n4 de corriente y 2 de ola'),('100 %','del mar de la zona, con viento\ny corriente'),('59 %','acierta la corriente juntando\nlos tres modelos'),('10 días','de previsión de viento, corriente\ny ola'))):
        x=.035+i*.2345; f.patches.append(F((x,.735),.222,.1,boxstyle='round,pad=0,rounding_size=.008',transform=f.transFigure,fc='#eef4f9',ec='none',mutation_aspect=1.41)); f.text(x+.012,.808,a,size=21,weight='bold',color=MARINO,va='center'); f.text(x+.012,.765,b,size=9,color=S,va='center',linespacing=1.25)
    cab=['','Fuente','Cubre la zona','Pasadas','Pasadas\nque faltan','Más tiempo\nsin datos nuevos','Previsión','Archivo\ndesde','En GARBÍ']; xs=[.035,.05,.235,.335,.42,.515,.65,.745,.825]
    filas=[(V,'AROME 2,5 km','● 97 %','8 al día','0,9 %','● 13 h','▲ 2 días','2023','Viento principal'),(V,'ARPEGE 10 km','● 100 %','4 al día','0,5 %','● 12 h','● 4 días','2023','Contraste'),(V,'ECMWF 25 km','● 100 %','4 al día','0,3 %','● 12 h','● 10 días','2024','Relevo de AROME'),(V,'ERA5 25 km','● 100 %','Archivo','-','-','No tiene','1940','Casos antiguos'),
     (C,'SOCIB WMOP 2 km','● 99 %','1 al día','0,8 %','■ 15 días','● 3 días','2013','Se combina'),(C,'MEDSEA 4 km','● 100 %','1 al día','Sin medir','Sin medir','● 9 días','1987','Se combina'),(C,'SMOC 9 km','● 100 %','1 al día','3,2 %','▲ 4 días','● 10 días','2021','Se combina'),(M,'Radar de Ibiza','■ 3 %','Cada hora','39 % horas','Sin medir','Medida','2012','Corrige el modelo'),
     (O,'SOCIB SAPO 1,5 km','▲ 45 %','2 al día','3,0 %','▲ 4,5 días','● 3 días','2019','Ola principal'),(O,'MFWAM 9 km','● 100 %','2 al día','0,5 %','● 25 h','● 10 días','2021','Ola donde no hay SAPO')]
    for x,t in zip(xs,cab): f.text(x,.69,t,size=9.5,weight='bold',va='center',linespacing=1.2)
    for i,r in enumerate(filas):
        y=.64-i*.0475; f.lines.append(plt.Line2D([.035,.965],[y+.024]*2,color='#dfe3e6',lw=.8,transform=f.transFigure)); f.patches.append(R((.035,y-.015),.006,.03,transform=f.transFigure,color=r[0]))
        for j,(x,t) in enumerate(zip(xs[1:],r[1:])):
            k=LUZ.get(t[0]); f.text(x,y,t.replace('● ','●  ').replace('▲ ','▲  ').replace('■ ','■  '),size=10,va='center',weight='bold' if j==0 else 'normal',color=k[1] if k else T,bbox=dict(boxstyle='round,pad=.3',fc=k[0],ec='none') if k else None,family=['Inter','DejaVu Sans'])
    clave(f,.155,[*MAG,(M,'Medidas')]); pie(f,'Verde: cubre el 95 % o más, no pasa de 25 h sin datos nuevos, prevé 3 días o más. Ámbar: cubre del 40 al 95 %, hasta 5 días sin datos nuevos, prevé 2 días. Rojo: peor que eso.\nSOCIB: 2026 entero. Los demás: 28 de septiembre a 31 de diciembre de 2026. ECMWF también da corriente (la cuarta), de reserva. ECMWF llega a 6 o 10 días según la pasada.\nLos 15 días de SOCIB (25 de marzo a 9 de abril) salen de la fecha de su catálogo: pudo ser un corte o que rehiciera los ficheros después.'); pdf.savefig(f)
    # 2. Fiabilidad de la corriente
    f=hoja(2,'Fiabilidad de la corriente','Cuántas veces acierta cada modelo frente a boyas a la deriva. Acertar es fallar 0,3 nudos o menos. Juntos aciertan más que cualquiera por separado.')
    for i,(n,p,c,s) in enumerate((('SOCIB',42,C,'error mediano 0,34 kt'),('SMOC',44,C,'error mediano 0,33 kt'),('MEDSEA',52,C,'error mediano 0,29 kt'),('Los tres juntos',59,MARINO,'error mediano 0,27 kt'))): queso(f,.14+i*.24,.71,.077,p,c,n,s,20)
    x=eje(f,[.13,.14,.33,.3],'¿Y si añadimos HYCOM?','En 602 tramos de 3 h donde están los cuatro'); L=[('SOCIB',45,C),('SMOC',37,C),('MEDSEA',49,C),('HYCOM',47,'#7fdcc9'),('Tres juntos (hoy)',58.3,MARINO),('Los cuatro',57.6,'#8a93c9')][::-1]
    x.barh([a for a,*_ in L],[b for _,b,_ in L],color=[c for *_,c in L],height=.62); [x.text(b+.8,i,f'{b:.0f} %',va='center',size=10,weight='bold') for i,(_,b,_) in enumerate(L)]; x.set(xlim=(0,70),xticks=[]); x.spines['bottom'].set_visible(False)
    x=eje(f,[.6,.14,.36,.3],'Donde llega el radar de Ibiza','En 312 tramos de 3 h, los mismos para los tres'); L=[('SOCIB',51,C),('MEDSEA',62,C),('Radar (medido)',79,M)]
    x.barh([a for a,*_ in L],[b for _,b,_ in L],color=[c for *_,c in L],height=.5); [x.text(b+1,i,f'{b} %',va='center',size=10,weight='bold') for i,(_,b,_) in enumerate(L)]; x.set(xlim=(0,95),xticks=[]); x.spines['bottom'].set_visible(False)
    pie(f,'HYCOM no mejora la mezcla: 58 % con él y 58 % sin él (diferencia de -3 a +2 puntos): queda fuera.\nQuesitos: 1.558 tramos de abril a junio de 2026; suponer agua quieta acierta el 43 %. Es una sola primavera, y MEDSEA, SMOC y HYCOM juegan con ventaja:\nse comparan ya corregidos con datos, y SOCIB, como previsión.'); pdf.savefig(f)
    # 3. Viento y ola
    f=hoja(3,'Fiabilidad del viento y de la ola','Frente a las boyas fijas. AROME es el que menos falla los dos primeros días; a partir de ahí, ARPEGE y ECMWF fallan casi igual.')
    x=eje(f,[.07,.47,.52,.31],'Cuánto falla el viento según se aleja la previsión','Error mediano en nudos (fuerza y dirección), previsiones de septiembre a diciembre de 2026'); h=['0-6 h','12-24 h','36-48 h','48-72 h','96-120 h']
    for n,v,c,d in (('AROME',[3.7,4.1,4.7],'#123f7a',-.3),('ARPEGE',[4.0,4.3,4.7,5.0,6.3],V,.12),('ECMWF',[4.7,4.7,5.0,5.2,6.1],'#8dbcf0',-.2)): x.plot(range(len(v)),v,'-o',color=c,lw=2.4,ms=8,mec='w',mew=1.5); x.text(len(v)-1+.1,v[-1]+d,n+f' {v[-1]:.1f}'.replace('.',','),color=T,size=10,weight='bold',va='center')
    x.set(ylim=(3,6.8),xlim=(-.15,4.75),yticks=[3,4,5,6]); x.set_xticks(range(5),h); x.grid(axis='y',color='#e8eaec'); x.set_axisbelow(True)
    x=eje(f,[.7,.47,.26,.31],'Boya a boya','Error mediano (kt), de julio de 2025 a diciembre de 2026'); 
    for i,(b,*v) in enumerate((('Bahía de Palma',3.5,4.2,5.3),('Canal de Ibiza',3.7,3.8,3.8),('Porto Colom',4.4,4.6,5.1),('Sóller',5.2,5.5,6.5))): [x.barh(-i+.25-.25*j,q,color=c,height=.21) for j,(q,c) in enumerate(zip(v,('#123f7a',V,'#8dbcf0')))]; [x.text(q+.1,-i+.25-.25*j,f'{q:.1f}'.replace('.',','),va='center',size=8) for j,q in enumerate(v)]
    x.set_yticks([0,-1,-2,-3],['Bahía de Palma','Canal de Ibiza','Porto Colom','Sóller']); x.set(xticks=[],xlim=(0,7.4)); x.spines['bottom'].set_visible(False); clave(f,.42,[('#123f7a','AROME'),(V,'ARPEGE'),('#8dbcf0','ECMWF')],.7)
    f.text(.035,.36,'La ola de SOCIB (SAPO)',size=12.5,weight='bold'); f.text(.035,.335,'Veces que da el tramo de ola correcto de la tabla del Manual SAR',size=9,color=S)
    queso(f,.12,.225,.055,86,O,'Primeras 24 h','',15); queso(f,.27,.225,.055,84,O,'De 24 a 48 h','',15); queso(f,.42,.225,.055,62,O,'Con más de 1 m','',15)
    for i,(a,b) in enumerate((('0,12 m','error mediano de la altura'),('25 %','de las veces se queda corta con más de 1 m:\npor eso GARBÍ avisa cerca del límite'),('Sin medir','MFWAM todavía no se ha comparado con las boyas'))): f.text(.56,.3-i*.065,a,size=15,weight='bold',color=MARINO,va='center'); f.text(.665,.3-i*.065,b,size=9.5,va='center',color=T)
    pie(f,'Boya a boya: Porto Colom, desde noviembre de 2025; Sóller, también 2024. Sóller está pegada a la sierra y no entra en los ajustes.\n Ola: 511 pasadas de 2025 y 2026 frente a cuatro boyas de SOCIB.'); pdf.savefig(f)
    # 4. Actualización
    f=hoja(4,'Actualización y cobertura','Lo viejo que es el dato con el que se calcula, y qué parte del mar de la zona cubre cada fuente.')
    x=eje(f,[.13,.47,.43,.32],'Edad del último dato','Horas desde la hora de la pasada: recién llegada → justo antes de la siguiente'); L=[('AROME',4.3,3,V),('ARPEGE',4.3,6,V),('ECMWF',7.7,6,V),('SOCIB WMOP',7.9,24,C),('MEDSEA',13.5,24,C),('SMOC',12.1,24,C),('SOCIB SAPO',5.5,12,O),('MFWAM',12.1,12,O)][::-1]
    for i,(n,a,b,c) in enumerate(L): x.plot([a,a+b],[i,i],color=c,lw=9,solid_capstyle='round'); x.text(a+b+1.3,i,f'{a:.0f} a {a+b:.0f} h',va='center',size=9.5)
    x.set_yticks(range(8),[n for n,*_ in L]); x.set(xlim=(0,46),xticks=[0,12,24,36]); x.grid(axis='x',color='#e8eaec'); x.set_axisbelow(True)
    x=eje(f,[.73,.47,.235,.32],'El corte más largo visto','Días sin una pasada nueva'); L=[('SOCIB WMOP',15.1,C),('SOCIB SAPO',4.5,O),('SMOC',4,C),('MFWAM',1.04,O),('AROME',.54,V),('ARPEGE',.5,V),('ECMWF',.5,V)][::-1]
    x.barh([a for a,*_ in L],[b for _,b,_ in L],color=[c for *_,c in L],height=.6); [x.text(b+.3,i,f'{b:.0f}' if b>4.6 or b==4 else f'{b:.1f}'.replace('.',','),va='center',size=9.5,weight='bold') for i,(_,b,_) in enumerate(L)]; x.set(xlim=(0,18),xticks=[]); x.spines['bottom'].set_visible(False)
    f.text(.035,.385,'Qué parte del mar de la zona cubre',size=12.5,weight='bold'); clave(f,.388,[*MAG,(M,'Medidas')],.55)
    for i,(n,p,c) in enumerate((('AROME',97,V),('ARPEGE\ny ECMWF',100,V),('SOCIB WMOP',99,C),('MEDSEA\ny SMOC',100,C),('SOCIB SAPO',45,O),('MFWAM',100,O),('Boyas de viento\na 60 mn',81,M),('Radar\nde Ibiza',3,M))): queso(f,.085+i*.1185,.265,.046,p,c,n,'',12.5)
    pie(f,'MEDSEA: su hora de llegada se ha visto un solo día. Zona del CCS Palma según los mapas del Manual SAR II, cortada en 0,5° O y 41° N, que el mapa no da.\nBoyas: las de SOCIB y Puertos del Estado juntas.'); pdf.savefig(f)
    # 5. Horizonte, archivo y lo que falta
    f=hoja(5,'Horizonte, archivo y qué se puede añadir','Hacia delante, hasta 10 días. Hacia atrás, viento desde 1940 y corriente desde 1987.')
    x=eje(f,[.12,.47,.3,.32],'Días de previsión'); L=[('AROME',2,V),('ARPEGE',4,V),('ECMWF',10,V),('SOCIB WMOP',3,C),('MEDSEA',9,C),('SMOC',10,C),('SOCIB SAPO',3,O),('MFWAM',10,O)][::-1]
    x.barh([a for a,*_ in L],[b for _,b,_ in L],color=[c for *_,c in L],height=.6); [x.text(b+.15,i,b,va='center',size=10,weight='bold') for i,(_,b,_) in enumerate(L)]; x.set(xlim=(0,11.5),xticks=[]); x.spines['bottom'].set_visible(False)
    x=eje(f,[.56,.47,.4,.32],'Archivo disponible'); L=[('ERA5',1940,V),('ARPEGE',2023.35,V),('AROME',2023.95,V),('ECMWF',2024,V),('MEDSEA',1987,C),('Radar de Ibiza',2012,M),('SOCIB WMOP',2013,C),('SMOC',2021.95,C),('SOCIB SAPO',2019,O),('MFWAM',2021.7,O)][::-1]
    for i,(n,a,c) in enumerate(L): z=max(a,1984); x.barh(i,2027-z,left=z,color=c,height=.6); x.text(z-.5 if a>1984 else z+.6,i,f'{int(a)}' if a>1984 else '◄ desde 1940',va='center',ha='right' if a>1984 else 'left',size=9.5,weight='bold',color=T if a>1984 else 'w',family=['Inter','DejaVu Sans'])
    x.set_yticks(range(len(L)),[n for n,*_ in L]); x.set(xlim=(1983,2027.5),xticks=[1990,2000,2010,2020]); x.grid(axis='x',color='#e8eaec'); x.set_axisbelow(True); clave(f,.425,[*MAG,(M,'Medidas')],.56)
    f.text(.035,.365,'Candidatas a entrar',size=12.5,weight='bold')
    for i,(l,a,b,c) in enumerate((('▲','Ola de Baleares, Puertos del Estado','Abierta, sin clave. 3 días. Hoy su servidor ha fallado varias veces','Comparar con boyas y usarla de reserva'),('▲','Corrientes de puerto: Palma, Ibiza y Mahón','Abiertas. 3 días. Cubren un 11 % del mar','Comprobar con boyas'),('■','HARMONIE 2,5 km (AEMET), en Puertos','Se ve la lista, pero los datos piden usuario y contraseña','Pedir acceso a Puertos del Estado'),('▲','AEMET OpenData: estaciones de costa','Pide clave gratuita. Hoy responde lento: 9 s o nada','Guardar la clave y probar'),('■','HYCOM','Abierta, 7 días','No entra: no mejora la mezcla'))):
        y=.32-i*.045; k=LUZ[l]; f.text(.043,y,l,size=9,color=k[1],ha='center',va='center',family='DejaVu Sans',bbox=dict(boxstyle='round,pad=.3',fc=k[0],ec='none')); f.text(.065,y,a,size=10,weight='bold',va='center'); f.text(.36,y,b,size=9.5,va='center'); f.text(.745,y,c,size=9.5,va='center',color=MARINO,weight='bold')
    pie(f,'Ámbar: se puede añadir, falta comprobarla. Rojo: hoy no se puede o no compensa. Medido el 31/12/2026.'); pdf.savefig(f)
