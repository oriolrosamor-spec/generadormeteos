import numpy as np; V=__import__('os').path.join(__import__('os').environ['DERIVA_VALIDACION'],''); s=np.load(V+'z1.npy'); Hs=(6,12,24,48)
q=np.where(s[:,0]==2026,s[:,3],s[:,4]); ok=np.isfinite(q); s=s[ok]; q=np.digitize(q[ok],(.3,.4)); y,dia,h=s[:,0],s[:,1],s[:,2]
def pol(tr,te,col,meta):
    """Factor por grupo ajustado en tr; en te: aciertos y area por horizonte."""
    out={}
    for n,g in (('hoy',None),('por tiempo',lambda m:np.zeros(len(q),int)),('tiempo y calidad',lambda m:q)):
        f=np.ones(len(q))
        if g:
            G=g(None)
            for t in Hs:
                for k in np.unique(G):
                    a=tr&(h==t)&(G==k); b=te&(h==t)&(G==k)
                    if a.any(): f[b]=np.percentile(s[a,col],meta)
        out[n]=[(100*(s[te&(h==t),col]<=f[te&(h==t)]).mean(),(s[te&(h==t),col+2]*f[te&(h==t)]**2).mean()) for t in Hs]
    return out
for col,nom,meta in ((6,'amplia',90),(7,'iamsar',75)):
    for a,b in ((2026,2023),(2023,2026)):
        print(nom,'ajuste',a,'prueba',b); [print(f'   {k:18}',*[f'{x:.0f}% {z:.0f}mn2 |' for x,z in v]) for k,v in pol(y==a,y==b,col,meta).items()]
# misma superficie media: ¿cuántos aciertos? (factor por tiempo comun vs por calidad, reescalados a igual area)
for a,b in ((2026,2023),(2023,2026)):
    for t in Hs:
        tr,te=(y==a)&(h==t),(y==b)&(h==t); fq=np.array([np.percentile(s[tr&(q==k),6],90) for k in range(3)])[q[te]]; A=s[te,8]; o=[]
        for obj in (.5,1,1.5): c=np.sqrt(obj*A.mean()/(A*fq**2).mean()); u=np.sqrt(obj); o.append(f'area x{obj}: igual {100*(s[te,6]<=u).mean():.0f}% calidad {100*(s[te,6]<=c*fq).mean():.0f}%')
        print(a,'->',b,t,'h',*o)
