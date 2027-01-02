"""Por dónde se va por mar de un sitio a otro: los puntos en los que hay que virar para no cruzar tierra. Para repartir una travesía, no para navegar.

El Manual SAR pone un dátum al principio de la derrota, otro al final y uno en cada punto de giro: esto son los puntos de giro.
"""
from functools import lru_cache

import numpy as np

MALLA = 0.05            # grados: 3 mn. El estrecho de Gibraltar cabe
HOLGURA = 1.0           # grados de más alrededor de los dos extremos
PEGADO = 4.0            # lo que cuesta una milla pegada a tierra, para doblar los cabos con resguardo
RESGUARDO_MN = 4        # a lo que se pasa de los cabos y las islas; cerca de los dos puertos, menos
OTRO_PASO = 1.10        # una segunda ruta cuenta si es, como mucho, un 10 % más larga
# Canales entre islas: (nombre, de un cabo al otro, cómo se dice la ruta que no lo usa)
PASOS = (("por el canal de Menorca", ((39.72, 3.46), (40.00, 3.83)), "por el este de Menorca"), ("por el canal de Mallorca", ((39.58, 2.33), (39.02, 1.63)), "sin pasar por el canal de Mallorca"),
         ("por el canal de Ibiza", ((38.95, 1.20), (38.73, 0.22)), "por fuera de Ibiza"), ("por los Freus", ((38.87, 1.42), (38.78, 1.43)), "por fuera de Formentera"),
         ("por el estrecho de Bonifacio", ((41.38, 9.18), (41.22, 9.20)), "sin pasar por Bonifacio"))
PUERTO_MN = 4           # lo que se sale de un puerto o una ría no cuenta como cruzar tierra


def _tierra(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    return np.asarray(get_mask().contains_many(np.atleast_1d(lon).astype(float), np.atleast_1d(lat).astype(float)))


def millas(a, b):
    return float(60 * np.hypot(b[0] - a[0], (b[1] - a[1]) * np.cos(np.radians((a[0] + b[0]) / 2))))


def libre(a, b, resguardo=True):
    """Si se puede ir derecho, sin contar lo que se tarda en salir de un puerto y entrar en el otro."""
    d = millas(a, b)
    n = max(int(d / 0.4), 2)
    f = np.linspace(0, 1, n + 1)
    f = f[(f * d > PUERTO_MN) & ((1 - f) * d > PUERTO_MN)]
    if not len(f):
        return True
    la, lo = a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])
    if _tierra(la, lo).any():
        return False
    # El resguardo se abre poco a poco desde cada puerto.
    r = np.minimum(RESGUARDO_MN, np.maximum(np.minimum(f, 1 - f) * d - PUERTO_MN, 0) / 2) if resguardo else 0 * f
    coseno = np.cos(np.radians(la))
    x, y = (b[1] - a[1]) * coseno.mean(), b[0] - a[0]
    u, v = y / np.hypot(x, y), -x / np.hypot(x, y)
    return not resguardo or not any(_tierra(la + k * r * v / 60, lo + k * r * u / 60 / coseno).any() for k in (-1, -.5, .5, 1))


@lru_cache(maxsize=64)
def giros(a, b, holgura=HOLGURA, cerrado=None):
    """((lat, lon), …) de los puntos de giro entre `a` y `b`, sin ellos; () si se va derecho. ValueError si no hay paso por mar."""
    if not cerrado and libre(a, b):
        return ()
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    lats, lons = (np.arange(np.floor(min(x) - holgura), np.ceil(max(x) + holgura) + MALLA / 2, MALLA) for x in zip(a, b))
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    tierra = _tierra(la.ravel(), lo.ravel()).reshape(la.shape)
    from scipy.ndimage import binary_dilation
    coste = np.where(binary_dilation(tierra, np.ones((3, 3))), PEGADO, 1.0)
    lejos = binary_dilation(tierra, np.ones((5, 5)))
    coste = np.where((coste == 1) & lejos, 1.4, coste)
    if cerrado:             # se tapa un canal para ver por dónde se iría sin él
        (y1, x1), (y2, x2) = cerrado
        for f in np.linspace(-0.05, 1.05, 60):
            tierra |= np.hypot(la - (y1 + f * (y2 - y1)), (lo - (x1 + f * (x2 - x1))) * 0.77) < 1.3 * MALLA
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
            return giros(a, b, 4.0, cerrado)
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
        while j > k + 1 and not (libre(paso[k], paso[j]) and not (cerrado and _cruza(paso[k], paso[j], *cerrado))):
            j -= 1
        salida.append(paso[j]); k = j
    return tuple((round(x, 4), round(y, 4)) for x, y in salida[:-1])


def _cruza(a, b, c, d):
    """Si el tramo a-b corta al c-d."""
    lado = lambda p, q, r: (q[1] - p[1]) * (r[0] - p[0]) - (q[0] - p[0]) * (r[1] - p[1])
    return lado(a, b, c) * lado(a, b, d) < 0 and lado(c, d, a) * lado(c, d, b) < 0


def _largo(p):
    return sum(map(millas, p, p[1:]))


def _pasa(p):
    return [x for x in PASOS if any(_cruza(a, b, *x[1]) for a, b in zip(p, p[1:]))]


@lru_cache(maxsize=64)
def rutas(a, b):
    """[(nombre, giros)]: la más corta y, si hay otra casi igual por fuera de un canal, también. A cuál de las dos fue no se sabe."""
    mejor = giros(a, b)
    camino = (a, *mejor, b)
    pasa = _pasa(camino)
    hechas = [(" y ".join(x[0] for x in pasa), mejor)]
    for _, canal, fuera in pasa:
        try:
            otra = giros(a, b, HOLGURA, canal)
        except ValueError:
            continue
        p = (a, *otra, b)
        suyos = _pasa(p)
        if canal not in [x[1] for x in suyos] and _largo(p) <= OTRO_PASO * _largo(camino) and all(libre(x, y, False) for x, y in zip(p, p[1:])):
            return [*hechas, (" y ".join(x[0] for x in suyos) or fuera, otra)]
    return hechas


def largo(a, b):
    """Millas por mar."""
    return _largo((a, *giros(a, b), b))
