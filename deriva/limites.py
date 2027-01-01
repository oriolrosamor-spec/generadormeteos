"""Zonas SAR de España, en el Mediterráneo y el golfo de Cádiz, y de Argelia: vértices de los mapas del Manual SAR de Salvamento Marítimo, vol. II (2025), págs. 376 a 449.

Las mismas líneas que dibuja la pantalla (`web/estatico/inicio.js`; una prueba comprueba que coinciden), cerradas por tierra.
"""
from functools import lru_cache

import numpy as np

FRONTERA = ((39, 4 + 40 / 60), (38 + 20 / 60, 3.75), (36.25, -1.5), (35 + 50 / 60, -2.1))
LINEAS = {"espana": ((42.437, 3.177), (42, 4 + 40 / 60), *FRONTERA, (35 + 50 / 60, -7.383), (35.967, -7.383), (37.17, -7.425)),
          "argelia": ((35.1, -2.21), *FRONTERA[::-1], (39, 8), (36.95, 8.64))}
POR_TIERRA = {"espana": ((38.0, -7.0), (40.0, -6.0), (42.43, -1.0)), "argelia": ((33.0, 8.6), (33.0, -2.2))}


@lru_cache
def _poligono(cual):
    from shapely import Polygon, prepare
    p = Polygon([(lo, la) for la, lo in (*LINEAS[cual], *POR_TIERRA[cual])])
    prepare(p)
    return p


def conocido(lat, lon):
    """Si ahí valen estos límites: ni el Cantábrico, ni Galicia, ni Canarias están."""
    return bool(34 <= lat <= 44.5 and -7.45 <= lon <= 12 and not (lat > 42.6 and lon < 2))


def dentro(lat, lon, cual="espana"):
    """Si cada punto está en esa zona SAR."""
    from shapely import contains_xy
    return contains_xy(_poligono(cual), np.asarray(lon, float), np.asarray(lat, float))


def argelia(lat, lon):
    return dentro(lat, lon, "argelia")


def otra(lat, lon):
    """Ni España ni Argelia: otra zona adyacente, sin identificar."""
    return ~(dentro(lat, lon) | argelia(lat, lon))


ADYACENTES = {"argelia": argelia, "otra": otra}


def repartida(relieve):
    """{zona SAR: parte de la probabilidad que cae en ella}."""
    lats, lons = relieve.centros
    lo, la = np.meshgrid(lons, lats)
    total = relieve.densidad.sum() or 1
    return {k: float(relieve.densidad[f(la, lo)].sum() / total) for k, f in {"espana": dentro, **ADYACENTES}.items()}
