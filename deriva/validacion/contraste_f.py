import numpy as np
def bil(y,x,z,a,b):
    if not(y[0]<=a<=y[-1] and x[0]<=b<=x[-1]): return np.nan
    i,j=max(np.searchsorted(y,a)-1,0),max(np.searchsorted(x,b)-1,0); f,g=(a-y[i])/(y[i+1]-y[i]),(b-x[j])/(x[j+1]-x[j]); s=z[i:i+2,j:j+2]; w=np.outer([1-f,f],[1-g,g]); ok=np.isfinite(s)
    return (np.where(ok,s,0)*w).sum()/w[ok].sum() if w[ok].sum()>.6 else np.nan
