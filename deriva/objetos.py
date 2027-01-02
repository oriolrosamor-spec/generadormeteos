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
    "contenedor de 40 pies": "CONTAINER-1",      # medido a escala 1:3, con el 70 % hundido
    "contenedor de 20 pies": "CONTAINER-2",      # con el 80 % hundido
    "palé": "FV-DEBRIS", "restos a la deriva": "FV-DEBRIS",
    "tronco": "CONTAINER-2",         # no está: lo que cuenta es cuánto asoma, y un tronco empapado asoma como un contenedor de 20 pies
    "bidón": "OIL-DRUM",
    "bombona o depósito de gas, lleno": "OIL-DRUM", "bombona o depósito de gas, vacío": "BAIT-BOX-2",    # no están: vacío flota alto, como la caja ligera
    "animal muerto": "PIW-6",        # no está: el cuerpo que flota boca abajo
}
# El resto de la tabla, para que se pueda elegir entera y en español.
_BD, _BP, _SB = "balsa con lastre", "balsa con poco lastre y toldo", "balsa sin lastre"
NOMBRES |= {
    f"{_BD}, 4 a 14 plazas": "LIFE-RAFT-DB-11", f"{_BD}, sin ancla, poca carga": "LIFE-RAFT-DB-13", f"{_BD}, sin ancla, a plena carga": "LIFE-RAFT-DB-14",
    f"{_BD}, con ancla, poca carga": "LIFE-RAFT-DB-16", f"{_BD}, con ancla, a plena carga": "LIFE-RAFT-DB-17", "balsa grande, sin ancla, poca carga": "LIFE-RAFT-DB-19", "balsa grande, con ancla, a plena carga": "LIFE-RAFT-DB-20",
    f"{_BD}, volcada": "LIFE-RAFT-DB-21", f"{_BD}, inundada": "LIFE-RAFT-DB-22",
    _BP: "LIFE-RAFT-SB-6", f"{_BP}, sin ancla": "LIFE-RAFT-SB-7", f"{_BP}, con ancla": "LIFE-RAFT-SB-8", f"{_BP}, volcada": "LIFE-RAFT-SB-9",
    "balsa individual de submarino, sin ancla": "LIFE-RAFT-SB-10", "balsa individual de submarino, con ancla": "LIFE-RAFT-SB-11",
    f"{_SB}, sin toldo ni ancla": "LIFE-RAFT-NB-2", f"{_SB}, sin toldo, con ancla": "LIFE-RAFT-NB-3", f"{_SB}, con toldo, sin ancla": "LIFE-RAFT-NB-4", f"{_SB}, con toldo y ancla": "LIFE-RAFT-NB-5",
    "equipo de salvamento lanzable, tres balsas y cabo": "USCG-RESCUE", "balsa de aeronave, 4 a 6 plazas": "AVIATION-1", "rampa de evacuación de avión, 46 plazas": "AVIATION-2", "bote salvavidas cerrado, 22 plazas": "LIFE-CAPSULE",
    "balsa rígida, poca carga, sin ancla": "OVATEK-CRAFT-1", "balsa rígida de 4 plazas, poca carga, sin ancla": "OVATEK-CRAFT-2", "balsa rígida de 7 plazas, poca carga, sin ancla": "OVATEK-CRAFT-3",
    "balsa rígida, a plena carga, con ancla": "OVATEK-CRAFT-4", "balsa rígida de 4 plazas, a plena carga, con ancla": "OVATEK-CRAFT-5", "balsa rígida de 7 plazas, a plena carga, con ancla": "OVATEK-CRAFT-6",
    "lancha fueraborda": "SKIFF-1", "lancha de aluminio": "SKIFF-4",
    "pesquero sampán": "FISHING-VESSEL-2", "pesquero de arrastre": "FISHING-VESSEL-3", "pesquero palangrero": "FISHING-VESSEL-4", "pesquero coreano": "FISHING-VESSEL-5", "pesquero de enmalle": "FISHING-VESSEL-6",
    "velero desarbolado, timón a la vía": "SAILBOAT-3", "velero desarbolado, sin timón": "SAILBOAT-4", "velero a palo seco, timón a la vía": "SAILBOAT-6", "velero a palo seco, a la capa": "SAILBOAT-6b", "velero de aleta y poco calado": "SAILBOAT-7",
    "embarcación precaria, sin vela": "REFUGEE-RAFT-1", "embarcación precaria, con vela": "REFUGEE-RAFT-2",
    "caja de pescado, de un metro cúbico": "BAIT-BOX-1", "caja de pescado, con poca carga": "BAIT-BOX-2", "caja de pescado, a plena carga": "BAIT-BOX-3", "mina": "MINE", "residuos flotantes": "SEWAGE",
    "residuos sanitarios": "MED-WASTE-1", "viales": "MED-WASTE-2", "viales grandes": "MED-WASTE-3", "viales pequeños": "MED-WASTE-4", "jeringuillas": "MED-WASTE-5", "jeringuillas grandes": "MED-WASTE-6", "jeringuillas pequeñas": "MED-WASTE-7",
}
# Lo que no es una persona ni una embarcación con gente: se pregunta de dónde viene o a dónde va.
DERIVANTES = ("contenedor de 40 pies", "contenedor de 20 pies", "palé", "tronco", "bidón", "bombona o depósito de gas, lleno", "bombona o depósito de gas, vacío", "animal muerto", "restos a la deriva", "restos de pesquero",
              "caja de pescado, de un metro cúbico", "caja de pescado, con poca carga", "caja de pescado, a plena carga", "mina", "residuos flotantes", "residuos sanitarios", "viales", "viales grandes", "viales pequeños", "jeringuillas", "jeringuillas grandes", "jeringuillas pequeñas")


def grupos():
    """[(título, nombres)] para elegir, toda la tabla."""
    de = {"Objetos a la deriva": list(DERIVANTES)}
    for n, c in NOMBRES.items():
        if n not in DERIVANTES:
            de.setdefault("Personas" if c.startswith("PIW") else "Balsas y botes salvavidas" if n.startswith(("balsa", "bote ", "rampa", "equipo")) else "Boyas y balizas" if c in ("SLDMB", "SEPIRB") else
                          "Tablas, kayaks y flotadores" if n in ("kayak", "tabla de surf", "windsurf", "kitesurf", "flotador o colchoneta", "patín de pedales", "moto de agua") else "Embarcaciones", []).append(n)
    return [(t, de[t]) for t in ("Personas", "Embarcaciones", "Balsas y botes salvavidas", "Tablas, kayaks y flotadores", "Objetos a la deriva", "Boyas y balizas")]
_ANTES = {"contenedor": "contenedor de 40 pies"}         # nombres de casos guardados


def propio(objeto):
    """El nombre de ahora: los casos guardados pueden traer uno anterior."""
    o = objeto.strip().lower()
    return _ANTES.get(o, o)


SIN_MEDIDA = {"patera": "una lancha abierta, sin carga", "moto de agua": "una fueraborda abierta pequeña", "flotador o colchoneta": "una balsa sin lastre, toldo ni ancla",
              "patín de pedales": "una fueraborda abierta pequeña", "kitesurf": "una tabla con la persona encima",
              "palé": "restos flotantes de un pesquero", "restos a la deriva": "restos flotantes de un pesquero", "tronco": "un contenedor de 20 pies, que asoma más o menos lo mismo", "animal muerto": "un cuerpo que flota boca abajo",
              "bombona o depósito de gas, lleno": "un bidón de 220 litros", "bombona o depósito de gas, vacío": "una caja de un metro cúbico con poca carga"}     # lo que no está en la tabla y qué se usa

# Cómo se ve cada uno en las tablas del apéndice N: (clase, eslora en metros si no se dice). Sin clase, el ancho de barrido se pone a mano.
SE_VE = {"lancha": ("motor", 6), "patera": ("motor", 6), "embarcación deportiva": ("motor", 8), "barca con consola": ("motor", 7), "moto de agua": ("motor", 3), "patín de pedales": ("motor", 3),
         "pesquero": ("motor", 12), "velero": ("vela", 10), "velero a palo seco": ("vela", 10), "velero desarbolado": ("motor", 10), "vela ligera": ("vela", 4), "buque a la deriva": ("buque", 80),
         "balsa con lastre": ("balsa", 4), "balsa con lastre, con ancla": ("balsa", 4), "balsa con lastre, sin ancla": ("balsa", 4), "balsa sin lastre": ("balsa", 4), "balsa grande": ("balsa", 25),
         "kayak": ("menudo", 4), "tabla de surf": ("menudo", 3), "windsurf": ("menudo", 3), "kitesurf": ("menudo", 2), "flotador o colchoneta": ("menudo", 2), "lancha volcada": ("menudo", 5), **{o: ("menudo", 2) for o in DERIVANTES}}
for _n, _c in NOMBRES.items():          # los del resto de la tabla, como el suyo más parecido
    if _n not in SE_VE and not _c.startswith("PIW") and _c not in ("SLDMB", "SEPIRB"):
        SE_VE[_n] = (("balsa", 25) if "grande" in _n or "46" in _n or "22" in _n else ("balsa", 1) if "individual" in _n else ("balsa", 4)) if _n.startswith(("balsa", "bote ", "rampa", "equipo")) else \
            SE_VE["pesquero"] if _n.startswith("pesquero") else SE_VE["velero desarbolado"] if "desarbolado" in _n else SE_VE["velero"] if _n.startswith("velero") else SE_VE["lancha"]
_AEREA = {"motor": (5, 6, 10, 16, 24), "vela": (5, 8, 12, 15, 21, 25), "balsa": (1, 4, 6, 8, 10, 15, 20, 25), "buque": (46, 91)}
_BUQUE = {"balsa": (4, 6, 15, 25)}
_VELOCIDAD = {"motor": (8, 10, 16, 24), "vela": (8, 12, 25), "balsa": (4, 25)}


def se_ve(objeto, eslora_m=None):
    """{aerea, buque, velocidad: filas de las tablas, texto, pequeno} con que se busca; None si no hay fila. Entre dos tamaños, el menor: se ve menos.

    Una tabla, un kayak o una colchoneta no están: se usa lo más pequeño que hay, y se avisa."""
    de = SE_VE.get(propio(objeto))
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
    clave = NOMBRES.get(propio(objeto), objeto.strip())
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
