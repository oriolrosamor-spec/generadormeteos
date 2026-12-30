"""De partículas o círculos a zonas de búsqueda con su probabilidad de contención."""
from dataclasses import dataclass

import numpy as np

from .geo import a_geo, a_plano, desgirar, girar

MITAD_MINIMA = 0.25  # mn: ninguna zona baja de media milla de lado


@dataclass(frozen=True)
class Zona:
    lat: float
    lon: float
    largo_mn: float
    ancho_mn: float
    eje: float                 # rumbo del lado largo
    poc: float | None = None   # fracción de partículas dentro, si hay Monte Carlo

    @property
    def area_mn2(self):
        return self.largo_mn * self.ancho_mn

    @property
    def vertices(self):
        l, a = self.largo_mn / 2, self.ancho_mn / 2
        x, y = desgirar(np.array([l, l, -l, -l]), np.array([-a, a, a, -a]), self.eje)
        return [(float(p), float(q)) for p, q in zip(*a_geo(x, y, self.lat, self.lon))]

    def contiene(self, lat, lon):
        l, t = girar(*a_plano(lat, lon, self.lat, self.lon), self.eje)
        margen = 1e-9
        return (np.abs(l) <= self.largo_mn / 2 + margen) & (np.abs(t) <= self.ancho_mn / 2 + margen)


def _zona(l0, l1, t0, t1, eje, lat0, lon0):
    lat, lon = a_geo(*desgirar((l0 + l1) / 2, (t0 + t1) / 2, eje), lat0, lon0)
    largo, ancho = l1 - l0, t1 - t0
    if ancho > largo:
        largo, ancho, eje = ancho, largo, eje + 90
    return Zona(float(lat), float(lon), float(largo), float(ancho), float(eje % 180))


def rectangulo_de_circulos(circulos, eje, lat0, lon0):
    """Rectángulo que encierra los círculos, con lados paralelos a la deriva."""
    x, y, r = np.array(circulos, float).T
    l, t = girar(x, y, eje)
    r = np.maximum(r, MITAD_MINIMA)
    return _zona((l - r).min(), (l + r).max(), (t - r).min(), (t + r).max(), eje, lat0, lon0)


def rectangulo_de_particulas(lat, lon, poc):
    """Rectángulo según los ejes de la nube que contiene al menos la fracción `poc`."""
    lat0, lon0 = float(np.median(lat)), float(np.median(lon))
    x, y = a_plano(lat, lon, lat0, lon0)
    _, ejes = np.linalg.eigh(np.cov(x, y))
    eje = float(np.degrees(np.arctan2(ejes[0, 1], ejes[1, 1])))
    l, t = girar(x, y, eje)
    dl, dt = np.sort(np.abs(l)), np.sort(np.abs(t))
    # Orden conjunto: cada partícula entra cuando la caja alcanza su peor eje.
    n = len(l)
    entra = np.sort(np.maximum(np.searchsorted(dl, np.abs(l)), np.searchsorted(dt, np.abs(t))))
    k = entra[min(int(np.ceil(poc * n)) - 1, n - 1)]
    ml, mt = max(dl[k], MITAD_MINIMA), max(dt[k], MITAD_MINIMA)
    z = _zona(-ml, ml, -mt, mt, eje, lat0, lon0)
    return Zona(z.lat, z.lon, z.largo_mn, z.ancho_mn, z.eje, float(z.contiene(lat, lon).mean()))


def mapa_probabilidad(lat, lon, celdas=20):
    """Celdas cuadradas con su POC, de mayor a menor. La suma es 1."""
    lat0, lon0 = float(np.median(lat)), float(np.median(lon))
    x, y = a_plano(lat, lon, lat0, lon0)
    # El tamaño sale del 98 % central; las partículas sueltas también se cuentan.
    vano = max(np.ptp(np.quantile(c, (0.01, 0.99))) for c in (x, y))
    lado = next((s for s in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 50) if vano / s <= celdas), 100)
    ij, n = np.unique(np.floor(np.stack([x, y]) / lado).astype(int), axis=1, return_counts=True)
    orden = np.argsort(-n, kind="stable")
    salida = []
    for (i, j), cuenta in zip(ij.T[orden], n[orden]):
        la, lo = a_geo((i + 0.5) * lado, (j + 0.5) * lado, lat0, lon0)
        salida.append(Zona(float(la), float(lo), lado, lado, 0.0, float(cuenta / len(x))))
    return salida


@dataclass(frozen=True)
class Relieve:
    """Densidad de probabilidad suavizada, en fracción por mn², de sur a norte y de oeste a este."""
    sur: float
    norte: float
    oeste: float
    este: float
    lado_mn: float
    densidad: np.ndarray

    @property
    def centros(self):
        """(latitudes, longitudes) del centro de cada fila y columna."""
        n, m = self.densidad.shape
        return (self.sur + (np.arange(n) + 0.5) * (self.norte - self.sur) / n,
                self.oeste + (np.arange(m) + 0.5) * (self.este - self.oeste) / m)


def cresta(marcos, puntos=110):
    """[(lat, lon, lote)] con una malla común -> [Relieve]. En cada marco, solo las partículas ya soltadas.

    Cada lote (las soltadas casi a la vez) se suaviza con su propio ancho: lo recién soltado queda en pico
    y lo antiguo, disperso. Con un ancho común se borraría la cabeza de la derrota.
    """
    from scipy.ndimage import gaussian_filter
    total = max(len(m[0]) for m in marcos)
    lat0, lon0 = float(np.median(marcos[-1][0])), float(np.median(marcos[-1][1]))
    planos = [np.array(a_plano(la, lo, lat0, lon0)) for la, lo, _ in marcos]
    todo = np.concatenate(planos, axis=1)
    bajo, alto = np.quantile(todo, 0.002, axis=1), np.quantile(todo, 0.998, axis=1)
    margen = max(0.12 * (alto - bajo).max(), 0.5)
    lado = ((alto - bajo).max() + 2 * margen) / puntos
    x0, y0 = bajo - margen
    nx, ny = (np.ceil((alto - bajo + 2 * margen) / lado)).astype(int)
    (sur, norte), (oeste, este) = a_geo(np.array([x0, x0 + nx * lado]), np.array([y0, y0 + ny * lado]), lat0, lon0)
    salida = []
    for (x, y), (_, _, lote) in zip(planos, marcos):
        suma = np.zeros((ny, nx))
        for k in np.unique(lote):
            de = lote == k
            cuenta, _, _ = np.histogram2d(y[de], x[de], bins=(ny, nx), range=((y0, y0 + ny * lado), (x0, x0 + nx * lado)))
            # El ancho sale del través del lote: a lo largo de la ruta, estiraría la cresta por delante del barco.
            menor = np.sqrt(max(np.linalg.eigvalsh(np.cov(x[de], y[de]))[0], 0)) if de.sum() > 2 else 0.0
            ancho = max(menor * de.sum() ** (-1 / 6) / lado, 1.0)
            suma += gaussian_filter(cuenta, ancho, mode="constant")
        salida.append(Relieve(float(sur), float(norte), float(oeste), float(este), float(lado), suma / (total * lado ** 2)))
    return salida


def relieve(lat, lon, puntos=96):
    """Núcleo gaussiano con el ancho de Scott: detalle fino sin el grano de las partículas.

    Solo sirve para ver la forma; las zonas y su POC salen de las partículas sin suavizar.
    """
    from scipy.ndimage import gaussian_filter
    lat0, lon0 = float(np.median(lat)), float(np.median(lon))
    ejes, anchos = a_plano(lat, lon, lat0, lon0), []
    for c in ejes:
        cuartiles = np.subtract(*np.quantile(c, (0.75, 0.25))) / 1.349
        # El menor de los dos: unas pocas partículas lejanas no deben emborronar el resto.
        anchos.append(max(min(c.std(), cuartiles or c.std()) * len(c) ** (-1 / 6), 0.02))
    limites = [(np.quantile(c, 0.003) - 4 * a, np.quantile(c, 0.997) + 4 * a) for c, a in zip(ejes, anchos)]
    lado = max(b - a for a, b in limites) / puntos
    (x0, nx), (y0, ny) = ((a, max(int(np.ceil((b - a) / lado)), 2)) for a, b in limites)
    cuenta, _, _ = np.histogram2d(ejes[1], ejes[0], bins=(ny, nx),
                                  range=((y0, y0 + ny * lado), (x0, x0 + nx * lado)))
    densidad = gaussian_filter(cuenta, (anchos[1] / lado, anchos[0] / lado), mode="constant")
    (sur, norte), (oeste, este) = a_geo(np.array([x0, x0 + nx * lado]), np.array([y0, y0 + ny * lado]), lat0, lon0)
    return Relieve(float(sur), float(norte), float(oeste), float(este), float(lado),
                   densidad / (len(lat) * lado ** 2))
