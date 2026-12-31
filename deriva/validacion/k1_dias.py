"""Corriente WMOP de cada día en que derivaba alguna boya: las 24 primeras horas de su propia pasada, como la usa el motor hacia atrás."""
from campos import *
W=V+'dia/'
def dias():
    s=set()
    for x in B_:
        m=(x[3]>37.7)&(x[3]<41.5)&(x[4]>-.9)&(x[4]<4.9); s|={int(d) for d in np.unique(x[2][m]//86400)}
    return [E0+timedelta(days=d) for d in sorted(s)]
def uno(d):
    f=W+f'{d:%Y%m%d}.npz'
    if os.path.exists(f): return 'ya'
    for _ in range(3):
        try:
            u=f"{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc"; N=8
            s,la,lo=D._opendap(u,(f"ocean_time[0:1:{N-1}]",(N,),">f8"),("lat_uv",(539,),">f8"),("lon_uv",(631,),">f8")); i=np.flatnonzero((la>=B[0])&(la<=B[1])); j=np.flatnonzero((lo>=B[2])&(lo<=B[3])); fo=(N,len(i),len(j)); c=f"[0:1:{N-1}][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]"
            uv=[D._opendap(u,(f"{v}.{v}{c}",fo,">f4"))[0].astype('f4')/KT for v in 'uv']; np.savez(f,s=s,la=la[i].astype(float),lo=lo[j].astype(float),u=uv[0],v=uv[1]); return 'ok'
        except Exception as e: k=repr(e)[:90]
    return k
if __name__=='__main__':
    ds=dias()
    with ThreadPoolExecutor(3) as h: r=list(h.map(uno,ds))
    print(len(ds),{x:r.count(x) for x in set(r)})
