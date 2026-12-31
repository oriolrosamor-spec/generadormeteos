"""Ancho de barrido por visibilidad y altura, y factor de velocidad, del apéndice N del IAMSAR II.

Las tablas tienen derechos de autor y no van en el repositorio: se leen de `deriva/privado/iamsar_n.json` o de donde diga `DERIVA_TABLAS`.
"""
import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

DEFECTO = Path(__file__).parent / "privado" / "iamsar_n.json"


@lru_cache(1)
def leer():
    """El contenido del fichero, o None si no está."""
    ruta = Path(os.environ.get("DERIVA_TABLAS") or DEFECTO)
    try:
        d = json.loads(ruta.read_text("utf-8"))
        d["fuente"], d["visibilidad_mn"]["aerea"], d["visibilidad_mn"]["buque"], d["buque"], d["helicoptero"], d["avion"], d["velocidad"]
        return d
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(f"No se entiende el fichero de tablas del IAMSAR: {ruta}") from None


def _tabla_aerea(unidad):
    return "helicoptero" if unidad.tipo == "helicoptero" else "avion"


def barrido(unidad, fila, visibilidad_mn):
    """Wu en millas, interpolado entre las casillas del manual; None si no hay tablas o no traen ese objeto."""
    d = leer()
    if not d:
        return None
    if unidad.aerea:
        ejes, por_altura = d["visibilidad_mn"]["aerea"], d[_tabla_aerea(unidad)]
        alturas = sorted(map(int, por_altura))
        if any(fila not in por_altura[str(a)] for a in alturas):
            return None
        por = [_en(visibilidad_mn, ejes, por_altura[str(a)][fila]) for a in alturas]
        return float(np.interp(unidad.altura_m, alturas, por))  # más bajo o más alto que la tabla, su extremo
    if fila not in d["buque"]:
        return None
    return _en(visibilidad_mn, d["visibilidad_mn"]["buque"], d["buque"][fila])


def _en(visibilidad_mn, ejes, valores):
    # Con menos visibilidad que la primera casilla el manual no dice nada: baja en proporción hasta cero.
    return float(np.interp(visibilidad_mn, [0, *ejes], [0, *valores]))


def factor_velocidad(unidad, fila):
    """fv de la aeronave a su velocidad de búsqueda; None si no hay tablas."""
    d = leer()
    if not d or not unidad.aerea:
        return None
    t = d["velocidad"][_tabla_aerea(unidad)]
    return float(np.interp(unidad.busqueda_kt, t["kt"], t[fila])) if fila in t else None
