"""Cuánta zona abarcar, y dónde, con el esfuerzo que hay: la que da más POS (Manual SAR II, 4.6 y 4.8; IAMSAR II, figuras N-5 y N-6).

El manual lo resuelve con gráficos para una nube circular normal. Aquí se busca lo mismo sobre el mapa de probabilidad del caso, que puede
estar partido, alargado o cortado por la costa: se prueban todos los rectángulos con el eje de la zona. Con una nube circular sale el fs de los gráficos.
"""
from math import sqrt

import numpy as np

from .areas import Zona
from .geo import a_geo, a_plano, desgirar

C_MIN, C_MAX = 0.5, 2.0        # por debajo de 0,5 el manual no lo recomienda; por encima de 2 la POD ya no sube
LADO_MIN = 0.5                 # mn, como las zonas
ALARGADA = 4.0                 # más estrecha no es una zona, es una franja
PLANO = 0.98                   # con casi la misma POS, la zona más pequeña: se acaba antes y depende menos de la cola de la nube
MALLA, TAMANOS = 110, 36


def _pods(coberturas, ideal):
    from .despliegue import pod
    return np.array([pod(c, ideal) for c in coberturas])


def optima(relieve, eje, esfuerzo_mn2, ideal=False, dentro=None, cobertura=None):
    """Zona con la mayor POS repartiendo `esfuerzo_mn2` por igual en ella, o None si no hay nada que repartir.

    `dentro`: función (lat, lon) -> dónde se puede buscar; la zona cabe entera ahí, o None si no cabe ninguna con probabilidad.
    `cobertura`: la que se quiere, en vez de la que da más POS."""
    from scipy.ndimage import binary_dilation, map_coordinates
    c_min, c_max = (C_MIN, C_MAX) if cobertura is None else (cobertura * 0.93, cobertura * 1.07)
    if not esfuerzo_mn2 > 0 or not relieve.densidad.max() > 0:
        return None
    la, lo = relieve.centros
    f, c = np.unravel_index(relieve.densidad.argmax(), relieve.densidad.shape)
    lat0, lon0 = float(la[f]), float(lo[c])
    # Malla girada, centrada en el pico, que llega a todo el mapa sin pasar de lo que da el esfuerzo.
    x, y = a_plano(np.array([relieve.sur, relieve.norte]), np.array([relieve.oeste, relieve.este]), lat0, lon0)
    mitad = float(np.hypot(np.abs(x).max(), np.abs(y).max()))
    d = 2 * mitad / MALLA
    fino = max(d / 4, min(d, sqrt(esfuerzo_mn2 / c_max) / 12))
    n = int(np.ceil(2 * mitad / fino))
    ejes = (np.arange(n) + 0.5) * fino - n * fino / 2
    lat, lon = a_geo(*desgirar(ejes[:, None], ejes[None, :], eje), lat0, lon0)
    filas, columnas = relieve.densidad.shape
    z = map_coordinates(relieve.densidad, [(lat - relieve.sur) / (relieve.norte - relieve.sur) * filas - 0.5,
                                           (lon - relieve.oeste) / (relieve.este - relieve.oeste) * columnas - 0.5], order=1, cval=0)
    suma = np.pad(z.cumsum(0).cumsum(1), ((1, 0), (1, 0))) * fino ** 2
    lados = np.round(np.geomspace(max(LADO_MIN, fino), min(n * fino, sqrt(esfuerzo_mn2 / c_min * ALARGADA)) + fino, TAMANOS) / fino).astype(int).clip(int(np.ceil(LADO_MIN / fino)), n)
    pares = [(a, b) for a in np.unique(lados) for b in np.unique(lados) if max(a, b) <= ALARGADA * min(a, b)]
    areas = np.array([a * b for a, b in pares]) * fino ** 2
    cob = esfuerzo_mn2 / areas
    vale = (cob >= c_min) & (cob <= c_max)
    if not vale.any():         # esfuerzo de sobra para todo el mapa, o de menos para la zona mínima: lo más cercano
        vale = np.abs(np.log(cob / np.clip(cob, c_min, c_max))) <= np.abs(np.log(cob / np.clip(cob, c_min, c_max))).min() + 1e-9
    # Con un punto de margen alrededor de lo prohibido, el borde de la zona tampoco lo pisa.
    veda = None if dentro is None else np.pad(binary_dilation(~dentro(lat, lon)).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    pares, areas, cob = [p for p, v in zip(pares, vale) if v], areas[vale], cob[vale]
    mejores = []
    for a, b in pares:
        poc = suma[a:, b:] - suma[:-a, b:] - suma[a:, :-b] + suma[:-a, :-b]
        if veda is not None:
            poc = np.where(veda[a:, b:] - veda[:-a, b:] - veda[a:, :-b] + veda[:-a, :-b] > 0, -1.0, poc)
        k = int(poc.argmax())
        mejores.append((float(poc.flat[k]), *np.unravel_index(k, poc.shape)))
    pocs = np.array([m[0] for m in mejores])
    if not pocs.max() > 1e-4:
        return None
    pos = pocs * _pods(cob, ideal)
    casi = np.flatnonzero(pos >= pos.max() * PLANO)
    k = min(casi, key=lambda i: (areas[i], -pos[i]))
    (a, b), (poc, i, j) = pares[k], mejores[k]
    u, t = (i + a / 2) * fino - n * fino / 2, (j + b / 2) * fino - n * fino / 2
    lat, lon = a_geo(*desgirar(u, t, eje), lat0, lon0)
    largo, ancho, giro = (a * fino, b * fino, eje) if a >= b else (b * fino, a * fino, eje + 90)
    return Zona(float(lat), float(lon), float(largo), float(ancho), float(giro % 180), min(poc, 1.0))


def que_contenga(relieve, eje, parte, dentro):
    """La zona más pequeña, entera en `dentro`, con esa `parte` de la probabilidad que hay ahí; si ninguna llega, la que más tiene. Sin saber con qué medios se buscará."""
    lats, lons = relieve.centros
    lo, la = np.meshgrid(lons, lats)
    punto = (relieve.norte - relieve.sur) * 60 / len(lats) * (relieve.este - relieve.oeste) * 60 * np.cos(np.radians(lats.mean())) / len(lons)
    dentro_de = dentro(la, lo)
    meta, a, b, mejor = parte * relieve.densidad[dentro_de].sum() * punto, 0.25, dentro_de.sum() * punto, None
    for _ in range(12):
        area = sqrt(a * b)
        z = optima(relieve, eje, area, dentro=dentro, cobertura=1.0)
        if z and z.poc >= meta:
            mejor, b = z, area
        else:
            mejor, a = mejor if mejor and mejor.poc >= meta else max((x for x in (mejor, z) if x), key=lambda x: x.poc, default=None), area
        if b / a < 1.05:
            break
    return mejor
