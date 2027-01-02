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
    lat, lon = np.atleast_1d(lat).astype(float), np.atleast_1d(lon).astype(float)
    return np.asarray(get_mask().contains_many(lon, lat)) | sin_agua(lat, lon)


# Pasos que la línea de costa da por abiertos y no tienen agua ni para una embarcación: se vadean a pie.
SIN_AGUA = (((38.7725, 1.4345), (38.7775, 1.4325)),)        # es Pas, entre Formentera y s'Espalmador


def sin_agua(lat, lon):
    """Si el punto está en uno de esos pasos, a menos de 0,06 mn de la línea que los cierra."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    en = np.zeros(lat.shape, bool)
    for (a, b), (c, d) in SIN_AGUA:
        k = (lat > min(a, c) - .001) & (lat < max(a, c) + .001) & (lon > min(b, d) - .0013) & (lon < max(b, d) + .0013)
        if k.any():
            f = np.cos(np.radians(a))
            x, y, u, v = (lon[k] - b) * f, lat[k] - a, (d - b) * f, c - a
            t = np.clip((x * u + y * v) / (u * u + v * v), 0, 1)
            en[k] |= np.hypot(x - t * u, y - t * v) * 60 < .06
    return en


def millas(a, b):
    return float(60 * np.hypot(b[0] - a[0], (b[1] - a[1]) * np.cos(np.radians((a[0] + b[0]) / 2))))


# Lo que cuesta cada milla según lo lejos que pasa de tierra, ya con la ruta elegida: de punta a punta se va derecho.
A_RUMBO = {"": ((0, .5, 1, 2), (20, 6, 2, 1)), "cabotaje": ((0, .3, .6, 1, 20, 40), (40, 20, 5, 1, 1, 1.25)), "altura": ((0, .5, 1, 1.5, 3, 5, 8), (600, 80, 40, 12, 2.2, 1.15, 1))}
VIRAJE_MN = 0.3         # lo que cuesta cada viraje: por menos no se quiebra la derrota
CERCA_MN = 1.5          # de un puerto: dentro y en la bocana se pasa como se puede
SALIDA_MN = 0.1         # el resguardo entre la bocana y `LIBRE_MN`
MUELLE_MN = 0.6         # lo único que puede ir sobre tierra: del punto que se da como puerto al agua


def seco(a, b):
    """Si el tramo cruza tierra, sin contar lo pegado a sus dos extremos."""
    d = millas(a, b)
    f = np.linspace(0, 1, max(int(d / 0.03), 2) + 1)       # los islotes de los Freus no llegan a 0,08 mn
    f = f[(f * d > MUELLE_MN) & ((1 - f) * d > MUELLE_MN)]
    return bool(len(f) and _tierra(a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])).any())


def _de_cerca(costa, puerto, navega=""):
    """Lo que cuesta una milla a `costa` millas de tierra, cerca de un puerto: dentro y en la bocana, lo que haya; fuera, nada de pasos estrechos, y un buque menos."""
    fuera, tarifa = ((0, .2, .5, 1), (600, 300, 10, 1)) if navega == "altura" else ((0, .15, .3, .5), (60, 30, 4, 1))
    return np.where(puerto < CERCA_MN, np.interp(costa, (0, .1, .3, .5), (12, 4, 1.3, 1)), np.interp(costa, fuera, tarifa))


def resguardo(puerto, navega):
    """Lo más cerca de tierra que se puede pasar, a `puerto` millas del puerto más próximo."""
    return np.where(puerto > LIBRE_MN, MINIMO_MN[navega], np.where(puerto > CERCA_MN, .5 if navega == "altura" else SALIDA_MN, 0))


@lru_cache(maxsize=256)
def _de_puerto(p, q, navega="", entero=False):
    """Por dónde se sale de `p` hasta `q`, los dos cerca: [p, …, q] por el agua, con malla fina y sin arrimarse a las piedras. None si no hay paso. `entero`: todos los puntos, sin quitar los que sobran."""
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    malla = 0.003
    for margen in (0.18, 0.3) if navega == "altura" else (0.08, 0.25):
        lats, lons = (np.arange(min(x) - margen, max(x) + margen, malla) for x in zip(p, q))
        la, lo = np.meshgrid(lats, lons, indexing="ij")
        mar = ~_tierra(la.ravel(), lo.ravel()).reshape(la.shape)
        coseno = np.cos(np.radians(lats.mean()))
        costa = distance_transform_edt(mar, sampling=(60 * malla, 60 * malla * coseno))
        precio = _de_cerca(costa, np.hypot(la - p[0], (lo - p[1]) * coseno) * 60, navega)
        if navega:          # lejos del puerto, a la distancia que lleva cada clase de embarcación
            precio = np.where(np.hypot(la - p[0], (lo - p[1]) * coseno) * 60 < LIBRE_MN, precio, np.interp(costa, *NAVEGA[navega]))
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
        if entero:
            return camino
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


def _bocanas(camino, navega, mn=12):
    """El camino con la salida y la llegada buscadas por el agua con malla fina, hasta donde está a `mn` de cada puerto."""
    for _ in range(2):          # primero un puerto y, del revés, el otro
        p, k = camino[0], next((k for k, x in enumerate(camino) if millas(camino[0], x) > mn), None)
        if k is None:
            resto = [camino[-1]]
        else:
            u, v = camino[k - 1], camino[k]
            f = next(f for f in np.linspace(0, 1, 60) if millas(p, tuple(x + (y - x) * f for x, y in zip(u, v))) >= mn)
            resto = [tuple(float(round(x + (y - x) * f, 4)) for x, y in zip(u, v)), *camino[k:]]
        fino = _de_puerto(p, resto[0], navega, True)
        if fino:
            camino = [*(x for i, x in enumerate(fino[:-1]) if i < 2 or i % (1 if millas(p, x) < 2.5 else 4) == 0), *resto]
        camino = camino[::-1]
    return camino


def _lector(camino):
    """Función (lats, lons) -> millas a la costa alrededor del camino, con malla fina junto a los dos puertos y lo bastante fina en medio para que cuenten los islotes."""
    from scipy.ndimage import map_coordinates
    N = np.array(camino, float)
    def rejilla(puntos, margen, malla):
        (s, o), (t, e) = puntos.min(0) - margen, puntos.max(0) + margen
        return _a_costa(*(float(np.round(x, 2)) for x in (s, t, o, e)), malla)
    (s, o), (t, e) = np.floor(N.min(0) - .25), np.ceil(N.max(0) + .25)
    ancha = _a_costa(*map(float, (s, t, o, e)), next((m for area, m in ((12, .004), (30, .006), (60, .01)) if (t - s) * (e - o) <= area), .02))
    fina = [rejilla(N[[k]], .2, .003) for k in (0, -1)]
    def lejos(y, x):
        lee = lambda g: map_coordinates(g[2], [(y - g[0][0]) / (g[0][1] - g[0][0]), (x - g[1][0]) / (g[1][1] - g[1][0])], order=1, mode="nearest")
        v = lee(ancha)
        for g in fina:
            v = np.where((y > g[0][0]) & (y < g[0][-1]) & (x > g[1][0]) & (x < g[1][-1]), lee(g), v)
        return v
    lejos.error = max(90 * (ancha[0][1] - ancha[0][0]), .3)     # casilla y media
    return lejos


def _isla(lejos_de, y, x):
    """Si el punto está en tierra, mirando de verdad solo los que están junto a ella."""
    tierra = lejos_de(y.ravel(), x.ravel()) < lejos_de.error
    tierra[tierra] = _tierra(y.ravel()[tierra], x.ravel()[tierra])
    return tierra.reshape(y.shape)


def _tensar(camino, navega, cerrado):
    """La derrota sin quiebros de más: se vira en la bocana y de ahí, derecho. `camino`, de puerto a puerto y ya por el agua.

    De los puntos del camino se eligen los virajes: lo más corto, contando de más lo que pasa pegado a tierra; cada viraje cuesta un poco."""
    a, b = camino[0], camino[-1]
    nodos, hecho, total = [a], 0., _largo(camino)
    for p, q in zip(camino, camino[1:]):
        d, x = millas(p, q), 0.
        while True:
            extremo = min(hecho + x, total - hecho - x)
            x += .7 if extremo < 14 else max(3, total / 40)
            if x >= d - .1:
                break
            nodos.append(tuple(u + (v - u) * x / d for u, v in zip(p, q)))
        nodos.append(q); hecho += d
    N = np.array(nodos)
    lejos_de, tarifa = _lector(N), A_RUMBO[navega]
    def precio(y, x):
        """(lo que cuesta ahí la milla, cuánto más arrimado pasa de lo que debe, de 0 a 1, millas a la costa)"""
        lejos, puerto = lejos_de(y, x), np.inf
        v = np.interp(lejos, *tarifa)
        for p in (a, b):                    # de un puerto se sale como se puede
            r = np.hypot(y - p[0], (x - p[1]) * np.cos(np.radians(p[0]))) * 60
            v = np.where(r < LIBRE_MN, np.minimum(v, _de_cerca(lejos, r, navega)), v)
            puerto = np.minimum(puerto, r)
        debe = resguardo(puerto, navega)
        return v, np.where(debe > 0, np.clip(1 - lejos / (debe + .1), 0, 1), 0), lejos

    def costes(P, Q, tope=np.inf):
        """Lo que cuesta ir derecho de cada `P` a su `Q`; infinito si pisa tierra, cruza el canal tapado o no puede bajar de `tope`."""
        P, Q = (np.atleast_2d(x).astype(float) for x in (P, Q))
        P, Q = np.broadcast_arrays(P, Q)
        d = 60 * np.hypot(Q[:, 0] - P[:, 0], (Q[:, 1] - P[:, 1]) * np.cos(np.radians((P[:, 0] + Q[:, 0]) / 2)))
        # Antes de mirarlos despacio se quitan los que ya se ve que no: la milla cuesta al menos 1, y con unos pocos puntos basta para ver una isla.
        t = np.linspace(0, 1, 17)[1:-1, None]
        medio = (np.minimum(t, 1 - t) * d > MUELLE_MN)
        y, x = P[:, 0] + t * (Q[:, 0] - P[:, 0]), P[:, 1] + t * (Q[:, 1] - P[:, 1])
        vale = (d + VIRAJE_MN < tope) & ~(medio & _isla(lejos_de, y, x)).any(0)
        if not vale.all():
            c = np.full(len(d), np.inf)
            if vale.any():
                c[vale] = despacio(P[vale], Q[vale], d[vale])
            return c
        return despacio(P, Q, d)

    def despacio(P, Q, d):
        cuantos = np.maximum((d / np.select([d < 4, d < 12], [.03, .07], .2)).astype(int), 2) + 1
        cual = np.repeat(np.arange(len(d)), cuantos)
        t = np.concatenate([np.linspace(0, 1, c) for c in cuantos])
        y, x = (P[cual, k] + t * (Q[cual, k] - P[cual, k]) for k in (0, 1))
        muelle = (P == a).all(1)[cual] & (t * d[cual] <= MUELLE_MN - .05) | (Q == b).all(1)[cual] & ((1 - t) * d[cual] <= MUELLE_MN - .05)
        v, arrimado, lejos = precio(y, x)
        tierra = lejos < lejos_de.error     # más afuera no hace falta mirar
        tierra[tierra] = _tierra(y[tierra], x[tierra])
        mal = np.bincount(cual, tierra & ~muelle, len(d)) > 0
        # Un islote cabe entre dos puntos: junto a tierra se mira cada 0,03 mn.
        paso = (d / (cuantos - 1))[cual]
        k = np.flatnonzero((lejos < lejos_de.error + paso) & (paso > .035) & ~mal[cual])
        if len(k):
            n = int(np.ceil(paso[k].max() / .03))
            u = (t[k, None] + (np.arange(n) / n - .5) * (paso[k] / d[cual[k]])[:, None]).ravel()
            k = np.repeat(k, n)
            i = cual[k]
            ok = (u > 0) & (u < 1) & ~((P[i] == a).all(1) & (u * d[i] <= MUELLE_MN) | (Q[i] == b).all(1) & ((1 - u) * d[i] <= MUELLE_MN))
            i, u = i[ok], u[ok]
            mal |= np.bincount(i, _tierra(*(P[i, j] + u * (Q[i, j] - P[i, j]) for j in (0, 1))), len(d)) > 0
        if cerrado:
            mal |= [_cruza(p, q, *cerrado) for p, q in zip(P, Q)]
        return np.where(mal, np.inf, np.bincount(cual, v, len(d)) / cuantos * d + VIRAJE_MN + 200 * np.maximum.reduceat(arrimado, np.r_[0, np.cumsum(cuantos)[:-1]]))
    m, mejor, de = len(N), np.full(len(N), np.inf), np.zeros(len(N), int)
    mejor[0] = 0
    for i in range(m - 1):
        c = costes(N[i], N[i + 1:], mejor[i + 1:] - mejor[i])
        if not np.isfinite(c[0]) and not np.isfinite(mejor[i + 1]):       # de un punto al siguiente ya iba el camino: vale siempre, para no quedarse sin salida
            c[0] = 1000 * millas(N[i], N[i + 1]) + VIRAJE_MN
        menos = mejor[i] + c < mejor[i + 1:]
        mejor[i + 1:][menos], de[i + 1:][menos] = (mejor[i] + c)[menos], i
    k, v = m - 1, [N[-1]]
    while k:
        k = de[k]; v.append(N[k])
    v = v[::-1]
    # Cada viraje se mueve, o se quita, mientras salga más corto.
    rumbos = np.radians(np.arange(0, 360, 30))
    coseno = np.cos(np.radians((a[0] + b[0]) / 2))
    for paso in (3, 1, .4, .15):
        for _ in range(12):
            k, cambia = 1, False
            while k < len(v) - 1:
                c = v[k] + paso / 60 * np.c_[np.cos(rumbos), np.sin(rumbos) / coseno]
                ya = float(costes(v[k - 1], v[k])[0] + costes(v[k], v[k + 1])[0])
                if (directo := float(costes(v[k - 1], v[k + 1])[0])) <= ya and np.isfinite(directo):
                    v.pop(k); cambia = True
                    continue
                otros = costes(v[k - 1], c) + costes(c, v[k + 1])
                if otros.min() < ya - .01:
                    v[k] = c[int(otros.argmin())]; cambia = True
                k += 1
            if not cambia:
                break
        if paso == 3:       # lo que va arrimado, por el centro del freo y no entre dos piedras
            k = 0
            while k < len(v) - 1:
                pata = lambda i, j: float(sum(costes(v[n], v[n + 1])[0] for n in range(i, j)))
                if pata(k, k + 1) > millas(v[k], v[k + 1]) + 40:
                    for i, j in ((k, k + 1), (max(k - 1, 0), k + 1), (k, min(k + 2, len(v) - 1)), (max(k - 1, 0), min(k + 2, len(v) - 1))):
                        p, q = np.array(v[i]), np.array(v[j])
                        ya, d = pata(i, j), millas(p, q)
                        if d <= 2:
                            continue
                        t, lado = (m.ravel()[:, None] for m in np.meshgrid(np.arange(1, d, .5) / d, np.arange(-3, 3.1, .25)))
                        u = (q - p) * (1, coseno) / d * 60
                        c = p + t * (q - p) + lado / 60 * np.array([-u[1], u[0] / coseno])
                        otros = costes(p, c, ya) + costes(c, q, ya)
                        if otros.min() < ya - 1:
                            v[i + 1:j] = [c[int(otros.argmin())]]
                            break
                k += 1
    from .navegacion import corregir
    return [tuple(map(float, p)) for p in corregir([tuple(p) for p in v], navega, cerrado)]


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
        return tuple((round(x, 4), round(y, 4)) for x, y in _tensar(_bocanas(_por_agua([a, b]), navega), navega, cerrado)[1:-1])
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
    return tuple((round(x, 4), round(y, 4)) for x, y in _tensar(_bocanas(_por_agua([a, *salida]), navega), navega, cerrado)[1:-1])


# Cómo se navega según la embarcación. Cifras propias, de partida, hasta tener trazas AIS: (millas a la costa, lo que cuesta cada milla ahí).
NAVEGA = {"cabotaje": ((0, 0.3, 0.6, 1, 4, 8, 15), (40, 20, 5, 1, 1, 1.15, 1.25)),        # a la vista de la costa, sin pegarse a las rocas
          "altura": ((0, .35, .5, 1, 1.5, 3, 5, 8), (80, 50, 14, 10, 6, 2.2, 1.15, 1))}                       # un buque: nunca a menos de una milla, salvo en un freo, y, si puede, a cinco o más
MINIMO_MN = {"": 0.1, "cabotaje": 0.25, "altura": 1.0}
LIBRE_MN = 5            # alrededor de los dos puertos no se exige distancia


@lru_cache(maxsize=24)
def _a_costa(sur, norte, oeste, este, malla):
    """(lats, lons, millas a la costa más próxima, 0 en tierra) de un rectángulo."""
    from scipy.ndimage import distance_transform_edt
    lats, lons = np.arange(sur, norte + malla / 2, malla), np.arange(oeste, este + malla / 2, malla)
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    # Un islote de 200 m cabe entre dos puntos de la malla: se miran también los de en medio.
    n = int(np.ceil(malla / .0015)) if malla <= .006 else 1
    tierra = np.zeros(la.shape, bool)
    for i in range(n):
        for j in range(n):
            tierra |= _tierra((la + malla * (i - n // 2) / n).ravel(), (lo + malla * (j - n // 2) / n).ravel()).reshape(la.shape)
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
    return tuple((round(x, 4), round(y, 4)) for x, y in _tensar(_bocanas(_por_agua([a, *salida]), navega), navega, cerrado)[1:-1])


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
    from .navegacion import pisa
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
        if any(pisa(x, y, p) for x, y in zip(p, p[1:])):
            continue
        if canal not in [x[1] for x in suyos] and _separadas(camino, p) and _largo(p) <= max(OTRO_PASO * _largo(camino), _largo(camino) + IGUALES_MN.get(navega, 2)) and all(libre(x, y, False) for x, y in zip(p, p[1:])):
            propios = [x for x in suyos if x not in pasa]       # los canales que usan las dos no las distinguen
            lados = not propios and fuera.startswith("sin") and _lados(camino, p)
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
