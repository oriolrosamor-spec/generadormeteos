"""Por dónde se va por mar de un sitio a otro: los puntos en los que hay que virar para no cruzar tierra. Para repartir una travesía, no para navegar.

El Manual SAR pone un dátum al principio de la derrota, otro al final y uno en cada punto de giro: esto son los puntos de giro.
"""
from functools import lru_cache

import numpy as np

MALLA = 0.05            # grados: 3 mn. El estrecho de Gibraltar cabe
HOLGURA = 1.0           # grados de más alrededor de los dos extremos
PEGADO = 4.0            # lo que cuesta una milla pegada a tierra, para doblar los cabos con resguardo
PUERTO_MN = 4           # lo que se sale de un puerto o una ría no cuenta como cruzar tierra


def _tierra(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    return np.asarray(get_mask().contains_many(np.atleast_1d(lon).astype(float), np.atleast_1d(lat).astype(float)))


def millas(a, b):
    return float(60 * np.hypot(b[0] - a[0], (b[1] - a[1]) * np.cos(np.radians((a[0] + b[0]) / 2))))


def libre(a, b):
    """Si se puede ir derecho, sin contar lo que se tarda en salir de un puerto y entrar en el otro."""
    d = millas(a, b)
    n = max(int(d / 0.4), 2)
    f = np.linspace(0, 1, n + 1)
    f = f[(f * d > PUERTO_MN) & ((1 - f) * d > PUERTO_MN)]
    return not len(f) or not _tierra(a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])).any()


@lru_cache(maxsize=64)
def giros(a, b, holgura=HOLGURA):
    """((lat, lon), …) de los puntos de giro entre `a` y `b`, sin ellos; () si se va derecho. ValueError si no hay paso por mar."""
    if libre(a, b):
        return ()
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    lats, lons = (np.arange(np.floor(min(x) - holgura), np.ceil(max(x) + holgura) + MALLA / 2, MALLA) for x in zip(a, b))
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    tierra = _tierra(la.ravel(), lo.ravel()).reshape(la.shape)
    from scipy.ndimage import binary_dilation
    coste = np.where(binary_dilation(tierra, np.ones((3, 3))), PEGADO, 1.0)
    n, (nf, nc) = np.arange(la.size).reshape(la.shape), la.shape
    de, a_, pesos = [], [], []
    for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)):
        x = (slice(0, nf - di), slice(max(0, -dj), nc - max(0, dj)))
        y = (slice(di, nf), slice(max(0, dj), nc + min(0, dj)))
        mar = ~tierra[x] & ~tierra[y]
        d = 60 * MALLA * np.hypot(di, dj * np.cos(np.radians(la[x])))
        de.append(n[x][mar]); a_.append(n[y][mar]); pesos.append((d * (coste[x] + coste[y]) / 2)[mar])
    red = coo_matrix((np.concatenate(pesos), (np.concatenate(de), np.concatenate(a_))), (la.size, la.size)).tocsr()

    def boca(p):
        """La casilla de mar más próxima que no sea una charca."""
        d = np.hypot(la - p[0], (lo - p[1]) * np.cos(np.radians(p[0])))
        d[tierra | (coste > 1) & (d < 0)] = np.inf
        return np.argsort(d, axis=None)[:12]
    llegada = boca(b)
    for i in boca(a):
        dist, antes = dijkstra(red, False, int(i), return_predecessors=True)
        fin = llegada[np.isfinite(dist[llegada])]
        if len(fin) and np.isfinite(dist).sum() > 200:
            break
    else:
        if holgura < 4:
            return giros(a, b, 4.0)
        raise ValueError("No encuentro por dónde ir por mar entre esos dos sitios")
    k, paso = int(fin[0]), []
    while k >= 0 and k != i:
        paso.append((float(la.flat[k]), float(lo.flat[k])))
        k = antes[k]
    paso.append((float(la.flat[int(i)]), float(lo.flat[int(i)])))
    paso = [a, *paso[::-1], b]
    # Se quitan los que sobran: de cada uno, lo más lejos que se ve sin tierra en medio.
    salida, k = [], 0
    while k < len(paso) - 1:
        j = len(paso) - 1
        while j > k + 1 and not libre(paso[k], paso[j]):
            j -= 1
        salida.append(paso[j]); k = j
    return tuple((round(x, 4), round(y, 4)) for x, y in salida[:-1])


def largo(a, b):
    """Millas por mar."""
    p = (a, *giros(a, b), b)
    return sum(map(millas, p, p[1:]))
