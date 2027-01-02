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


# De la frontera de Ventimiglia al vértice nordeste de la zona argelina. APROXIMADA: el límite oficial entre La Garde y Roma no está en el Manual SAR.
# Los otros lados de Francia sí: los comparte con España y con Argelia.
FRANCIA_ITALIA = ((43.79, 7.53), (43.25, 9.5), (41.35, 9.75), (41.3, 9.0), (41.2, 8.0), (39, 8))
LINEAS["francia"] = ((42.437, 3.177), (42, 4 + 40 / 60), (39, 4 + 40 / 60), *FRANCIA_ITALIA[::-1])
POR_TIERRA["francia"] = ((44.6, 7.0), (44.6, 2.0), (42.43, 2.0))
SUR_ITALIA = 38.0       # por debajo, Túnez y Malta: sin identificar


def _resto(lat, lon):
    return ~(dentro(lat, lon) | argelia(lat, lon))


def francia(lat, lon):
    return dentro(lat, lon, "francia") & _resto(lat, lon)


def marruecos(lat, lon):
    """Lo que queda entre la línea española y la argelina."""
    return (np.asarray(lon, float) < -2) & (np.asarray(lat, float) < 36) & _resto(lat, lon)


def italia(lat, lon):
    return (np.asarray(lon, float) >= 7.4) & (np.asarray(lat, float) >= SUR_ITALIA) & _resto(lat, lon) & ~francia(lat, lon)


def otra(lat, lon):
    """Ninguna de las anteriores: otra zona adyacente, sin identificar."""
    return _resto(lat, lon) & ~(francia(lat, lon) | italia(lat, lon) | marruecos(lat, lon))


ADYACENTES = {"francia": francia, "italia": italia, "argelia": argelia, "marruecos": marruecos, "otra": otra}


def repartida(relieve):
    """{zona SAR: parte de la probabilidad que cae en ella}."""
    lats, lons = relieve.centros
    lo, la = np.meshgrid(lons, lats)
    total = relieve.densidad.sum() or 1
    return {k: float(relieve.densidad[f(la, lo)].sum() / total) for k, f in {"espana": dentro, **ADYACENTES}.items()}
