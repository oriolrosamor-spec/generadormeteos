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
    "moto de agua": "SKIFF-1",       # la tabla no la tiene: se usa la fueraborda abierta más pequeña
    "flotador o colchoneta": "LIFE-RAFT-NB-2",   # no está: la balsa sin lastre, toldo ni ancla es lo que más se va con el viento
    "patín de pedales": "SKIFF-1",   # no está
    "kitesurf": "PERSON-POWERED-VESSEL-2",       # no está: la tabla con la persona, con la cometa ya suelta o en el agua
    "vela ligera": "SAILBOAT-8",
    "velero a palo seco": "SAILBOAT-5",
    "barca con consola": "SPORT-FISHER",
    "balsa grande": "LIFE-RAFT-DB-18",
    "buque a la deriva": "COASTAL-FREIGHTER",
    "contenedor": "CONTAINER-1",
}
SIN_MEDIDA = {"patera": "una lancha abierta, sin carga", "moto de agua": "una fueraborda abierta pequeña", "flotador o colchoneta": "una balsa sin lastre, toldo ni ancla",
              "patín de pedales": "una fueraborda abierta pequeña", "kitesurf": "una tabla con la persona encima"}     # lo que no está en la tabla y qué se usa

# Cómo se ve cada uno en las tablas del apéndice N: (clase, eslora en metros si no se dice). Sin clase, el ancho de barrido se pone a mano.
SE_VE = {"lancha": ("motor", 6), "patera": ("motor", 6), "embarcación deportiva": ("motor", 8), "barca con consola": ("motor", 7), "moto de agua": ("motor", 3), "patín de pedales": ("motor", 3),
         "pesquero": ("motor", 12), "velero": ("vela", 10), "velero a palo seco": ("vela", 10), "velero desarbolado": ("motor", 10), "vela ligera": ("vela", 4), "buque a la deriva": ("buque", 80),
         "balsa con lastre": ("balsa", 4), "balsa con lastre, con ancla": ("balsa", 4), "balsa con lastre, sin ancla": ("balsa", 4), "balsa sin lastre": ("balsa", 4), "balsa grande": ("balsa", 25),
         "kayak": ("menudo", 4), "tabla de surf": ("menudo", 3), "windsurf": ("menudo", 3), "kitesurf": ("menudo", 2), "flotador o colchoneta": ("menudo", 2), "lancha volcada": ("menudo", 5)}
_AEREA = {"motor": (5, 6, 10, 16, 24), "vela": (5, 8, 12, 15, 21, 25), "balsa": (1, 4, 6, 8, 10, 15, 20, 25), "buque": (46, 91)}
_BUQUE = {"balsa": (4, 6, 15, 25)}
_VELOCIDAD = {"motor": (8, 10, 16, 24), "vela": (8, 12, 25), "balsa": (4, 25)}


def se_ve(objeto, eslora_m=None):
    """{aerea, buque, velocidad: filas de las tablas, texto, pequeno} con que se busca; None si no hay fila. Entre dos tamaños, el menor: se ve menos.

    Una tabla, un kayak o una colchoneta no están: se usa lo más pequeño que hay, y se avisa."""
    de = SE_VE.get(objeto.strip().lower())
    if not de:
        return None
    clase, eslora = de[0], float(eslora_m or de[1]) if de[0] in ("motor", "vela", "buque") else de[1]
    cabe = lambda tallas: max((t for t in tallas if t <= eslora), default=tallas[0])
    if clase == "menudo":
        return {"aerea": "balsa1", "buque": "barco5", "velocidad": "balsa4", "texto": f"{objeto}, como lo más pequeño de la tabla (aprox.)", "pequeno": True}
    if clase == "buque":
        return {"aerea": f"buque{cabe(_AEREA[clase])}", "buque": "barco24", "velocidad": "buque", "texto": f"{objeto} de {eslora:g} m", "pequeno": False}
    return {"aerea": f"{clase}{cabe(_AEREA[clase])}", "buque": f"balsa{cabe(_BUQUE['balsa'])}" if clase == "balsa" else f"barco{cabe((5, 7, 12, 24))}", "velocidad": f"{clase}{cabe(_VELOCIDAD[clase])}",
            "texto": f"balsa de {de[1]} personas" if clase == "balsa" else f"{objeto} de {eslora:g} m".replace(".", ",") + ("" if eslora_m else ", supuestos"), "pequeno": clase == "balsa" or eslora < 10}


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
