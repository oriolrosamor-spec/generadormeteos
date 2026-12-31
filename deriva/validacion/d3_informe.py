"""Informe de disponibilidad de datos en PDF. Cifras de d1_puntualidad.py y d2_cobertura.py (31/12/2026). Uso: d3_informe.py salida.pdf"""
import sys,io; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from datetime import datetime,timezone; from deriva.informe import _Papel; import numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as M; from matplotlib.patches import Rectangle as R, Ellipse as E; from opendrift.readers.reader_global_landmask import get_mask
from reportlab.platypus import Image,Spacer,PageBreak
def mapa():
    f,x=M.subplots(figsize=(7.4,5.0)); o,a=np.meshgrid(np.arange(-1.2,5.6,.01),np.arange(36.9,41.6,.01)); t=np.asarray(get_mask().contains_many(o.ravel(),a.ravel())).reshape(o.shape)
    x.contourf(o,a,t,[-.5,.5,1.5],colors=['#eaf1f8','#e9e2cc']); x.plot([4.67,4.67,3.75,1.13],[41.6,39,38.33,37.3],color='#c62828',lw=2.2); x.text(4.72,40.6,'Límite de\nla zona',color='#c62828',fontsize=8)
    x.axhline(37.5,color='#16222b',ls='--',lw=1); x.text(-1.15,37.54,'AROME llega hasta aquí por el sur; los demás modelos la cubren entera',fontsize=8,color='#16222b')
    for n,(la,l2,lo,o2),c,tx,ty in (('Ola SOCIB',(38.47,40.22,.47,4.56),'#0f4a96',.52,40.27),('Radar HF',(38.32,39.11,.5,1.4),'#6a4ce2',.03,38.2),('Puertos: Ibiza',(38.53,39.32,.65,1.88),'#0b7a75',.68,39.36),('Puertos: Palma',(39.06,39.86,1.9,2.99),'#0b7a75',1.92,39.9),('Puertos: Mahón',(39.73,40.03,4.22,4.43),'#0b7a75',3.62,40.07)):
        x.add_patch(R((lo,la),o2-lo,l2-la,fill=False,ec=c,lw=1.6)); x.text(tx,ty,n,color=c,fontsize=8,weight='bold')
    for n,la,lo in (('Porto Colom',39.4,3.29),('Canal de Ibiza',38.81,.81),('Bahía de Palma',39.5,2.7)):
        x.add_patch(E((lo,la),2/np.cos(np.radians(la)),2,fill=False,ec='#b26a00',ls=':',lw=1.3)); x.plot(lo,la,'o',color='#b26a00',ms=6,mec='white'); x.text(lo+.08,la+(-.12 if n!='Bahía de Palma' else .06),n,fontsize=7.5,color='#7a4900')
    x.set(xlim=(-1.2,5.6),ylim=(36.9,41.5),aspect=1/np.cos(np.radians(39.3))); x.tick_params(labelsize=7); x.set_xlabel('Longitud (°E)',fontsize=8); x.set_ylabel('Latitud (°N)',fontsize=8)
    b=io.BytesIO(); f.savefig(b,dpi=200,bbox_inches='tight'); b.seek(0); return b
p=_Papel('Disponibilidad de datos para la deriva','Zona del CCS Palma · viento, corriente y ola · datos medidos el 31/12/2026',datetime.now(timezone.utc).replace(tzinfo=None),False)
p.texto('Respuesta corta',p.h2)
p.texto('Sí, hay datos para toda la zona y a todas horas: en lo medido siempre ha quedado algún modelo de viento y de corriente que la cubre entera. '
 'Lo que no hay en toda la zona son medidas para comprobarlos: el radar ve un 3 % del mar y las boyas de viento, a 60 millas, un 81 % (antes, un 56 %). Más lejos, sobre todo al sur, solo hay modelos.')
p.cifras([('del mar de la zona con viento y corriente','100 %'),('con SOCIB, la corriente más fina','99 %'),('con la ola fina de SOCIB','45 %'),('con radar de corrientes','3 %')])
p.texto('Qué cubre cada fuente',p.h2); p.partes.append(Image(mapa(),width=481,height=400,kind='proportional'))
p.texto('En rojo, el límite sur y este según los mapas del Manual SAR II (págs. 410-415), leído a ojo. Por el oeste y el norte el mapa no lo da: los porcentajes cortan en 0,5° O y 41° N. Punteado, 60 millas alrededor de cada boya con viento.',p.pequeno)
p.partes.append(PageBreak())
p.texto('Fuente a fuente',p.h2)
p.tabla(['Fuente','Da','Hacia delante','Hacia atrás','Zona','Llega (tras la hora de su pasada)','Fallos'],[
 ['AROME 2,5 km','Viento','2 días','Dic. 2023','97 %','4,3 h; casi siempre antes de 5,6','7 de 745 pasadas'],['ARPEGE 10 km','Viento','4 días','Mayo 2023','100 %','4,3 h; antes de 4,5','2 de 372'],
 ['ECMWF 25 km','Viento y corriente','6 a 10 días','Viento, ene. 2024; corriente, dic. 2025','100 %','7,7 h; antes de 9,1','1 de 373'],['ERA5 25 km','Viento','No','1940','100 %','Solo casos antiguos','-'],
 ['SOCIB WMOP 2 km','Corriente','3 días','2013','99 %','7,9 h; 9 de cada 10 días, antes de 9,9','3 de 365 días'],['MEDSEA 4 km','Corriente','9 días','1987','100 %','Hacia las 13:30 UTC (visto un solo día)','Sin medir'],['SMOC 9 km','Corriente','10 días','Dic. 2021','100 %','12,1 h; antes de 12,4','3 de 93 días'],
 ['Radar de Ibiza','Corriente medida','No','2012','3 %','Cada hora','Mide el 61 % de las horas'],['Boyas SOCIB','Viento medido','No','Según boya','56 %','En 1 h','Palma 99 % de horas, Canal 84, Sóller 38, Porto Colom 30'],['Boyas de Puertos del Estado','Viento y corriente medidos','No','2021','81 % con las de SOCIB','Unas 3 h','Mahón, Dragonera, Valencia y otras cuatro'],
 ['SOCIB SAPO 1,5 km','Ola','3 días','2019','45 %','5,5 h','22 de 729'],['MFWAM 9 km','Ola','10 días','Sept. 2021','100 %','12,1 h','1 de 187']],[15,11,10,15,8,20,21])
p.texto('SOCIB y ola SAPO: 2026 entero. Los demás: desde el 28 de septiembre, que es lo que se conserva pasada a pasada. «Antes de» es el plazo que cumple el 95 % de las pasadas. El radar, con cinco meses de 2026 (del 37 % en julio al 79 % en diciembre).',p.pequeno)
p.texto('Los huecos, y qué hace GARBÍ',p.h2)
p.tabla(['Hueco visto','Antes','Ahora'],[
 ['SOCIB sin pasada un día (4 de junio, 20 de julio, 22 de diciembre)','Se perdía SOCIB en todo el caso','Ese día sale de la previsión de la víspera, o de dos días antes'],
 ['SOCIB sin ficheros nuevos del 25 de marzo al 9 de abril, según su catálogo (o los rehízo después)','Entraba SMOC','Igual: entra SMOC, que llega a 10 días'],
 ['SMOC sin pasada 4 días, del 19 al 23 de octubre','Seguía la anterior','Igual: su previsión lo aguanta'],
 ['Caso de hace más de 6 días','No se podía calcular','Viento desde 1940 y corriente desde 1987, delante y atrás'],
 ['Una fuente se retrasa o no responde','Se veía al calcular','Aviso en pantalla antes de calcular, con la última pasada de cada una']],[38,24,38])
p.partes.append(PageBreak()); p.texto('MEDSEA, recién añadido',p.h2)
p.texto('Corriente de Copernicus hecha para el Mediterráneo. Comparada con boyas a la deriva de abril a junio de 2026 (1558 tramos de 3 h), es el modelo que más acierta. Acertar es fallar 0,3 nudos o menos.')
p.cifras([('SOCIB solo','42 %'),('SMOC solo','44 %'),('MEDSEA solo','52 %'),('Los tres juntos','59 %')])
p.texto('Donde mide el radar de Ibiza, el radar acierta el 79 % y MEDSEA el 62 %. Es una sola primavera, y a MEDSEA y SMOC se les compara ya corregidos con datos, mientras que SOCIB va como previsión: falta medir cuánto acierta MEDSEA a 24 y 48 horas vista.',p.pequeno)
p.texto('Qué abrir para tener más',p.h2)
p.tabla(['Fuente','Qué aporta','Qué hace falta'],[
 ['Corrientes costeras de Puertos del Estado: Palma, Ibiza y Mahón','Malla de unos 300 m a 600 m, 3 días de previsión, archivo desde 2022. Cubren un 11 % del mar, el más cercano a puerto','Nada: se abre sin clave. Falta añadirlo y comprobarlo con boyas'],
 ['Ola de Baleares de Puertos del Estado','Segunda opinión de la ola fina, archivo desde 2018','Nada: se abre sin clave'],
 ['Viento HARMONIE 2,5 km de Puertos del Estado','Un modelo fino que no es de Météo-France: hoy AROME y ARPEGE son de la misma casa','Usuario y contraseña'],
 ['Más radares: Delta del Ebro y Cataluña','Ya se ven como contraste. El del Ebro no mejora la previsión, así que no entra en el cálculo','Más tramos con boyas para comprobar el de Cataluña'],
 ['HYCOM','Otra corriente, independiente de las europeas','Nada: ya se ha podido leer']],[30,43,27])
p.texto('El mareógrafo de Mallorca (Puertos del Estado) también se abre, pero mide el nivel del mar dentro del puerto y no sirve para la deriva.',p.pequeno)
p.texto('Sin medir: si cada fichero estaba en el servidor en el momento justo en que decía. Las horas son las de su última escritura.',p.pequeno)
open(sys.argv[1],'wb').write(p.bytes())
