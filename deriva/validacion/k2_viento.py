"""ERA5 de los meses en que derivaban las boyas."""
from campos import *; from omfiles import OmFileReader
i0,i1=int((37+90)*4),int((42.25+90)*4); j0,j1=int(178.5*4),int(185.75*4); h=lambda *a:int((datetime(*a)-E0).total_seconds()//3600)
TR=[('2018','year_2018',h(2018,1,1),h(2018,11,14),h(2018,12,25))]+[(y,f'chunk_{k}',k*504,k*504,(k+1)*504) for y,a,b in (('2023',h(2023,4,25),h(2023,10,1)),('2026',h(2026,4,14),h(2026,7,5))) for k in range(a//504,b//504+1)]
def uno(x):
    y,n,b,a,z=x; r=[]
    for c in 'uv':
        u=f'https://openmeteo.s3.amazonaws.com/data/copernicus_era5/wind_{c}_component_10m/{n}.om'; r.append(np.moveaxis(OmFileReader.from_fsspec(D._fichero(u),u)[i0:i1,j0:j1,a-b:z-b],2,0).astype('f4')/KT)
    return y,a,r
with ThreadPoolExecutor(6) as p: R=list(p.map(uno,TR))
o={}
for y in ('2018','2023','2026'):
    q=sorted([x for x in R if x[0]==y],key=lambda x:x[1]); o[y+'h']=q[0][1]; o[y+'u'],o[y+'v']=(np.concatenate([x[2][k] for x in q]) for k in (0,1)); print(y,o[y+'u'].shape,np.isfinite(o[y+'u']).mean())
np.savez(V+'era5.npz',la=np.arange(i0,i1)/4-90,lo=np.arange(j0,j1)/4-180,**o)
