"""Cuánto cambia la zona amplia por objeto, hacia delante y hacia atrás, con el error del viento de antes y el de ahora. Viento 15 kt, corriente 0,3 kt."""
import sys,warnings; warnings.filterwarnings('ignore'); sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from datetime import datetime,timezone; from deriva.caso import Caso,Ajustes,Serie; from deriva.motor import calcular
for o in ('persona','balsa con lastre','balsa sin lastre','kayak','velero'):
    for at in (False,True):
        f=lambda e,m:[(round(h.amplia.area_mn2),round(h.prioritaria.area_mn2)) for h in calcular(Caso(39,3.9,datetime(2026,6,1,tzinfo=timezone.utc),(o,),Serie.constante(270,15),Serie.constante(45,.3),ajustes=Ajustes(horizontes_h=(6,24,48,72),particulas=1500,costa=False,hacia_atras=at,metodos=('montecarlo',),error_viento_kt=e,memoria_viento_h=m))).horizontes]
        a,b,c=f(3,0),f(3.5,8),f(0,8); print(o,'atrás' if at else 'delante','antes',a,'ahora',b,'sin error de viento',[x[0] for x in c],flush=True)
