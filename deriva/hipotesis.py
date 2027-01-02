"""Un caso contado con palabras -> los campos del formulario. Reglas escritas a mano, en este equipo: el texto no sale de aquí.

Lo que no se entiende o admite dos lecturas no se rellena: se dice qué falta. Nada se calcula sin que la persona lo repase.
Los nombres de la costa son del Nomenclátor del IGN (NGBE, CC-BY 4.0): `lugares.json`, hecho con `validacion/lugares.py`.
"""
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from .geo import a_geo, componentes, leer_posicion, texto_posicion
from .unidades import distancia

LOCAL = ZoneInfo("Europe/Madrid")
MISMO_SITIO_MN = 3


def llano(t):
    """Minúsculas y sin acentos, con la misma longitud que el original."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in t.lower()).replace("’", "'").replace("´", "'")


# ---------- Lugares ----------

VACIAS = {"de", "des", "del", "dels", "d", "la", "las", "el", "els", "es", "sa", "ses", "s", "l", "en", "na", "n", "les", "los", "i", "y"}
IGUALES = {"cabo": "cap", "conta": "comte", "puerto": "port", "isla": "illa", "faro": "far", "islote": "illot", "bahia": "badia", "mahon": "mao", "ciudadela": "ciutadella",
           "ibiza": "eivissa", "blanco": "blanc", "conejera": "conillera", "salinas": "salines", "colonia": "colonia", "playa": "platja", "antonio": "antoni", "juan": "joan", "eulalia": "eularia", "andraitx": "andratx", "pollensa": "pollenca", "santany": "santanyi"}
SUELTAS = {"cala", "platja", "raco", "torre", "sant", "santa", "cova", "caleta", "roca", "moll", "illot", "escull", "colonia", "son", "can", "platges"}
GENERICAS = {"cap", "port", "illa", "punta", "far", "badia", "morro"}


ISLAS = {("mallorca",): "Mallorca", ("menorca",): "Menorca", ("eivissa",): "Ibiza", ("formentera",): "Formentera"}  # «al sur de Mallorca» no es un punto


def clave(nombre):
    return tuple(IGUALES.get(p, p) for p in re.findall(r"[a-z0-9]+", llano(nombre)) if p not in VACIAS)


@lru_cache(maxsize=1)
def lugares():
    """{clave: [(orden, nombre, lat, lon)]}. También por el nombre sin «cap», «port» o «illa», con menos preferencia."""
    fichero, d = Path(__file__).with_name("lugares.json"), {}
    for orden, nombre, lat, lon in json.loads(fichero.read_text(encoding="utf-8"))["lugares"] if fichero.exists() else []:
        k = clave(nombre)
        if k:
            d.setdefault(k, []).append((orden, nombre, lat, lon))
            if len(k) > 1 and k[0] in GENERICAS and k[1:] not in ISLAS:
                d.setdefault(k[1:], []).append((orden + 0.5, nombre, lat, lon))
    return d


def buscar_lugar(texto):
    """(nombre, lat, lon) del lugar con el que empieza el texto, una lista de nombres si hay varios lejos entre sí, el nombre solo si es una isla grande, o None."""
    palabras = [IGUALES.get(p, p) for p in re.findall(r"[a-z0-9]+", llano(re.split(r"[.,;:()\n]", texto)[0])) if p not in VACIAS]
    if (*palabras[:1],) in ISLAS or palabras[:1] == ["illa"] and (*palabras[1:2],) in ISLAS:
        return ISLAS[(palabras[palabras[0] == "illa"],)]
    if de := _de_isla(texto):
        return de
    for n in range(min(6, len(palabras)), 0, -1):
        k = tuple(palabras[:n])
        hay = lugares().get(k)
        if hay and not (n == 1 and k[0] in GENERICAS | SUELTAS):  # «punta de X» sin la X no es ningún sitio
            # Con «Sant Antoni» se piensa en Sant Antoni de Portmany: los pueblos e islas que empiezan igual también cuentan.
            largos = [h for otra, hs in lugares().items() if len(otra) > n and otra[:n] == k for h in hs if h[0] <= 2]
            if any(h[0] in (1, 2) for h in hay):        # es Canar es el pueblo, no su islote
                hay = [h for h in hay if h[0] != 0.5]
            mejor = min(h[0] for h in hay)
            if mejor > 0:
                hay = [*hay, *largos]
            # De una ciudad o un puerto no hay duda; una cala o un cabo con el mismo nombre en dos islas, sí.
            hay = sorted(h for h in hay if h[0] <= max(mejor, 2) or mejor >= 2 and (h[0] in (4, 5) or h[0] == 4.5 and n == 1))
            if max(distancia([hay[0][2:], h[2:]]) if h is not hay[0] else 0 for h in hay) > MISMO_SITIO_MN:
                distintos = []
                for h in hay:
                    if all(distancia([h[2:], x[2:]]) > MISMO_SITIO_MN for x in distintos):
                        distintos.append(h)
                return [f"{h[1]} ({texto_posicion(*h[2:])})" for h in distintos[:6]]
            return hay[0][1:]
    # «Cala Jondal» es «es Jondal», y «Cala Comte», «Platges de Comte».
    for n in range(min(5, len(palabras)), 1, -1):
        if palabras[0] in SUELTAS | GENERICAS and (n > 2 or len(palabras[1]) > 3) and len(hay := _sin_clase().get(tuple(palabras[1:n]), [])):
            return hay[0][1:] if all(distancia([hay[0][2:], h[2:]]) <= MISMO_SITIO_MN for h in hay) else [f"{h[1]} ({texto_posicion(*h[2:])})" for h in hay[:6]]
    return None


@lru_cache(maxsize=1)
def _sin_clase():
    """{clave sin «cala», «platja», «punta»…: sitios de la costa}."""
    d = {}
    for k, hs in lugares().items():
        r = k[1:] if len(k) > 1 and k[0] in SUELTAS | GENERICAS else k
        d.setdefault(r, []).extend(h for h in hs if h[0] in (3, 4, 5))
    return d


def _de_isla(texto):
    """El sitio, si se dice de qué isla es: «la Mola de Formentera», «Punta Prima, en Menorca»; None si no se dice o allí no lo hay."""
    m = re.match(r"([^.;:(\n]{3,40}?)[\s,(]+(?:(?:de|en) )?(?:la isla de )?(mallorca|menorca|ibiza|eivissa|formentera)\b", llano(texto))
    k = clave(m[1]) if m else ()
    if not k or len(k) == 1 and k[0] in GENERICAS | SUELTAS:
        return None
    isla = ISLAS[IGUALES.get(m[2], m[2]),]
    en = lambda d, k: sorted(h for h in d.get(k, []) if isla_de(*h[2:]) == isla)
    hay = en(lugares(), k)
    if not hay and len(k) > 1 and k[0] in GENERICAS | SUELTAS:       # «Cala Fornells en Menorca» es Fornells: la cala que se llama así está en Mallorca
        hay = en(lugares(), k[1:]) or en(_sin_clase(), k[1:])
    return hay[0][1:] if hay and all(distancia([hay[0][2:], h[2:]]) <= MISMO_SITIO_MN for h in hay if h[0] <= max(hay[0][0], 2)) else None


@lru_cache(maxsize=1)
def _argelia():
    """{nombre en llano: [(nombre, lat, lon)]} de la costa argelina: de donde salen las travesías hacia Baleares."""
    fichero, d = Path(__file__).with_name("salidas.json"), {}
    for nombre, lat, lon in json.loads(fichero.read_text(encoding="utf-8"))["lugares"] if fichero.exists() else []:
        d.setdefault(" ".join(re.findall(r"[a-z0-9]+", llano(nombre))), []).append((nombre, lat, lon))
    return d


COSTA_SUR = {"Mallorca": ("Far des Cap Blanc", "Portocolom"), "Menorca": ("Cap d'Artrutx", "Illa de l'Aire"), "Ibiza": ("es Vedrà", "Tagomago"),
             "Formentera": ("Cap de Barbaria", "Punta de sa Ruda")}      # a donde se llega viniendo de Argelia


_IBIZA = (("Sur de la Mola", ("Punta de sa Ruda",)), ("Norte de Formentera", ("Caló de Sant Agustí", "s'Espalmador")))
DESTINOS = {"Mallorca": (("Cabrera", ("Cabrera",)), ("Colònia de Sant Jordi", ("Colònia de Sant Jordi",)), ("SE de Mallorca", ("Cap de ses Salines", "Portocolom"))),
            "Ibiza": _IBIZA, "Formentera": _IBIZA}                       # a dónde suelen ir, según el CCS


def _isla(texto):
    k = clave(texto)
    return ISLAS.get(k[1:] if k[:1] == ("illa",) else k)


def isla_de(lat, lon):
    """El nombre de la isla balear que queda más a mano, para distinguir dos sitios que se llaman igual."""
    return "Menorca" if lon > 3.65 else "Mallorca" if lon > 1.9 else "Formentera" if lat < 38.82 else "Ibiza"


def varios(falta):
    """[(nombre, lat, lon)] de un «Hay varios sitios con ese nombre: …»; delante, los que tienen faro."""
    hay = [(n.strip(), *leer_posicion(p)) for n, p in re.findall(r"([^;:(]+) \((\d[^)]*)\)", falta)]
    faros = [h[2:] for k, hs in lugares().items() if k[0] == "far" for h in hs]
    return sorted(hay, key=lambda x: not any(distancia([x[1:], f]) < 0.5 for f in faros))


def _elegido(nombres, elige):
    """El de esos sitios que cae donde dice `elige`, unas coordenadas o una isla; None si no queda uno solo."""
    hay = varios("; ".join(nombres))
    try:
        p = leer_posicion(elige.split("·")[-1].strip().upper())
        suyos = [x for x in hay if distancia([x[1:], p]) < 1][:1]
    except ValueError:
        isla = ISLAS.get(tuple(IGUALES.get(w, w) for w in llano(elige).split()[:1]))
        suyos = [x for x in hay if isla_de(*x[1:]) == isla]
    return suyos[0] if len(suyos) == 1 else None


def destinos(texto):
    """[{nombre, puntos: [{lat, lon, texto}]}] de los sitios de una isla grande a los que se suele ir; None si el texto no es una de ellas."""
    return [{"nombre": n, "puntos": [{"lat": la, "lon": lo, "texto": texto_posicion(la, lo)} for _, la, lo in map(situar, ps)]} for n, ps in DESTINOS.get(_isla(texto), ())] or None


def costa(texto):
    """Los dos extremos de la costa sur de una isla grande, si el texto es solo su nombre; None si no."""
    return COSTA_SUR.get(_isla(texto))


def situar(texto):
    """(nombre o None, lat, lon) de unas coordenadas o de un sitio de la costa española o de la argelina. ValueError si no se sabe cuál."""
    if " · " in texto:   # elegido en el buscador: el nombre y su posición
        nombre, sitio = texto.split(" · ", 1)
        return nombre.strip(), *leer_posicion(sitio)
    if re.search(r"\d", texto):
        return None, *leer_posicion(texto)
    plano = " ".join(re.findall(r"[a-z0-9]+", llano(texto)))
    plano = {"argel": "algiers", "bugia": "bejaia"}.get(plano, plano)
    if not plano:
        raise ValueError("Escribe un sitio o unas coordenadas, o pulsa en el mapa")
    from . import toponimia
    if toponimia.manda(texto):
        return toponimia.puerto(texto)
    lugar = _argelia().get(plano)
    if not lugar and not ((aqui := buscar_lugar(texto)) and isinstance(aqui, tuple) and clave(aqui[0]) == clave(texto)) and (p := toponimia.puerto(texto)):
        return p
    lugar = lugar or buscar_lugar(texto)
    aqui = bool(lugar)
    if not lugar:       # el resto de la costa española
        from .nomenclator import buscar
        iguales = [x for x in buscar(texto) if clave(x["nombre"]) == clave(texto)]
        lugar = [(x["nombre"], x["lat"], x["lon"]) for x in iguales if distancia([(x["lat"], x["lon"]), (iguales[0]["lat"], iguales[0]["lon"])]) > MISMO_SITIO_MN or x is iguales[0]] or None
    suelta = len(k := clave(texto)) == 1 and k[0] in GENERICAS | SUELTAS     # «cala», a secas, no es ningún sitio
    if suelta and not aqui:             # ni «cap» es El Cabo, en Asturias
        lugar = None
    if not suelta and (not lugar or not aqui and isinstance(lugar, list) and len(lugar) > 1):      # fuera de España, el más poblado con ese nombre
        from .nomenclator import fuera
        lugar = [fuera(texto)] if fuera(texto) else lugar
    if not lugar and (parecido := get_close_matches(plano, _argelia(), 1, 0.75)):   # «Bourmedes», «Boumerdès»: cada cual lo transcribe a su manera
        lugar = _argelia()[parecido[0]]
    if isinstance(lugar, str):
        raise ValueError(f"{lugar} es muy grande: pon dos sitios de su costa, de uno a otro")
    if isinstance(lugar, list):
        if len(lugar) > 1:
            raise ValueError("Hay varios sitios con ese nombre: " + "; ".join(x if isinstance(x, str) else f"{x[0]} ({texto_posicion(*x[1:])})" for x in lugar[:6]))
        lugar = lugar[0]
    if not lugar:
        raise ValueError(f"No conozco «{texto.strip()[:40]}»: pulsa en el mapa o escribe las coordenadas")
    return lugar


# ---------- Maneras de decirlo ----------

_HORA_ESCRITA = {"una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12}


def _fechas(plano):
    """Las fechas con año, se escriban como se escriban, como «1 de enero de 2026»: el año que se pone no se pierde."""
    def escrita(d, mes, ano, todo):
        return f"{int(d)} de {MESES[int(mes) - 1]} de {ano if len(ano) == 4 else '20' + ano}" if 1 <= int(mes) <= 12 and 1 <= int(d) <= 31 else todo
    plano = re.sub(r"(?<![\d.,-])(20\d\d)([-/])(\d{1,2})\2(\d{1,2})(?![\d-])", lambda m: escrita(m[4], m[3], m[1], m[0]), plano)
    plano = re.sub(r"(?<![\d.,-])(\d{1,2})([-./])(\d{1,2})\2(20\d\d)(?!\d)", lambda m: escrita(m[1], m[3], m[4], m[0]), plano)
    plano = re.sub(r"\b((?:el|del|dia|fecha:?) )(\d{1,2})([-./])(\d{1,2})\3(\d\d)(?![\d.,]*\d)", lambda m: m[1] + escrita(m[2], m[4], m[5], m[0][len(m[1]):]), plano)
    plano = re.sub(rf"\b(\d{{1,2}})\s+(?:de\s+)?({'|'.join(MESES)})\b,?\s+(?:del?\s+)?(?:ano\s+)?(20\d\d)\b(?!:)", r"\1 de \2 de \3", plano)
    return re.sub(rf"(\d de (?:{'|'.join(MESES)}) de 20\d\d)\s*,\s*(?=(?:a|sobre|hacia|desde|entre|por) las? )", r"\1 ", plano)


def normalizar(plano):
    """Las formas habituales en una guardia, puestas como las entienden las reglas de abajo. Recibe y devuelve texto llano."""
    from .dicho import horas
    plano = horas(re.sub(r"\s*(?:→|->|=>|–|—)\s*", " - ", _fechas(plano)))
    plano = re.sub(r"(\bhora:? |\bsalida:? |, )([01]\d|2[0-3])\.([0-5]\d)(?=\s*(?:h\b|horas|hl\b|lt\b|[,;.]|$))(?!,\s*-?\d)", r"\1\2:\3", plano)     # «, 18.00»
    for de, a in ((r"\bx (?=la\b|ultim|ahi)", "por "), (r"\bx (?=manana|tarde|noche)", "por la "), (r"(?<=[a-z0-9] )q(?= )", "que"), (r"\b1 (?:pax|personas?)\b", "1 persona"), (r"\bpax\b", "personas"), (r"\b(?:tfno|tlf|movil)\b", "telefono")):
        plano = re.sub(de, a, plano)
    t = re.sub(rf"\b(las?) ({'|'.join(_HORA_ESCRITA)})\b(?! millas| mn| horas| personas)", lambda m: f"{m[1]} {_HORA_ESCRITA[m[2]]}", plano)
    t = re.sub(r"\b(las? |desde |hacia |sobre )([01]\d|2[0-3])([0-5]\d)(?=\s*(?:h\b|hrs?\b|horas|utc|z\b|zulu|gmt|local|hl\b|hlt?\b|lt\b|[,.;]|$|\s[a-z]))", r"\1\2:\3", t)      # «a las 1830»
    t = re.sub(r"(?<![\d.,:])([01]\d|2[0-3])([0-5]\d)\s*(utc|z\b|zulu|gmt|h\b|hrs\b|hl\b|lt\b|local\b)", r"\1:\2 \3", t)
    t = re.sub(r"\b(las? \d{1,2}) y media\b", r"\1:30", t)
    t = re.sub(r"\b(las? \d{1,2}) y cuarto\b", r"\1:15", t)
    t = re.sub(r"\b(las?) (\d{1,2}) menos (cuarto|diez|veinte|cinco|veinticinco)\b", lambda m: f"{m[1]} {(int(m[2]) - 1) or 12}:{60 - {'cuarto': 15, 'diez': 10, 'veinte': 20, 'cinco': 5, 'veinticinco': 25}[m[3]]:02d}", t)
    t = re.sub(r"\b(?:al? |desde (?:el )?|hacia (?:el )?|sobre (?:el )?)?medio ?dia\b", "a las 12:00", t)
    t = re.sub(r"\b(?:a |desde (?:la )?|hacia (?:la )?|sobre (?:la )?)?media ?noche\b", "a las 00:00", t)
    t = re.sub(r"(\d)\s*(?:'|′)\s+(?=(?:al|hacia|por|del?|en)\b)", r"\1 millas ", t)                                     # «3' al 120 de…»
    t = re.sub(rf"\b(?:en )?(?:demora|marcacion|rumbo|al?) (\d{{3}})\s*(?:°|º|grados)?\s*,?\s*(?:y )?(?:a )?(?:distancia )?(?:de )?(\d+(?:[.,]\d+)?)\s*(millas?|mn|nm)\b", r"\2 \3 al \1", t)
    return re.sub(r"\b(\d+(?:[.,]\d+)?\s*(?:millas?|mn|nm)) (?:en )?demora (\d{3})", r"\1 al \2", t)


# ---------- Posición ----------

RUMBOS = {"norte": 0, "nornordeste": 22.5, "nordeste": 45, "noreste": 45, "estenordeste": 67.5, "este": 90, "levante": 90, "estesudeste": 112.5, "sudeste": 135, "sureste": 135,
          "sudsudeste": 157.5, "sur": 180, "sudsudoeste": 202.5, "sudoeste": 225, "suroeste": 225, "oestesudoeste": 247.5, "oeste": 270, "poniente": 270,
          "oestenoroeste": 292.5, "noroeste": 315, "nornoroeste": 337.5, "nne": 22.5, "ene": 67.5, "ese": 112.5, "sse": 157.5, "ssw": 202.5, "sso": 202.5, "wsw": 247.5, "oso": 247.5,
          "wnw": 292.5, "ono": 292.5, "nnw": 337.5, "nno": 337.5, "ne": 45, "se": 135, "sw": 225, "so": 225, "nw": 315, "no": 315, "n": 0, "s": 180, "e": 90, "w": 270, "o": 270}
NUM = r"(\d+(?:[.,]\d+)?)"
CIFRAS = {"media": .5, "una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40}
CANTIDAD = rf"(?:{NUM[1:-1]}|{'|'.join(CIFRAS)})"
UNIDAD = r"(millas?(?:\s+nauticas?)?|mn|nm|kilometros?|kms?|metros?|m)"
_R = "|".join(sorted((r for r in RUMBOS if len(r) > 3 or r == "sur"), key=len, reverse=True))
RUMBO = rf"(?:(?:al?|hacia el|rumbo|por el|demora(?:cion)?|en el)\s+({_R}|[nsewo]{{1,3}}\b|\d{{3}}\s*(?:°|º|grados)?)|({_R}))"
A_MILLAS = [re.compile(rf"\b({CANTIDAD})\s*{UNIDAD}\s*,?\s*{RUMBO}\s+(?:del?|desde|respecto a)\s+(.+)"),
            re.compile(rf"\b({CANTIDAD})\s*{UNIDAD}\s+(?:del?|desde)\s+(.+?)\s*,?\s*{RUMBO}(?![a-z])")]
SUELTO = re.compile(r"\b(?:frente al?|cerca del?|delante del?|a la altura del?|proximidades del?|aguas del?|en la zona del?|en el?|por|entre)\s+(.+)")
_G = r"\d{1,3}(?:[.,]\d+)?\s*[°º]?(?:\s*\d{1,2}(?:[.,]\d+)?\s*['′]?(?:\s*\d{1,2}(?:[.,]\d+)?\s*[\"″]?)?)?"
COORDENADAS = (re.compile(rf"(?<![\d.,])({_G}\s*[NS])\b[\s,;/-]*(?:y\s+)?({_G}\s*[EWO])\b", re.I), re.compile(rf"\b([NS]\s*{_G})[\s,;/-]*(?:y\s+)?([EWO]\s*{_G})", re.I),
               re.compile(r"(?<![\d.,])(-?\d{2}\.\d{2,})\s*[,;\s]\s*(-?\d{1,2}\.\d{2,})(?!\d|[.,]\d)"))


def _cantidad(t):
    return CIFRAS[t] if t in CIFRAS else float(t.replace(",", "."))


def _posicion(texto, plano, elige=""):
    """(campos, nota, falta). `elige`: cuál, de varios sitios que se llaman igual."""
    puesto = re.sub(r"(\d\s*['′\"″°º]?)\s*(norte|sur|este|oeste)\b", lambda m: m[1] + " " + {"norte": "N", "sur": "S", "este": "E", "oeste": "W"}[m[2]], plano)
    puesto = re.sub(r"(?<![\d.,-])(\d{1,3})-(\d{1,2}(?:[.,]\d+)?\s*['′]?\s*[nsewo]\b)", r"\1 \2", puesto, flags=re.I)        # «39-48.8N»
    halladas = []
    for r in COORDENADAS:
        for m in r.finditer(puesto):
            try:
                halladas.append(leer_posicion(f"{m[1]} {m[2]}".upper().replace(",", ".")))
            except ValueError:
                pass
        if halladas:
            break
    if len(set(halladas)) > 1:
        return None, None, "Hay más de una posición en el texto: escribe abajo la última conocida"
    if halladas:
        return {"posicion": texto_posicion(*halladas[0])}, "la que has escrito", None
    raro = None
    for i, r in enumerate(A_MILLAS):
        for m in r.finditer(plano):
            cuanto, medida = _cantidad(m[1]), m[2]
            rumbo, sitio = (m[3] or m[4], m[5]) if i == 0 else (m[4] or m[5], m[3])
            lugar = buscar_lugar(re.sub(r"^(?:la |el )?(?:faro|costa|playa|puerto) (?:del? )?(?=\w{4})", "", sitio)) if (lugar := buscar_lugar(sitio)) is None else lugar
            if isinstance(lugar, list):
                isla = re.search(r"\b(?:mallorca|menorca|ibiza|eivissa|formentera)\b", re.split(r"[.;\n]", sitio)[0][:45])      # «Punta Prima, en Menorca»
                lugar = (elige or isla) and _elegido(lugar, elige or isla[0]) or lugar
            if isinstance(lugar, list):
                return None, None, "Hay varios sitios con ese nombre: " + "; ".join(lugar) + ". Ponla abajo o pulsa en el mapa"
            if isinstance(lugar, str):
                return None, None, f"Posición: {lugar} es muy grande para medir desde ella. Dilo desde un cabo, un puerto o un islote, o pulsa en el mapa"
            if not lugar:
                raro = raro or re.split(r"[.,;:()\n]", sitio)[0].strip()[:40]
                continue
            mn = cuanto / (1 if medida[0] == "m" and medida[:2] in ("mi", "mn") or medida == "nm" else 1.852 if medida[0] == "k" else 1852)
            grados = RUMBOS[rumbo] if rumbo in RUMBOS else float(re.match(r"\d+", rumbo)[0]) % 360
            nombre, lat, lon = lugar
            p = tuple(float(v) for v in a_geo(*componentes(grados, mn), lat, lon))
            return ({"posicion": texto_posicion(*p), "navegacion": "visual"},
                    f"{mn:.1f} mn al {grados:03.0f}° de {nombre}, medidas desde el punto del IGN. Va con el error de una situación visual".replace(".", ",", 1), None)
    if raro:
        return None, None, f"Posición: no conozco «{raro}» en la costa balear. Escríbela o pulsa en el mapa"
    for m in SUELTO.finditer(plano):
        lugar = buscar_lugar(m[1])
        if isinstance(lugar, tuple):
            return {"cerca": [lugar[1], lugar[2]]}, None, f"Posición: ¿a qué distancia y rumbo de {lugar[0]}? Dilo así, «3 millas al sur de {lugar[0]}», o pulsa en el mapa"
    return None, None, "Posición: escríbela o pulsa en el mapa"


# ---------- Hora ----------

MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
_H = r"(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?"
_COLA = r"\s*(?:h(?:oras?)?\b)?\s*(utc|z\b|zulu|gmt)?\s*(?:de la (manana|tarde|noche|madrugada))?"
ENTRE = re.compile(rf"\bentre las?\s+{_H}{_COLA}\s+y las?\s+{_H}{_COLA}")
A_LAS = re.compile(rf"\b(?:a|sobre|desde|hacia) las?\s+{_H}{_COLA}")
SUELTA = re.compile(r"(?<![\d.,:°º'])(\d{1,2})[:h](\d{2})\s*(?:h(?:oras?)?\b)?\s*(utc|z\b|zulu|gmt)?()")
HACE = re.compile(rf"\bhace\s+(?:unos?\s+|unas\s+|como\s+)?({CANTIDAD})?\s*(horas?|h\b|minutos?|min\b|dias?)(\s+y\s+media)?")
FALTABA = re.compile(r"ech\w+ (?:\w+ )?(?:en|de) falta|echad[oa]s? en falta|falta desde|ausencia|deb\w+ (?:llegar|volver)|tenia que (?:llegar|volver)|prevista?\b|esperad[oa]")      # no es cuándo se vio
PISTA = re.compile(r"visto|vieron|vio |cayo|caido|caida|ultim|contacto|desapar|perdio|salto|volc|hundi|aparec|encontr")


DIA_SUELTO = re.compile(r"\b(?:(?:el )?dia |(?<!por )(?<!canal )(?:el|del) )(\d{1,2})\b(?!\s*(?:[:.,/°º'-]\d|millas?|mn|nm|metros|de (?:eslora|[a-z]+zo|canal)|nudos|kt|horas|personas))")
SEMANA = "lunes martes miercoles jueves viernes sabado domingo".split()


def _dia(plano, ahora):
    hoy = ahora.astimezone(LOCAL).date()
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?\b", plano):
        d, mes, ano = int(m[1]), int(m[2]), m[3]
    elif m := re.search(rf"\b(\d{{1,2}}) de ({'|'.join(MESES)})(?: de (\d{{4}}))?", plano):
        d, mes, ano = int(m[1]), MESES.index(m[2]) + 1, m[3]
    elif (m := re.search(rf"\b(\d{{1,2}}) ({'|'.join(MESES)})\b", plano)):
        d, mes, ano = int(m[1]), MESES.index(m[2]) + 1, None
    elif (m := DIA_SUELTO.search(plano)) and 1 <= int(m[1]) <= 31:       # «el día 30»: el último que hubo
        for n in range(62):
            if (x := hoy - timedelta(days=n)).day == int(m[1]):
                return x, True
    elif m := re.search(rf"\b(?:el|del|este|pasado) ({'|'.join(SEMANA)})\b", plano):
        return hoy - timedelta(days=(hoy.weekday() - SEMANA.index(m[1])) % 7), True
    else:
        if (m := re.search(r"\bhace (?:unas? |unos )?(\w+) (semana|mes)(?:es|s)?\b", plano) or re.search(r"\bhace ()(semana|mes)(?:es|s)\b", plano)) and (n := 1 if m[1] in ("un", "una") else _cantidad(m[1]) if m[1] else None):
            return hoy - timedelta(days=int(n * (7 if m[2] == "semana" else 30))), True
        # «hace 3 días a las 9», «hace tres días por la mañana»: el día, no 72 horas justas.
        if (m := re.search(r"\bhace (?:unos )?(\w+) dias?\b(?= (?:a|sobre|hacia|por|de) las? )", plano)) and (n := 1 if m[1] == "un" else _cantidad(m[1]) if re.fullmatch(r"[\d.,]+", m[1]) or m[1] in CIFRAS else None):
            return hoy - timedelta(days=int(n)), True
        for palabra, n in (("anteayer", 2), ("antes de ayer", 2), ("ayer", 1), ("anoche", 1)):
            if re.search(rf"\b{palabra}\b", plano):
                return hoy - timedelta(days=n), True
        return hoy, False
    try:
        dia = hoy.replace(year=(2000 + int(ano) if len(ano) == 2 else int(ano)) if ano else hoy.year, month=mes, day=d)
    except ValueError:
        return None, True
    return (dia.replace(year=dia.year - 1) if not ano and dia > hoy + timedelta(days=1) else dia), True


def _instante(h, m, zona, parte, dia, fijo, ahora):
    h, m = int(h), int(m or 0)
    if parte in ("tarde", "noche") and h < 12:
        h += 12
    if h == 24 or parte in ("noche", "madrugada") and h == 12:
        h = 0
    if h > 23 or m > 59:
        return None
    t = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=timezone.utc if zona else LOCAL).astimezone(timezone.utc)
    return t - timedelta(days=1) if t > ahora + timedelta(minutes=10) and not fijo else t


def _hora(plano, ahora):
    dia, fijo = _dia(plano, ahora)
    if dia is None:
        return None, None, "Hora: esa fecha no existe"
    def campos(t, fin=None):
        x = {"hora": t.strftime("%Y-%m-%dT%H:%M"), "hora_hasta": fin.strftime("%Y-%m-%dT%H:%M") if fin else ""}
        d = lambda v: f"{v.astimezone(LOCAL):%d/%m %H:%M} local ({v:%H:%M} UTC)"
        return x, d(t) + (f" a {d(fin)}" if fin else ""), None
    futura = (None, None, "Hora: la que has escrito todavía no ha llegado")
    if m := ENTRE.search(plano):
        a, b = m.groups()[:4], m.groups()[4:]
        zona, parte = b[2] or a[2], b[3]
        t2 = _instante(*b[:2], zona, parte, dia, fijo, ahora)
        t1 = _instante(*a[:2], zona, a[3] or parte, dia, fijo, ahora)
        if t1 and t2:
            t1 -= timedelta(days=1) if t1 > t2 else timedelta(0)
            return campos(t1, t2) if t2 <= ahora + timedelta(minutes=10) else futura
    vistas = []
    for m in HACE.finditer(plano):
        if m[2][0] == "d" and re.match(r" (?:a|sobre|hacia) las? \d", plano[m.end():]):      # lleva su hora: ya es la del día
            continue
        n = _cantidad(m[1]) if m[1] else 1 if m[2] == "hora" else None
        if n is not None:
            n += 0.5 if m[3] else 0
            vistas.append((m.start(), ahora - timedelta(hours=n * (24 if m[2][0] == "d" else 1 / 60 if m[2][0] == "m" else 1))))
    tapado = set()
    for r in (A_LAS, SUELTA):
        for m in r.finditer(plano):
            if not tapado & set(range(m.start(1), m.end(1))) and (t := _instante(*m.groups(), dia, fijo, ahora)):
                tapado |= set(range(*m.span()))
                vistas.append((m.start(), t))
    de_falta = [(i, t) for i, t in vistas if FALTABA.search(re.split(r"[.,;\n]", plano[:i])[-1][-60:])]
    if vistas and len(de_falta) == len(vistas):
        return None, None, f"Hora: las {de_falta[0][1].astimezone(LOCAL):%H:%M} es cuando se le echa en falta. ¿Cuándo se le vio por última vez? Vale un margen, «entre las 20 y las 23»"
    vistas = [v for v in vistas if v not in de_falta]
    if not vistas:
        return None, None, "Hora: ¿a qué hora fue la última noticia?"
    if len({t for _, t in vistas}) > 1:       # la que lleva al lado «visto», «cayó», «último contacto»…
        con = {t for i, t in vistas if PISTA.search(re.split(r"[.,;\n]", plano[:i])[-1][-60:])}
        if len(con) != 1:
            return None, None, "Hora: hay varias en el texto; pon abajo la de la última noticia"
        vistas = [(0, con.pop())]
    t = vistas[0][1]
    return campos(t) if t <= ahora + timedelta(minutes=10) else futura


# ---------- Objeto ----------

PERSONA = r"persona|viajer[oa]|turista|overboard|cocinero|camarer|capitan\b|maquinista|polizon|senora|ancian|abuel|pescador|windsurfista|kitesurfista|hombre|mujer|tripulante|nin[oa]s?\b|chic[oa]s?\b|joven|senor|naufrago|banista|nadador|buceador|submarinista|pasajer|marinero|patron\b|\bmob\b|cad[a]ver|cuerpo"
EN_AGUA = r"overboard|precipitad[oa]|(?:tirad|arrojad|lanzad)[oa] al|(?:fue|estaba|salio) a nadar|desaparecid[oa] (?:del?|en el|desde el) |por la borda|se (?:estaba )?ban(?:aba|ando)|banandose|nadab|nadaron|no vuelve a la orilla|pesca submarina|pescador submarino|apnea|snorkel|arrastrad[oa] por (?:la|una) corriente|\bal agua|en el agua|cayo|caido|caida|\bmob\b|salto|banista|nada(?:ndo|dor)|chaleco|naufrago|buce|submarinista|flotando|cad[a]ver|cuerpo|fallecid|ahogad"
_BUQUE = r"mercante|carguero|portacontenedores|petrolero|quimiquero|granelero|bulkcarrier|gasero|buque tanque|ferry|ferri|ropax|crucero|buque de (?:pasaje|carga)|remolcador"
BARCOS = (("moto de agua", r"motos? (?:de agua|nautica|acuatica)|jet ?ski"), ("patín de pedales", r"patin(?:es)? (?:de|a) pedales|hidropedal|velomar|patin acuatico"),
          ("flotador o colchoneta", r"flotador|colchoneta|hinchable|[ck]olchon(?:eta)?\b|inflable|unicornio|flamenco|donut"), ("kitesurf", r"kite"), ("vela ligera", r"optimist|vela ligera|\blaser\b|\bsnipe|patin (?:a|de) vela|\bdinghy|420\b"),
          ("patera", r"patera|cayuco|\bharragas?|migrantes?\b|argelin[oa]s\b|embarcacion precaria"), ("kayak", r"kayak|piragua|canoa|palista"), ("windsurf", r"windsurf"), ("tabla de surf", r"paddle|\bsup\b|\btabla|surfista|surfero"),
          ("balsa grande", r"balsas? (?:grande|de (?:25|30|35|40|50|65|100))"), ("balsa con lastre", r"\bbalsa"), ("velero a palo seco", r"(?:velero|catamaran)[^.;]{0,30}(?:a palo seco|sin velas)"),
          ("buque a la deriva", rf"(?:{_BUQUE})(?: [a-z]+){{0,2}} (?:a la deriva|sin (?:gobierno|maquina|propulsion))"), ("barca con consola", r"(?:barca|lancha|embarcacion) (?:con|de) consola"), ("velero desarbolado", r"velero desarbolado|desarbolad"), ("velero", r"velero|catamaran|trimaran|\byola|(?:barco|embarcacion) (?:de|a) vela|navegante[^.;]{0,20}a vela|\bketch\b|\bsloop\b"), ("pesquero", r"pesquero|(?:barco|barca|buque) de pesca|arrastrero|palangrero"),
          ("lancha volcada", r"(?:lancha|bote|neumatica|zodiac)[^.;]{0,25}volcad"), ("lancha", r"lancha|\bbote|zodiac|neumatica|semirrigida|\bauxiliar"), ("embarcación deportiva", r"\byate|motora|motovelero|fueraborda|\bllaut|menorquin[ao]?\b|\bbarca\b|embarcacion (?:deportiva|de recreo)"))


_A_BORDO = re.compile(rf"\b(?:({_BUQUE}|buque)|barco|embarcacion|golondrina|gabarra)\b[^.;]{{0,40}}?\b(?:con|lleva\w*|a bordo(?: de)?|y) (?:\d+|un[ao]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|varias) (?:persona|tripulante|pasajer|marinero|ocupante|hombre|mujer)")


def eslora(plano):
    """Metros de eslora que se dicen; None si no."""
    m = re.search(rf"{NUM}\s*(?:m|mts?|metros)?\.?\s*(?:de )?eslora\b", plano) or re.search(rf"\beslora\s*(?:de|:|son|total)?\s*{NUM}", plano) \
        or re.search(rf"(?:{'|'.join(r for _, r in BARCOS)})(?: [a-z]+){{0,3}},? (?:de )?{NUM} ?(?:m|mts|metros)\b(?! (?:al?|del?) (?!estrecho))", plano)
    v = float(next(g for g in m.groups() if g).replace(",", ".")) if m else 0
    return v if 2 <= v <= 400 else None


_BICHO = (r"(?:vacas?|terner[oa]s?|toros?|novillos?|res|reses|bueyes|buey|caballos?|yeguas?|burros?|mul[oa]s?|ovejas?|corderos?|cabras?|cerdos?|jabali(?:es)?|ciervos?|perros?|gatos?|ballenas?|rorcual(?:es)?|cachalotes?|calderon(?:es)?|delfin(?:es)?|cetaceos?|ballenatos?|focas?|tiburon(?:es)?|"
          r"tortugas?|animal(?:es)?|cows?|horse|whale|dolphin|animal carcass)")
_GAS = r"(?:bombonas?(?! de (?:buceo|aire|oxigeno))|butano|(?:depositos?|tanques?|cilindros?|botellas?) (?:de|con) (?:gas|butano|propano|glp)|gas (?:cylinder|bottle|tank))"
# Lo que flota sin nadie. Con artículo o diciendo que flota: «una vaca» o «vaca muerta», no «cala Vaca» ni «el Toro».
FLOTA = (("contenedor", r"(?<!buque )\bcontenedor(?:es)?\b(?! de (?:basura|agua))|\bcontainers?\b"), ("palé", r"\bpal(?:l)?ets?\b|\bpales?\b(?= |$|[.,;])"), ("tronco", r"\btroncos?\b|\bmaderos?\b|\barbol(?:es)?\b|\btree trunk\b|\bfloating log\b"), ("bidón", r"\bbidon(?:es)?\b|\bbarril(?:es)?\b|\boil drums?\b"),
          ("caja de pescado, de un metro cúbico", r"\bcajas? de (?:pescado|pesca|hielo)\b"), ("mina", r"\bminas?\b (?=a la deriva|flotante|marina|antigua|sin explotar)"), ("gas", rf"\b{_GAS}"), ("restos a la deriva", r"\btablones\b|\btablon\b|\bmaderas\b|\b(?:restos|objetos?|bultos?) (?:flotantes?|a la deriva|flotando|sin identificar)|\bdebris\b"),
          ("animal muerto", rf"\b(?:un[ao]?s?|\d+|dos|tres|vari[oa]s|posible|cuerpo de(?: un[ao]?)?|cad[a]ver de(?: un[ao]?)?)\s+(?:gran |grandes )?{_BICHO}\b|(?<!el )(?<!cala )\b{_BICHO}\b[^.;,]{{0,15}}(?:muert|ahogad|flotando|a la deriva|hinchad|dead|adrift)"))


def _sueltos(plano):
    """Objetos a la deriva que se nombran, ya con su variante: sin el tamaño o sin saber si está lleno, las dos."""
    r = []
    # «Iban 6 personas, 2 perros y un gato»: van a bordo, no es un animal a la deriva.
    embarcados = re.search(PERSONA, plano) or re.search(r"\b(?:salio|zarpo|iban?|llev\w+|a bordo|tripulant\w+)\b", plano)
    for nombre, regla in FLOTA:
        m = re.search(regla, plano)
        if m and nombre == "animal muerto" and embarcados and not re.search(rf"{_BICHO}\b[^.;]{{0,25}}(?:muert|ahogad|flotando|a la deriva|hinchad|dead|adrift)|(?:cuerpo|cad[a]ver) de[^.;,]*?{_BICHO}", plano):
            continue
        if not m:
            continue
        if nombre == "contenedor":
            pies = {{"veinte": "20", "cuarenta": "40", "twenty": "20", "forty": "40"}.get(x, x) for x in re.findall(r"\b(20|40|veinte|cuarenta|twenty|forty)[ -]?(?:pies\b|ft\b|feet\b|foot\b|'|teu\b)", plano)}
            r += [f"contenedor de {p} pies" for p in ("40", "20") if p in pies or not pies]
        elif nombre == "gas":
            vacio, lleno = re.search(r"\bvaci[oa]s?\b|\bempty\b", plano), re.search(r"\bllen[oa]s?\b|\bfull\b|cargad[oa]", plano)
            r += [f"bombona o depósito de gas, {x}" for x, si in (("lleno", lleno), ("vacío", vacio)) if si or not (lleno or vacio)]
        else:
            r.append(nombre)
    return r


SIN = r"\b(?:sin|ni|no (?:llev\w+|ten[ia]+|tiene|hay|habia)) (?:una |de )?"


def _objetos(plano):
    sueltos = _sueltos(plano)
    if sueltos:
        # «Velero choca con un contenedor»: se busca a la gente. «Un pesquero avisa de un contenedor»: se busca el contenedor.
        gente = re.search(r"\b(?:choc\w+|colisi\w+|abord\w+|golpe\w*|impact\w+|hund\w+|via de agua|mob)\b|hombre al agua|persona[s]? (?:al|en el) agua", plano) or any(re.search(PERSONA, x) and re.search(r"al agua|en el agua|cay", x) for x in re.split(r"[.;]", re.sub(rf"cuerpo de[^.;,]*?{_BICHO}|cad[a]ver de[^.;,]*?{_BICHO}", " ", plano)))
        if not gente:
            return sueltos
    persona, agua = re.search(PERSONA, plano), re.search(EN_AGUA, re.sub(r"(?<=barco|ancha) de buceo|(?<=embarcacion) de buceo", "", plano))
    barcos = []
    for nombre, r in BARCOS:
        for m in re.finditer(r, plano):
            antes = plano[max(0, m.start() - 28):m.start()]
            if nombre.startswith("balsa") and re.search(SIN + "$", antes):       # «sin balsa»
                continue
            # «cayó de un velero», «tripulante del pesquero»: el barco no es lo que se busca.
            if re.search(r"\b(?:no (?:es|era)|no hay)\s+(?:un[ao]?\s+)?$", antes) or persona and agua and re.search(r"\b(?:del?|desde|bordo del?|por la borda del?)\s+(?:un[ao]?|la|el|su)?\s*$", antes):
                continue
            if not any(m.start() >= a and m.end() <= b for _, a, b in barcos):
                barcos.append((nombre, *m.span()))
    nombres = list(dict.fromkeys(b[0] for b in barcos))
    if persona and not agua and not nombres and (m := _A_BORDO.search(plano)):      # «mercante con 9 personas», «barco con 3»: van a bordo
        return ["buque a la deriva" if m[1] else "embarcación deportiva"]
    if persona and (agua or not nombres):
        # «El mercante informa de hombre al agua»: el buque es quien avisa o de donde cayó.
        nombres = [n for n in nombres if n not in ("pesquero", "velero", "buque a la deriva") or not re.search(rf"(?:{dict(BARCOS)[n]})[^.;]{{0,15}}\b(?:informa|avisa|comunica|notifica|alerta|reporta)", plano)]
        if re.search(r"fallecid|cad[a]ver|\bcuerpo\b|sin vida|ahogad|muert[oa]\b", plano):
            de = ["persona fallecida"]
        elif re.search(r"neopreno|buceador|submarinista|pesca submarina|pescador submarino|apnea", plano):
            de = ["persona con neopreno"]
        elif re.search(r"traje de supervivencia", plano):
            de = ["persona con traje de supervivencia"]
        elif re.search(r"(?:no (?:se )?sab\w+|se desconoce|sin saber|duda)[^.;]{0,30}chaleco|chaleco[^.;]{0,20}(?:no se sabe|desconocid)|con o sin chaleco|quiza[s]?[^.;]{0,20}chaleco", plano):
            de = ["persona", "persona con chaleco, consciente"]
        elif re.search(r"chaleco", plano) and not re.search(r"(?:sin|no (?:llev|ten|port)\w*(?: puesto)?)\s+(?:el |un )?chaleco", plano):
            de = ["persona con chaleco, consciente"]
        else:
            de = ["persona"]
        nombres = de + nombres
    return nombres


# ---------- Todo junto ----------

def leer(texto, ahora=None, elige=""):
    """{campos, entendido: [(qué, valor, por qué)], falta: [texto]}. Las horas de `campos`, en UTC."""
    ahora, texto = (ahora or datetime.now(timezone.utc)).replace(second=0, microsecond=0), unicodedata.normalize("NFC", texto)     # un Mac puede pegar la tilde aparte
    plano = normalizar(llano(texto))
    campos, entendido, falta = {}, [], []
    p, nota, no = _posicion(texto, plano, elige)
    campos.update(p or {})
    if no:
        falta.append(no)
    else:
        entendido.append(("LKP", p["posicion"], nota))
    h, nota, no = _hora(plano, ahora)
    campos.update(h or {})
    if no:
        falta.append(no)
    else:
        entendido.append(("Hora", nota, "margen de caída" if h["hora_hasta"] else ""))
    if o := _objetos(plano):
        campos["objetos"] = o
        entendido.append(("Objeto", " y ".join(x.capitalize() for x in o), "se calculan los dos supuestos" if len(o) == 2 else "se calculan todos" if len(o) > 2 else ""))
    else:
        falta.append("Objeto: ¿persona, balsa, kayak, embarcación…?")
    if e := eslora(plano):
        campos["eslora"] = f"{e:g}".replace(".", ",")
        entendido.append(("Eslora", campos["eslora"] + " m", "para el ancho de barrido"))
    atras = bool(re.search(r"(?<!, )de donde (?:vino|viene|venia|procede|salio|cayo|pudo)|hacia atras|backtrack|posible (?:zona|lugar) (?:de|del) (?:naufragio|caida|origen)|(?:buscar|calcular|hallar|estimar|averiguar|cual (?:es|fue|era)|conocer|saber) (?:el |su )?(?:punto de )?origen|origen (?:de la deriva|del (?:cuerpo|objeto|resto)|desconocido)", plano))
    campos["hacia_atras"] = atras
    entendido.append(("Sentido", "Hacia atrás" if atras else "Hacia delante", "pides de dónde vino" if atras else ""))
    if re.search(r"\b(?:viento|corriente|ola|olas|oleaje)\b", plano):
        falta.append("El viento, la corriente y la ola del texto no se usan: los baja GARBÍ. Los tuyos, en MANUAL")
    return {"campos": campos, "entendido": entendido, "falta": falta}
