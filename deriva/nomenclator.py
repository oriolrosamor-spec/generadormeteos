"""Los nombres de la costa española y de la de alrededor: puertos, playas, calas, cabos, islas, faros y pueblos. Para buscar, no para navegar.

España, del Nomenclátor del IGN (`nomenclator.json`, hecho con `validacion/nomenclator.py`); Argelia (`salidas.json`), Francia, Italia, Marruecos,
Portugal, Túnez, Malta y Gibraltar (`costas.json`, hecho con `validacion/costas.py`), de GeoNames.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .geo import texto_posicion

TIPOS = {"puerto": "Puertos", "playa": "Playas", "cala": "Calas y ensenadas", "cabo": "Cabos y puntas", "isla": "Islas e islotes", "faro": "Faros", "pueblo": "Poblaciones"}
ORDEN = ("puerto", "isla", "pueblo", "cala", "playa", "cabo", "faro")     # a igual parecido, lo primero que se piensa como salida o llegada

CONOCIDO = 1500     # habitantes: por encima, el más poblado es el que se quiere decir
OTROS = {"argel": "algiers", "bugia": "bejaia"}


@lru_cache(maxsize=1)
def _costas():
    f = Path(__file__).with_name("costas.json")
    return json.loads(f.read_text(encoding="utf-8"))["lugares"] if f.exists() else []


@lru_cache(maxsize=1)
def _indice():
    from .hipotesis import clave
    d = {}
    for x in _costas():
        for k in {clave(n) for n in (x[0], *x[6])} - {()}:
            d.setdefault(k, []).append(x)
    return d


def fuera(texto):
    """(nombre, lat, lon) del lugar más poblado de la costa extranjera que se llama así, o None."""
    from .hipotesis import clave
    k = clave(texto)
    hay = _indice().get(k)
    if not hay:
        return None
    mejor = max(hay, key=lambda x: (x[5] >= CONOCIDO, x[5] if x[5] >= CONOCIDO else 0, x[3] == "puerto", x[5]))
    # Dos aldeas o dos calas que se llaman igual, lejos una de otra: no se elige por nadie.
    if mejor[5] < CONOCIDO and mejor[3] != "puerto" and (lejos := [x for x in hay if abs(x[1] - mejor[1]) + abs(x[2] - mejor[2]) > 0.1]):
        raise ValueError("Hay varios sitios con ese nombre: " + "; ".join(f"{x[0]} ({x[4]}, {texto_posicion(*x[1:3])})" for x in (mejor, *lejos)[:5]))
    return tuple(mejor[:3])


@lru_cache(maxsize=1)
def _todo():
    """(tipos, nombres, claves de búsqueda, lat, lon, país)."""
    from .hipotesis import clave
    aqui, filas, tipos = Path(__file__).parent, [], list(TIPOS)
    f = aqui / "nomenclator.json"
    if f.exists():
        filas += [(tipos[t], n, la, lo, "") for t, n, la, lo in json.loads(f.read_text(encoding="utf-8"))["lugares"]]
    f = aqui / "salidas.json"
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        puestos = {(x[0], round(x[1], 1), round(x[2], 1)) for x in d["mas"]}
        filas += [("pueblo", *x, "Argelia") for x in d["lugares"] if (x[0], round(x[1], 1), round(x[2], 1)) not in puestos]
        filas += [(x[3], *x[:3], "Argelia", x[4]) for x in d["mas"]]
    filas += [(x[3], *x[:3], x[4], x[6]) for x in _costas()]
    lat, lon = (np.array([x[k] for x in filas], float) for k in (2, 3))
    return [x[0] for x in filas], [x[1] for x in filas], [[" " + " ".join(clave(n)) for n in (x[1], *(x[5] if len(x) > 5 else ()))] for x in filas], lat, lon, [x[4] for x in filas]


@lru_cache(maxsize=1)
def _municipios():
    """Árbol de capitales de municipio y sus nombres; en Argelia, las poblaciones."""
    from scipy.spatial import cKDTree
    aqui = Path(__file__).parent
    f, g = aqui / "nomenclator.json", aqui / "salidas.json"
    m = json.loads(f.read_text(encoding="utf-8"))["municipios"] if f.exists() else []
    m += json.loads(g.read_text(encoding="utf-8"))["lugares"] if g.exists() else []
    m += [x[:3] for x in _costas() if x[3] == "pueblo"]
    return cKDTree([(la, lo * 0.78) for _, la, lo in m]), [x[0] for x in m]


def _ficha(k):
    """Con el municipio más próximo: hay muchas Cala Blanca."""
    tipos, nombres, _, lat, lon, pais = _todo()
    arbol, suyos = _municipios()
    junto = suyos[int(arbol.query((lat[k], lon[k] * 0.78))[1])]
    junto = "" if junto == nombres[k] else junto
    return {"tipo": tipos[k], "nombre": nombres[k], "lat": float(lat[k]), "lon": float(lon[k]), "junto": ", ".join(x for x in (junto, pais[k]) if x)}


def buscar(texto, n=12):
    """Los que mejor encajan: el nombre igual, los que empiezan así y los que lo llevan dentro. Vale en castellano, catalán y sin acentos."""
    from .hipotesis import clave
    partes = tuple(OTROS.get(p, p) for p in clave(texto))
    if not partes or len(re.sub(r"\W", "", texto)) < 2:
        return []
    junto, (tipos, nombres, claves, *_) = " " + " ".join(partes), _todo()
    hallados = []
    for k, suyas in enumerate(claves):
        r = min((0 if c == junto else 1 if c.startswith(junto + " ") else 2 if c.startswith(junto) else 3 if all(" " + p in c for p in partes) else 9 for c in suyas))
        if r < 9:
            hallados.append((r, ORDEN.index(tipos[k]), len(suyas[0]), nombres[k], k))
    return [_ficha(h[-1]) for h in sorted(hallados)[:n]]


def en(sur, norte, oeste, este, cuales, tope=300):
    """Los de un trozo de mapa. Si no caben, de cada tipo por su orden."""
    tipos, nombres, _, lat, lon, _ = _todo()
    dentro = np.flatnonzero((lat >= sur) & (lat <= norte) & (lon >= oeste) & (lon <= este))
    k = sorted((int(i) for i in dentro if tipos[i] in cuales), key=lambda i: ORDEN.index(tipos[i]))
    return {"total": len(k), "lugares": [{"tipo": tipos[i], "nombre": nombres[i], "lat": float(lat[i]), "lon": float(lon[i])} for i in k[:tope]]}


def cercano(lat, lon):
    """(ficha, millas) del lugar con nombre más próximo, o None si no hay ninguno a 60 mn."""
    _, _, _, la, lo, _ = _todo()
    if not len(la):
        return None
    d = np.hypot(la - lat, (lo - lon) * np.cos(np.radians(lat))) * 60
    k = int(d.argmin())
    return (_ficha(k), float(d[k])) if d[k] <= 60 else None
