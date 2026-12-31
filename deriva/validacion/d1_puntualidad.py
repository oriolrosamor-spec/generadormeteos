"""A qué hora llegó cada pasada y cuántas faltan. SOCIB, 2026 entero (fecha de su catálogo); lo demás, lo que guarda el archivo de Open-Meteo.
La fecha es la de la última escritura: si un fichero se rehízo después, aquí parece que llegó tarde."""
import sys,re,numpy as np; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2])); from deriva import datos as D, oleaje as O
from datetime import datetime,timedelta,timezone; from concurrent.futures import ThreadPoolExecutor as T
def baja(u):
    for _ in range(3):
        try:
            r=D._sesion().get(u,timeout=20)
            if r.status_code in (200,404): return r.text if r.status_code==200 else ''
        except OSError: pass
    raise OSError(u)
ahora=datetime.now(timezone.utc).replace(tzinfo=None); leer=lambda s:datetime.fromisoformat(s[:19])
def di(n,esp,L):
    d=np.array([(L[t]-t).total_seconds()/3600 for t in esp if t in L]); f=[t for t in esp if t not in L]
    print(f'{n:22} {len(esp)} pasadas, faltan {len(f)}: {[f"{t:%d/%m %H}" for t in f][:12]} | llega a las +{np.median(d):.1f} h (p90 {np.percentile(d,90):.1f}, p95 {np.percentile(d,95):.1f}, máx {d.max():.0f})')
    a,b,m=max(((j-i,i,j) for i,j in zip(sorted(L.values()),sorted(L.values())[1:])),key=lambda x:x[0]); print(f'{"":22} más tiempo sin pasada nueva: {a.total_seconds()/3600:.0f} h ({b:%d/%m %H:%M} a {m:%d/%m %H:%M})')
def socib(n,raiz,patron,horas):
    with T(6) as p: P=list(p.map(lambda m:baja(raiz.replace('/dodsC/','/catalog/')+f'2026/{m:02d}/catalog.xml'),range(1,13)))
    L={datetime.strptime(a[:10],'%Y%m%d%H' if len(a)>8 else '%Y%m%d'):leer(b) for x in P for a,b in re.findall(patron+r'(\d+)\.nc" ID.*?type="modified">([^<]+)',x,re.S)}
    di(n,[datetime(2026,1,1)+timedelta(hours=h) for h in range(0,int((ahora-datetime(2026,1,1)).total_seconds()//3600)-12,horas)],L)
def om(k,m,v):
    ts=[datetime(2026,9,28)+timedelta(hours=h) for h in range(0,int((ahora-datetime(2026,9,28)).total_seconds()//3600)-14,m.ciclo_h)]; ds=sorted({t.date() for t in ts})
    def f(d): 
        x=baja(f'https://openmeteo.s3.amazonaws.com/?list-type=2&prefix=data_run/{m.clave}/{d:%Y/%m/%d}/&max-keys=1000'); o=re.findall(r'<Key>[^<]*/(\d{4})Z/'+v+r'\.om</Key><LastModified>([^<]+)',x)
        if '<IsTruncated>true' in x: o=[z for h in range(0,24,m.ciclo_h) for z in re.findall(r'<Key>[^<]*/(\d{4})Z/'+v+r'\.om</Key><LastModified>([^<]+)',baja(f'https://openmeteo.s3.amazonaws.com/?list-type=2&prefix=data_run/{m.clave}/{d:%Y/%m/%d}/{h:02d}00Z/{v}.om'))]
        return {datetime(d.year,d.month,d.day,int(h[:2])):leer(b) for h,b in o}
    with T(16) as p: L={a:b for x in p.map(f,ds) for a,b in x.items()}
    di(k,ts,L)
socib('Corriente SOCIB',D.WMOP_RAIZ,'roms_wmop_surface_',24); socib('Ola SOCIB',O.SAPO_RAIZ,'sapo_ib_swan_',12)
for k,m,v in (('AROME',D.AROME,D.VIENTO[0]),('ARPEGE',D.ARPEGE,D.VIENTO[0]),('ECMWF',D.ECMWF,D.VIENTO[0]),('SMOC',D.SMOC,D.CORRIENTE[0]),('Ola MFWAM',O.MFWAM,'wave_height')): om(k,m,v)
