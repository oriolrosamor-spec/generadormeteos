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


MUELLE_MN = 0.6         # lo único que puede ir sobre tierra: del punto que se da como puerto al agua


def seco(a, b):
    """Si el tramo cruza tierra, sin contar lo pegado a sus dos extremos."""
    d = millas(a, b)
    f = np.linspace(0, 1, max(int(d / 0.08), 2) + 1)
    f = f[(f * d > MUELLE_MN) & ((1 - f) * d > MUELLE_MN)]
    return bool(len(f) and _tierra(a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])).any())


@lru_cache(maxsize=256)
def _de_puerto(p, q):
    """Por dónde se sale de `p` hasta `q`, los dos cerca: [p, …, q] por el agua, con malla fina y sin arrimarse a las piedras. None si no hay paso."""
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    malla = 0.003
    for margen in (0.08, 0.25):
        lats, lons = (np.arange(min(x) - margen, max(x) + margen, malla) for x in zip(p, q))
        la, lo = np.meshgrid(lats, lons, indexing="ij")
        mar = ~_tierra(la.ravel(), lo.ravel()).reshape(la.shape)
        coseno = np.cos(np.radians(lats.mean()))
        precio = np.interp(distance_transform_edt(mar, sampling=(60 * malla, 60 * malla * coseno)), (0, .2, .5), (4, 2, 1))
        n, (nf, nc) = np.arange(la.size).reshape(la.shape), la.shape
        de, a_, pesos = [], [], []
        for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
            x = (slice(0, nf - di), slice(max(0, -dj), nc - max(0, dj)))
            y = (slice(di, nf), slice(max(0, dj), nc + min(0, dj)))
            ok = mar[x] & mar[y]
            de.append(n[x][ok]); a_.append(n[y][ok]); pesos.append((np.hypot(di, dj * coseno) * (precio[x] + precio[y]))[ok])
        red = coo_matrix((np.concatenate(pesos), (np.concatenate(de), np.concatenate(a_))), (la.size, la.size)).tocsr()
        r = np.where(mar, np.hypot(la - q[0], (lo - q[1]) * coseno), np.inf)
        dist, antes = dijkstra(red, False, int(r.argmin()), return_predecessors=True)
        r = np.where(np.isfinite(dist).reshape(la.shape), np.hypot(la - p[0], (lo - p[1]) * coseno), np.inf)
        k = int(r.argmin())
        if r.min() * 60 > MUELLE_MN + .4:
            continue
        camino = [p]
        while k >= 0:
            camino.append((float(la.flat[k]), float(lo.flat[k]))); k = antes[k]
        camino.append(q)
        salida, k = [p], 0
        while k < len(camino) - 1:
            k = next((j for j in range(len(camino) - 1, k + 1, -1) if not seco(camino[k], camino[j])), k + 1)
            salida.append(camino[k])
        return salida
    return None


def _por_agua(camino):
    """La derrota sin tramos que crucen tierra: los que salen de un puerto o entran en él se rehacen bordeando la costa."""
    salida = [camino[0]]
    for p, q in zip(camino, camino[1:]):
        medio = []
        if seco(p, q):
            d = millas(p, q)
            f = np.linspace(0, 1, max(int(d / 0.1), 2) + 1)
            pisa = f[_tierra(p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1]))] * d
            en = lambda x: tuple(float(u + (v - u) * x / d) for u, v in zip(p, q))
            # Solo se rehace el trozo de cada extremo; el centro del tramo ya iba por mar.
            ini, fin = pisa[pisa < d / 2], pisa[pisa >= d / 2]
            if d < 14:
                medio = (_de_puerto(p, q) or [p, q])[1:-1]
            else:
                if len(ini):
                    medio += (_de_puerto(p, en(ini.max() + 1)) or [p])[1:]
                if len(fin):
                    medio += (_de_puerto(q, en(fin.min() - 1)) or [q])[:0:-1]
        salida += [*medio, q]
    return salida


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
def giros(a, b, holgura=HOLGURA, cerrado=None, navega=""):
    """((lat, lon), …) de los puntos de giro entre `a` y `b`, sin ellos; () si se va derecho. ValueError si no hay paso por mar."""
    if navega:
        return _giros_costa(a, b, holgura, cerrado, navega)
    if not cerrado and libre(a, b):
        return tuple((round(x, 4), round(y, 4)) for x, y in _por_agua([a, b])[1:-1])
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
    return tuple((round(x, 4), round(y, 4)) for x, y in _por_agua([a, *salida])[1:-1])


# Cómo se navega según la embarcación. Cifras propias, de partida, hasta tener trazas AIS: (millas a la costa, lo que cuesta cada milla ahí).
NAVEGA = {"cabotaje": ((0, 0.3, 0.6, 1, 4, 8, 15), (40, 20, 5, 1, 1, 1.15, 1.25)),        # a la vista de la costa, sin pegarse a las rocas
          "altura": ((0, 1, 1.5, 3, 5, 8), (80, 40, 12, 2.2, 1.15, 1))}                       # un buque: nunca a menos de una milla y, si puede, a cinco o más
MINIMO_MN = {"cabotaje": 0.25, "altura": 1.0}
LIBRE_MN = 5            # alrededor de los dos puertos no se exige distancia


@lru_cache(maxsize=24)
def _a_costa(sur, norte, oeste, este, malla):
    """(lats, lons, millas a la costa más próxima, 0 en tierra) de un rectángulo."""
    from scipy.ndimage import distance_transform_edt
    lats, lons = np.arange(sur, norte + malla / 2, malla), np.arange(oeste, este + malla / 2, malla)
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    tierra = _tierra(la.ravel(), lo.ravel()).reshape(la.shape)
    if not tierra.any():
        return lats, lons, np.full(la.shape, 99.0)
    return lats, lons, distance_transform_edt(~tierra, sampling=(60 * malla, 60 * malla * np.cos(np.radians((sur + norte) / 2))))


def a_costa(lat, lon):
    """Millas a la costa de cada punto, con un error de media milla."""
    from scipy.ndimage import map_coordinates
    lat, lon = np.atleast_1d(lat).astype(float), np.atleast_1d(lon).astype(float)
    caja = (np.floor(lat.min() - .25), np.ceil(lat.max() + .25), np.floor(lon.min() - .25), np.ceil(lon.max() + .25))
    lats, lons, d = _a_costa(*map(float, caja), 0.01 if (caja[1] - caja[0]) * (caja[3] - caja[2]) <= 20 else 0.025)
    return map_coordinates(d, [(lat - lats[0]) / (lats[1] - lats[0]), (lon - lons[0]) / (lons[1] - lons[0])], order=1, mode="nearest")


def _giros_costa(a, b, holgura, cerrado, navega):
    """Como `giros`, eligiendo la distancia a la costa que lleva cada clase de embarcación."""
    from scipy.ndimage import map_coordinates
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    sur, norte, oeste, este = (float(x) for x in (np.floor((min(a[0], b[0]) - holgura) * 2) / 2, np.ceil((max(a[0], b[0]) + holgura) * 2) / 2, np.floor((min(a[1], b[1]) - holgura) * 2) / 2, np.ceil((max(a[1], b[1]) + holgura) * 2) / 2))
    area = (norte - sur) * (este - oeste)
    malla = 0.0125 if area < 12 else 0.02 if area < 40 else 0.035
    lats, lons, d = _a_costa(sur, norte, oeste, este, malla)
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    precio = np.interp(d, *NAVEGA[navega])
    for p in (a, b):            # de un puerto se sale como se puede
        r = np.hypot(la - p[0], (lo - p[1]) * np.cos(np.radians(p[0]))) * 60
        precio = np.where(r < LIBRE_MN, np.minimum(precio, 1.5), precio)
    tierra = d <= 0
    if cerrado:
        (y1, x1), (y2, x2) = cerrado
        for f in np.linspace(-0.05, 1.05, 200):
            tierra = tierra | (np.hypot(la - (y1 + f * (y2 - y1)), (lo - (x1 + f * (x2 - x1))) * 0.77) < max(1.5 * malla, .02))
    n, (nf, nc) = np.arange(la.size).reshape(la.shape), la.shape
    de, a_, pesos = [], [], []
    for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)):
        x = (slice(0, nf - di), slice(max(0, -dj), nc - max(0, dj)))
        y = (slice(di, nf), slice(max(0, dj), nc + min(0, dj)))
        mar = ~tierra[x] & ~tierra[y]
        cerca = np.flatnonzero((mar & (np.minimum(d[x], d[y]) < 180 * malla)).ravel())     # que los extremos sean mar no basta: puede haber un cabo en medio
        for f in (.25, .5, .75):
            (la0, lo0), (la1, lo1) = (la[x].ravel()[cerca], lo[x].ravel()[cerca]), (la[y].ravel()[cerca], lo[y].ravel()[cerca])
            mar.ravel()[cerca[_tierra(la0 + f * (la1 - la0), lo0 + f * (lo1 - lo0))]] = False
        largo_ = 60 * malla * np.hypot(di, dj * np.cos(np.radians(la[x])))
        de.append(n[x][mar]); a_.append(n[y][mar]); pesos.append((largo_ * (precio[x] + precio[y]) / 2)[mar])
    red = coo_matrix((np.concatenate(pesos), (np.concatenate(de), np.concatenate(a_))), (la.size, la.size)).tocsr()

    def boca(p):
        r = np.hypot(la - p[0], (lo - p[1]) * np.cos(np.radians(p[0])))
        r[tierra] = np.inf
        return np.argsort(r, axis=None)[:12]
    llegada = boca(b)
    for i in map(int, boca(a)):
        dist, antes = dijkstra(red, False, i, return_predecessors=True)
        fin = llegada[np.isfinite(dist[llegada])]
        if len(fin) and np.isfinite(dist).sum() > 200:
            break
    else:
        if holgura < 4:
            return _giros_costa(a, b, 4.0, cerrado, navega)
        raise ValueError("No encuentro por dónde ir por mar entre esos dos sitios")
    k, paso = int(fin[0]), []
    while k != i:
        paso.append((float(la.flat[k]), float(lo.flat[k])))
        k = antes[k]
    paso = [a, (float(la.flat[i]), float(lo.flat[i])), *paso[::-1], b]

    def coste(p, q):
        """Lo que cuesta ir derecho; infinito si toca tierra o pasa más cerca de lo que debe."""
        t = np.linspace(0, 1, max(int(millas(p, q) / 0.3), 2) + 1)
        y, x = p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])
        puerto = np.minimum(*(np.hypot(y - c[0], (x - c[1]) * .77) * 60 for c in (a, b)))
        if _tierra(y, x)[puerto > PUERTO_MN].any() or cerrado and _cruza(p, q, *cerrado):
            return np.inf
        ij = [(y - sur) / malla, (x - oeste) / malla]
        v = np.where(puerto < LIBRE_MN, 1.5, np.interp(map_coordinates(d, ij, order=1, mode="nearest"), *NAVEGA[navega]))
        return float((v[1:] + v[:-1]).sum() / 2 * millas(p, q) / (len(t) - 1))
    tramos = np.r_[0, np.cumsum([min(coste(p, q), 50) for p, q in zip(paso, paso[1:])])]
    salida, k = [], 0
    while k < len(paso) - 1:
        # El más lejano al que se va derecho sin que cueste más que bordear: con holgura, para que no salga un viraje por milla.
        j = next((j for j in range(len(paso) - 1, k + 1, -1) if coste(paso[k], paso[j]) <= 1.03 * (tramos[j] - tramos[k]) + 0.3), k + 1)
        salida.append(paso[j]); k = j
    return tuple((round(x, 4), round(y, 4)) for x, y in _por_agua([a, *salida])[1:-1])


def _cruza(a, b, c, d):
    """Si el tramo a-b corta al c-d."""
    lado = lambda p, q, r: (q[1] - p[1]) * (r[0] - p[0]) - (q[0] - p[0]) * (r[1] - p[1])
    return lado(a, b, c) * lado(a, b, d) < 0 and lado(c, d, a) * lado(c, d, b) < 0


def _largo(p):
    return sum(map(millas, p, p[1:]))


def _pasa(p):
    return [x for x in PASOS if any(_cruza(a, b, *x[1]) for a, b in zip(p, p[1:]))]


def _separadas(una, otra, mn=8):
    """Si en algún punto se apartan de verdad: un rodeo a la salida del puerto no es otra ruta."""
    a, b = (np.concatenate([np.linspace(p, q, max(int(millas(p, q)), 2)) for p, q in zip(c, c[1:])]) for c in (una, otra))
    d = np.hypot(a[:, None, 0] - b[None, :, 0], (a[:, None, 1] - b[None, :, 1]) * .77) * 60
    return max(d.min(0).max(), d.min(1).max()) > mn


def _lados(una, otra):
    """(«por el norte de Mallorca», «por el sur de Mallorca») si cada ruta deja la isla por un lado; None si no."""
    def corta(c, lon):
        return next((p[0] + (lon - p[1]) / (q[1] - p[1]) * (q[0] - p[0]) for p, q in zip(c, c[1:]) if p[1] != q[1] and min(p[1], q[1]) <= lon <= max(p[1], q[1])), None)
    for isla, lat, lon in (("Mallorca", 39.6, 2.95), ("Menorca", 39.97, 4.05), ("Ibiza", 38.98, 1.42)):
        x, y = corta(una, lon), corta(otra, lon)
        if x is not None and y is not None and (x > lat) != (y > lat):
            return tuple(f"por el {'norte' if z > lat else 'sur'} de {isla}" for z in (x, y))
    return None


@lru_cache(maxsize=64)
def rutas(a, b, navega=""):
    """[(nombre, giros)]: la más corta y, si hay otra casi igual por fuera de un canal, también. A cuál de las dos fue no se sabe."""
    mejor = giros(a, b, navega=navega)
    camino = (a, *mejor, b)
    pasa = _pasa(camino)
    hechas = [(" y ".join(x[0] for x in pasa), mejor)]
    for _, canal, fuera in pasa:
        try:
            otra = giros(a, b, HOLGURA, canal, navega)
        except ValueError:
            continue
        p = (a, *otra, b)
        suyos = _pasa(p)
        if canal not in [x[1] for x in suyos] and _separadas(camino, p) and _largo(p) <= max(OTRO_PASO * _largo(camino), _largo(camino) + IGUALES_MN.get(navega, 2)) and all(libre(x, y, False) for x, y in zip(p, p[1:])):
            lados = not suyos and fuera.startswith("sin") and _lados(camino, p)
            return [(lados[0], mejor), (lados[1], otra)] if lados else [*hechas, (" y ".join(x[0] for x in suyos) or fuera, otra)]
    return hechas


# Millas de diferencia con las que dos rutas se dan por iguales: las del CCS Palma para embarcación menor y para mercante.
IGUALES_MN = {"cabotaje": 2, "altura": 5}


def parte_otra(a, b, dos, navega=""):
    """Qué parte va por la segunda ruta: la mitad si son casi iguales; si es más larga, cada vez menos, hasta una quinta parte en el límite del 10 %."""
    una, otra = (_largo((a, *g, b)) for _, g in dos)
    igual, tope = IGUALES_MN.get(navega, 2), una * (OTRO_PASO - 1)
    sobra = abs(otra - una)
    menos = 0.5 if sobra <= igual else 0.5 - 0.3 * min((sobra - igual) / max(tope - igual, 0.1), 1)
    return round(menos if otra >= una else 1 - menos, 2)


def largo(a, b, navega=""):
    """Millas por mar."""
    return _largo((a, *giros(a, b, navega=navega), b))
