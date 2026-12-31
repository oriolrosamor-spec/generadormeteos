"""Objetos de deriva: nombres de uso diario sobre la tabla de Allen y Plourde de OpenDrift."""
import copy
from functools import lru_cache
from pathlib import Path

import numpy as np

from .geo import KT

NOMBRES = {
    "persona": "PIW-1",
    "persona con chaleco, consciente": "PIW-2",
    "persona con chaleco, sentada": "PIW-3",
    "persona con traje de supervivencia": "PIW-4",
    "persona con neopreno": "PIW-5",
    "persona fallecida": "PIW-6",
    "balsa con lastre": "LIFE-RAFT-DB-10",
    "balsa con lastre, con ancla": "LIFE-RAFT-DB-15",
    "balsa con lastre, sin ancla": "LIFE-RAFT-DB-12",
    "balsa sin lastre": "LIFE-RAFT-NB-1",
    "kayak": "PERSON-POWERED-VESSEL-1",
    "tabla de surf": "PERSON-POWERED-VESSEL-2",
    "windsurf": "PERSON-POWERED-VESSEL-3",
    "lancha": "SKIFF-2",
    "patera": "SKIFF-2",  # la tabla no la tiene: es la embarcación abierta pequeña que más se le parece
    "lancha volcada": "SKIFF-3",
    "embarcación deportiva": "SPORT-BOAT",
    "velero": "SAILBOAT-1",
    "velero desarbolado": "SAILBOAT-2",
    "pesquero": "FISHING-VESSEL-1",
    "restos de pesquero": "FV-DEBRIS",
    "boya de deriva": "SLDMB",
    "radiobaliza suelta": "SEPIRB",  # la de un submarino, la única que trae la tabla
}


@lru_cache(maxsize=1)
def tabla():
    """{clave: propiedades}, tal como las publica OpenDrift."""
    import importlib.util
    # find_spec localiza el fichero sin pagar los ~10 s de importar OpenDrift.
    raiz = Path(importlib.util.find_spec("opendrift").submodule_search_locations[0])
    campos = ("DWSLOPE", "DWOFFSET", "DWSTD", "CWRSLOPE", "CWROFFSET", "CWRSTD",
              "CWLSLOPE", "CWLOFFSET", "CWLSTD")
    lineas = (raiz / "models" / "OBJECTPROP.DAT").read_text(encoding="utf-8", errors="replace").splitlines()
    objetos = {}
    for i in range(0, len(lineas) - 2, 3):
        if not lineas[i].strip():
            break
        clave = lineas[i].split()[0]
        objetos[clave] = {"OBJKEY": clave, "Description": lineas[i + 1].strip(),
                          **dict(zip(campos, map(float, lineas[i + 2].split())))}
    return objetos


def propiedades(objeto, abatimientos=()):
    """Variantes del objeto. Con `abatimientos` (multiplicador, modificador en nudos,
    divergencia en grados) se sustituye la media de la tabla y se conserva su dispersión."""
    clave = NOMBRES.get(objeto.strip().lower(), objeto.strip())
    if clave not in tabla():
        raise ValueError(f"Objeto desconocido: {objeto!r}. Opciones: {', '.join(NOMBRES)}")
    base = tabla()[clave]
    if not abatimientos:
        return [copy.copy(base)]
    variantes = []
    for multiplicador, modificador, divergencia in abatimientos:
        c, s = np.cos(np.radians(divergencia)), np.sin(np.radians(divergencia))
        pendiente, desfase = multiplicador * 100, modificador * KT * 100
        variantes.append({**base, "DWSLOPE": pendiente * c, "DWOFFSET": desfase * c,
                          "CWRSLOPE": pendiente * s, "CWROFFSET": desfase * s,
                          "CWLSLOPE": -pendiente * s, "CWLOFFSET": -desfase * s})
    return variantes


def abatimiento_kt(props, viento_kt, lado):
    """(a sotavento, transversal a la derecha) en nudos. `lado`: 'R' o 'L'."""
    w = np.asarray(viento_kt) * KT
    sotavento = np.maximum(props["DWSLOPE"] * w + props["DWOFFSET"], 0)
    traves = props[f"CW{lado}SLOPE"] * w + props[f"CW{lado}OFFSET"]
    # Sin viento no hay abatimiento, aunque el ajuste de la tabla deje un resto.
    hay = np.asarray(viento_kt) > 0
    return sotavento * hay / 100 / KT, traves * hay / 100 / KT
