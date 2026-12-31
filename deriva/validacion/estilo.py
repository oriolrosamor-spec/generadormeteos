import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]))
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, numpy as np
from matplotlib import font_manager as fm
from pathlib import Path
for f in (Path(__file__).resolve().parents[1]/'fuentes').glob('*.ttf'): fm.fontManager.addfont(str(f))
plt.rcParams.update({'font.family':'Inter','font.size':10,'axes.edgecolor':'#c3c2b7','text.color':'#0b0b0b','axes.labelcolor':'#52514e','xtick.color':'#52514e','ytick.color':'#52514e','axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold','axes.titlelocation':'left'})
def costa(ax,la0,la1,lo0,lo1,n=700):
    from opendrift.readers.reader_global_landmask import get_mask
    la,lo=np.linspace(la0,la1,n),np.linspace(lo0,lo1,n); a,o=np.meshgrid(la,lo,indexing='ij')
    m=get_mask().contains_many(o.ravel(),a.ravel()).reshape(a.shape).astype(float)
    ax.set_facecolor('#eef4f9'); ax.contourf(lo,la,m,levels=[.5,2],colors=['#ddd6c4'],zorder=1); ax.contour(lo,la,m,levels=[.5],colors=['#9b9178'],linewidths=.6,zorder=1)
    ax.set_xlim(lo0,lo1); ax.set_ylim(la0,la1); ax.set_aspect(1/np.cos(np.radians((la0+la1)/2)))
    for s in ax.spines.values(): s.set_visible(True)
