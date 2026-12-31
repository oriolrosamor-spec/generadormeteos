"""Última semana: cuánto falla cada modelo de viento en las boyas y si lo que falla ahora anuncia lo que fallará después."""
import sys,time,pickle; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import numpy as np; from datetime import datetime,timedelta,timezone; from concurrent.futures import ThreadPoolExecutor
from deriva import datos as D
n=datetime.now(timezone.utc).replace(tzinfo=None,minute=0,second=0,microsecond=0); a=time.time()
b=D.descargar_boyas(n-timedelta(days=6)+timedelta(hours=7),n); print([(x.nombre,x.altura_m,len(x.viento),x.ultima.isoformat()) for x in b],round(time.time()-a,1),'s'); a=time.time()
with ThreadPoolExecutor(24) as h: C={k:D.descargar(m,D.VIENTO,n-timedelta(days=6)+timedelta(hours=1),n+timedelta(hours=1),39.4,2.0,h) for k,m in D.FUENTES['viento'].items()}
print({k:(c.tiempos[0].isoformat(),len(c.tiempos)) if c else None for k,c in C.items()},round(time.time()-a,1),'s'); pickle.dump((b,C),open(__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],'bv.pkl'),'wb'))
