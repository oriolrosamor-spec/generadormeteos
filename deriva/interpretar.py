"""La hipótesis contada con palabras -> una o varias hipótesis con sus campos, y lo que falta por preguntar. Sin IA ni internet.

Son reglas escritas a mano. `hipotesis.py` lee posición, hora y objeto; aquí se decide qué tipo de caso es (última posición, salió y no llegó,
radiobaliza), se separan los supuestos que cambian la búsqueda y se entienden las contestaciones. Lo que no se entiende se pregunta: nunca se inventa.
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import numpy as np

from . import contexto, dicho
from . import hipotesis as H
from .geo import a_geo, componentes, leer_posicion, texto_posicion
from .objetos import DERIVANTES
from .unidades import distancia

BALEARES, CERCA_MN = (39.4, 2.9), 200
PUERTO_IBIZA = ("Puerto de Ibiza", 38.905, 1.447)       # se llama como la isla
# Andar de cada tipo de buque, en nudos, si no se dice. Son supuestos de servicio, no datos del caso: se avisa siempre.
ANDARES = ((r"fast ferry|alta velocidad|\bhsc\b|fast cat", (26, 36), "un ferry rápido"), (r"ferry|ferri\b|ro-?pax|buque de pasaje", (16, 24), "un ferry"), (r"crucero(?! de)", (14, 21), "un crucero"), (r"portacontenedores", (13, 20), "un portacontenedores"),
           (r"mercante|carguero|petrolero|quimiquero|granelero|bulkcarrier|gasero|buque|ro-?ro", (10, 16), "un mercante"), (r"pesquero|arrastrero|palangrero", (6, 10), "un pesquero"), (r"patera|cayuco", None, ""), (r"motos? (?:de agua|nautica)|jet ?ski", (10, 30), "una moto de agua"),
           (r"velero|catamaran|a vela", (4, 7), "un velero"), (r"lancha|semirrigida|zodiac|neumatica", (8, 25), "una lancha"), (r"motora|yate|fueraborda|embarcacion (?:de recreo|deportiva)", (8, 20), "una embarcación a motor"), (r"llaut|menorquin", (5, 10), "un llaüt"),
           (r"kayak|piragua|canoa", (2, 4), "un kayak"), (r"paddle|\bsup\b|tabla", (1.5, 3), "una tabla a remo"))
GRANDES = re.compile(H._BUQUE + r"|\bbuque|pesquero")
ARGELIA_LAT = 37.6
CON_BALIZA = {"EPIRB": ["balsa con lastre", "radiobaliza suelta"], "ELT": ["balsa con lastre", "persona con chaleco, consciente"], "PLB": ["persona con chaleco, consciente"]}
PERSONAS = ["persona", "persona con chaleco, consciente"]
LIGEROS = {"kayak", "tabla de surf", "windsurf", "kitesurf", "moto de agua", "patín de pedales", "flotador o colchoneta", "vela ligera"}
CON = {"kayak": "el kayak", "windsurf": "el windsurf", "tabla de surf": "la tabla", "kitesurf": "la tabla de kite", "moto de agua": "la moto", "patín de pedales": "el patín", "flotador o colchoneta": "el flotador", "vela ligera": "la embarcación"}
CASCOS = {"velero", "velero a palo seco", "barca con consola", "pesquero", "lancha", "embarcación deportiva", "patera", "velero desarbolado"}

SALE = r"(?<!no )(?:salio|salieron|salida|saliendo|sale|zarpo|zarparon|partio|partieron|embarco)"
HACIA = r"(?:hacia|(?:con )?(?:destino|rumbo)(?: al?)?|para|direccion(?: al?)?|al?(?! las? \d| (?:unos |unas )?\d))"
RUTAS = (re.compile(rf"\b{SALE}\b(?P<medio>[^.;]{{0,60}}?)\bde(?:sde)?l?\s+(?P<a>[^.;]+?)\s+{HACIA}\s+(?P<b>[^.;]+)"),
         re.compile(rf"\b{SALE}\b(?P<medio>[^.;]{{0,60}}?)\b(?:hacia|(?:con )?(?:destino|rumbo) a)\s+(?P<b>[^.;]+?)\s+desde\s+(?P<a>[^.;]+)"),
         re.compile(rf"\b(?:iba|iban|navegaba|navegaban|navegando|cubr\w+|hac\w+|ruta|linea|travesia|trayecto|viaj\w+|ferry|ferri|ropax|crucero|mercante|buque|velero|catamaran|motora|barco|lancha|yate|pesquero|patera|cayuco|embarcacion|llaut|semirrigida|nautica|motor|recreo|retrasad[oa]|portacontenedores|petrolero|carguero|granelero|quimiquero|bulkcarrier|gasero|pasaje|bandera|francesa?|aleman|italian[oa]|ingles|moto|neumatica|zodiac|tripulantes?|eslora|metros)\b(?=(?P<medio>[^.;,]{{0,40}}?)\b(?:de|desde)l?\s+(?P<a>[^.;]+?)\s+{HACIA}\s+(?P<b>[^.;]+))"),
         re.compile(r"\b(?:iba|navegaba|navegando|ruta|travesia|trayecto|ferry|ferri|buque|velero|barco|lancha|yate|pesquero|embarcacion)\b(?P<medio>[^.;,]{0,40}?)\bentre\s+(?P<a>[^.;]+?)\s+[ye]\s+(?P<b>[^.;]+)"))
GUION = re.compile(r"\b(?:ruta|linea|ferry|ferri|ropax|crucero|mercante|portacontenedores|pasaje|velero|catamaran|motora|lancha|yate|barco|buque|travesia|trayecto|retrasad[oa]|recreo|fueraborda|alquiler|embarcacion|patera|cayuco|deportiva|motor|semirrigida|llaut|aleman|frances|francesa)\s+(?=(?P<todo>[a-z' ]+?(?:\s*-\s*[a-z' ]+)+))")
# Cada extremo por su lado, para lo que no va en una sola frase: «debía estar ya en Palma. Dejó Sète el lunes».
ADONDE = re.compile(r"\b(?:ir|llegar|llegado|arribar|arribado|dirig\w+|estar(?: ya)?|esperad[oa]s?|esperaban?|destino|rumbo|hacia)\s*:?\s*(?:(?:al?|en|hacia|para)\s+)?(?P<b>[^.;]+)")
DEDONDE = re.compile(rf"\b(?:{SALE}\b[^.;]{{0,60}}?\bde(?:sde)?l?|{SALE}\s*:|dejo|dejaron|abandono|desde|procedentes? del?|proviene de|viene de|origen\s*:?)\s+(?P<a>[^.;]+)")
CUANDO = re.compile(r"\b(?:el )?(?:dia )?\d{1,2} (?:de )?(?:" + "|".join(H.MESES) + r")\b(?: de \d{4})?|\b(?:el )?dia \d{1,2}\b|\b(?:de|por|en) (?:la )?(?:madrugada|manana|tarde|noche)\b|\b(?:el|del) (?:" + "|".join(H.SEMANA) + r")(?: pasado)?\b")
DE_A = re.compile(r"\bde(?:sde)?l?\s+(?=(?P<a>[^.;,]+?)\s+(?:al?|hacia|hasta)\s+(?P<b>[^.;]+))")
SALE_DE = re.compile(rf"\b{SALE}\b[^.;]{{0,60}}?\bde(?:sde)?l?\s+(?P<a>[^.;]+)")
CORTE = re.compile(r"[,;:.()\n]|\b(?:el (?=\d|lunes|martes|miercoles|jueves|viernes|sabado|domingo)|salio|sale|salida|sin|no|se|iba|visto|rumbo|destino|ultima|a las?|sobre las?|desde las?|anoche|ayer|anteayer|hoy|esta|este|hace|con|hacia|y no|y que|que|el dia|(?<!cala )(?<!son )(?<!platja )en|cuando|entre|de madrugada|por la)\b|\d")
NUDOS = re.compile(r"(\d+(?:[.,]\d+)?)(?:\s*(?:a|o|-|y)\s*(\d+(?:[.,]\d+)?))?\s*(?:nudos|kts?\b|kn\b)")
VIENTO = re.compile(r"viento|tramontana|mestral|levante|poniente|garbi|xaloc|siroco|llebeig|gregal|racha|corriente")
PARTES = ((r"anoche|(?:por|de|en) la noche", 20, 30), (r"madrugada|esta noche", 0, 6), (r"al (?:amanecer|alba)|primera hora(?! de la tarde)", 5, 9), (r"(?:por|de|en) la manana|esta manana", 6, 12), (r"atardecer|anochecer|ultima hora de la tarde", 18, 22), (r"(?:por|de|en) la tarde|esta tarde", 12, 20))
APURO = re.compile(r"hund|volc|vuelc|naufrag|incend|abandon|se fue a pique|via de agua|zozobr")
VACIO = re.compile(r"vaci[oa]|sin (?:nadie|ocupante|tripulante|persona)|abandonad|a la deriva y vac")
HALLADO = re.compile(r"(?<!no )(?<!sin )(?:(?:ha|han|hemos) |se (?:ha |han )?)?(?:encontrad[oa]|encuentr\w+|aparec\w+|hallad[oa]|localiza(?:d[oa]|n)?|halla(?:n)?|recuperad[oa]|avistad[oa])\b")


def _coma(v, d=0):
    return f"{v:.{d}f}".replace(".", ",")


def _mensaje(e):
    return str(e).replace(": pulsa en el mapa o escribe las coordenadas", "")


def _sitio(trozo, patera=False):
    """(texto para el campo, nombre, (lat, lon) o None si es una isla) del lugar con el que empieza el trozo. ValueError si no se sabe cuál."""
    from . import toponimia
    if r := H._de_isla(trozo):                  # «Cala Fornells en Menorca»: la isla decide
        return f"{r[0]} · {texto_posicion(*r[1:])}", r[0], r[1:]
    corte = CORTE.search(trozo, 1)
    entero = (trozo[:corte.start()] if corte else trozo).split()[:5]
    for n in range(len(entero), 0, -1):
        if r := toponimia.region(" ".join(entero[:n])):      # una costa entera: «Francia», «el Estrecho»
            return r["nombre"], r["nombre"], None
    trozo = re.sub(r"^(?:el |la |los |las )?(?:puerto deportivo|club nautico|puerto|playa|costa|cala|faro|zona) (?:del? |de la )?(?=\w)", lambda m: m[0] if re.search(r"playa|cala", m[0]) else "", trozo.strip())
    corte = CORTE.search(trozo, 1)
    palabras = (trozo[:corte.start()] if corte else trozo).split()[:6]
    fallo = None
    for n in range(len(palabras), 0, -1):
        dicho = " ".join(palabras[:n])
        k = H.clave(dicho)
        if not k:
            continue
        if k == ("port", "eivissa") or k == ("eivissa",) and not patera or toponimia.manda(dicho):
            nombre, lat, lon = PUERTO_IBIZA if k[-1] == "eivissa" else toponimia.puerto(dicho)
            return nombre if k[-1] != "eivissa" and toponimia.manda(nombre) else f"{nombre} · {texto_posicion(lat, lon)}", nombre, (lat, lon)
        if H.costa(dicho):
            return H._isla(dicho), H._isla(dicho), None
        try:
            nombre, lat, lon = H.situar(dicho)
            if _en_seco(lat, lon, 0.5):         # de Sant Miquel se sale por el Port de Sant Miquel
                for clase in ("port", "cala", "platja"):
                    if cerca := [h for h in H.lugares().get((clase, *H.clave(dicho)), []) if distancia([(lat, lon), h[2:]]) < 5]:
                        _, nombre, lat, lon = min(cerca)
                        return f"{nombre} · {texto_posicion(lat, lon)}", nombre, (lat, lon)
            return nombre, nombre, (lat, lon)
        except ValueError as e:
            if "Hay varios" in str(e):
                from .nomenclator import buscar
                cerca = [x for x in buscar(dicho) if H.clave(x["nombre"]) == k and distancia([BALEARES, (x["lat"], x["lon"])]) < CERCA_MN]
                if cerca and all(distancia([(x["lat"], x["lon"]), (cerca[0]["lat"], cerca[0]["lon"])]) <= H.MISMO_SITIO_MN for x in cerca):
                    x = cerca[0]
                    return f"{x['nombre']} · {texto_posicion(x['lat'], x['lon'])}", x["nombre"], (x["lat"], x["lon"])
            if fallo is None or "Hay varios" in str(e):
                fallo = e
    raise ValueError(_mensaje(fallo) if fallo else "No sé de qué sitio hablas")


DE_SALIDA = r"sal(?:e|io|ieron|ida|ido|iendo)|zarp\w+|part(?:io|ieron|ida)|dej[oa]\w*|embarc(?:o|aron|ado|ados)|amarras|echad[oa]s?|botad[oa]s?|desde|origen|proced\w+|abandon\w+"
DE_LLEGADA = r"lleg\w+|destino|hacia|hasta|rumbo|camino|objetivo|recal\w+|alcanz\w+|cruz\w+|arrib\w+|desembarc\w+|recuento|ir|iba|iban|dirig\w+|esperad\w+|esperan|pretend\w+|entrar|entrada"


@lru_cache(maxsize=1)
def _conocidos():
    """Claves de los puertos, pueblos y costas de los que se sale o a los que se va: nada de parajes, que se confunden con palabras corrientes."""
    from . import toponimia
    return {*toponimia._puertos(), *toponimia._regiones(), *H.ISLAS, *(k for k, hs in H.lugares().items() if min(h[0] for h in hs) <= 2 or len(k) > 1 and k[0] in ("cala", "port", "son")), *(H.clave(x) for x in H._argelia())}


def _nombrados(plano, patera=False):
    """[(posición, sitio)] de los puertos y costas que se nombran, en orden y sin repetir."""
    palabras, salida, i = list(re.finditer(r"[a-z0-9']+", plano)), [], 0
    while i < len(palabras):
        for n in range(min(5, len(palabras) - i), 0, -1):
            a, b = palabras[i].start(), palabras[i + n - 1].end()
            k = H.clave(plano[a:b])
            if re.search(r"[.,;:/()]", plano[a:b]) or not k or k not in _conocidos() or len(k) == 1 and (len(k[0]) < 3 or k[0] in H.GENERICAS | H.SUELTAS) or H.clave(palabras[i][0]) == ():
                continue
            try:
                s = _sitio(plano[a:b], patera)
            except ValueError:
                continue
            if k == ("linea",) and not plano.startswith("la linea de la", max(a - 3, 0)):      # «línea Dénia-Ibiza»
                continue
            if s[1] not in [x[1] for _, x in salida]:
                salida.append((a, s))
            i += n - 1
            break
        i += 1
    return salida


def _por_papeles(plano, patera):
    """{origen, destino, orden} de dos sitios nombrados, por la palabra que llevan más cerca; `orden` si solo lo dice el orden en que se nombran."""
    hay = _nombrados(plano, patera)
    if len(hay) != 2:
        return None
    papel = []
    for i, (a, _) in enumerate(hay):
        antes = plano[max(hay[i - 1][0] if i else 0, a - 70):a]
        antes = re.split(r"[.;](?!\d)", antes)[-1]
        s, l = ([m.end() for m in re.finditer(rf"\b(?:{r})\b", antes)] for r in (DE_SALIDA, DE_LLEGADA))
        papel.append(None if not s and not l else "origen" if max(s, default=-1) > max(l, default=-1) else "destino")
    otro = {"origen": "destino", "destino": "origen"}
    if papel[0] and papel[0] == papel[1]:
        return None
    orden = papel == [None, None]
    if orden and not re.search(r"\b(?:linea|ruta|travesia|trayecto|zarp\w+|sal(?:e|io|ida)|naveg\w+|retras\w+|velero|catamaran|lancha|motora|yate|barco|buque|mercante|ferry|pesquero|llaut|embarcacion|semirrigida|trackline)\b", plano):
        return None
    uno = papel[0] or otro.get(papel[1]) or "origen"
    return {uno: hay[0][1], otro[uno]: hay[1][1], "orden": orden}


A_DONDE = "Destino: ¿hacia dónde iba? Dilo así, «hacia Cabrera». Si solo salió a dar una vuelta, di dónde se vio por última vez"


def _ruta(plano, patera):
    """{origen, destino: [(campo, nombre, punto)], falta: [texto]} si alguien salió de un sitio hacia otro; None si no se cuenta eso."""
    fallos, plano = None, re.sub(r"  +", " ", CUANDO.sub(" ", plano))       # «el 17 de agosto de madrugada de Mahón»: ese «de» no es un sitio
    plano = re.sub(r"\b(?:velero|lancha|barco|yate|embarcacion|ferry|mercante|buque) (?:(?:en|con|de) )?(?=(?:ruta|travesia|trayecto|linea) )", "", dicho.sitios(plano))
    for m in GUION.finditer(plano):        # «ferry Valencia-Palma»; «Port-Vendres - Palma» también lleva guion dentro
        partes = re.split(r"\s*-\s*", m["todo"])
        for i in range(1, len(partes)):
            try:
                return {"origen": _sitio(" ".join(partes[:i]), patera), "destino": _sitio(" ".join(partes[i:]), patera), "falta": [], "sale": False}
            except ValueError:
                pass
    plano = dicho.una(plano)
    for r in RUTAS:
        for m in r.finditer(plano):
            sitios, falta = {}, []
            for k, g in (("origen", "a"), ("destino", "b")):
                try:
                    sitios[k] = _sitio(m[g], patera)
                except ValueError as e:
                    falta.append(f"{'Salida' if k == 'origen' else 'Destino'}: {e}")
            if len(sitios) == 2:
                return {**sitios, "falta": [], "sale": bool(re.match(SALE, m[0]))}
            if sitios and fallos is None and re.match(SALE, m[0]):
                fallos = {**sitios, "falta": falta, "sale": True}
    for m in DE_A.finditer(plano):       # «de Blanes a Cala d'Or», donde sea, si los dos son sitios
        try:
            a, b = _sitio(m["a"], patera), _sitio(m["b"], patera)
        except ValueError:
            continue
        if a[1] != b[1]:
            return {"origen": a, "destino": b, "falta": [], "sale": False}
    suelto = {}
    for k, g, r in (("origen", "a", DEDONDE), ("destino", "b", ADONDE)):
        for m in r.finditer(plano):
            try:
                suelto[k] = _sitio(m[g], patera)
                break
            except ValueError:
                pass
    if len(suelto) == 2 and suelto["origen"][1] != suelto["destino"][1]:
        return {**suelto, "falta": [], "sale": True}
    if p := _por_papeles(plano, patera):
        return {"origen": p["origen"], "destino": p["destino"], "falta": [], "sale": True, "orden": p["orden"]}
    if fallos is None and (m := SALE_DE.search(plano)):
        try:
            fallos = {"origen": _sitio(m["a"], patera), "falta": [A_DONDE], "sale": True}
        except ValueError:
            pass
    if dicho.SIN_NOMBRE.search(plano) and "origen" not in (fallos or {}):      # «sale de puerto», sin decir de cuál
        fallos = {**({k: v for k, v in fallos.items()} if fallos else {}), **({"destino": suelto["destino"]} if "destino" in suelto else {}), "sale": True}
        fallos["falta"] = ["Salida: ¿de qué puerto salió?"] + ([] if "destino" in fallos else [A_DONDE])
    return fallos


def _tramo(plano, ahora):
    """(primera, última) hora de «anoche», «esta mañana»…; None si no lo dice o si aún no ha llegado."""
    dia, fijo = H._dia(plano, ahora)
    parte = next(((a, b) for r, a, b in PARTES if re.search(r, plano)), None)
    if dia and (fijo or parte or re.search(r"\bhoy\b", plano)):
        base, (a, b) = datetime(dia.year, dia.month, dia.day), parte or (0, 24)
        if "anoche" in plano:
            a, b = 20, 30
        for dias in (0, 1) if not fijo and not re.search(r"\bhoy\b|\best[ae] ", plano) else (0,):      # «por la tarde», sin día: la última que hubo
            t = [(base + timedelta(days=-dias, hours=h)).replace(tzinfo=H.LOCAL).astimezone(timezone.utc) for h in (a, b)]
            if t[0] < ahora:
                return t[0], min(t[1], ahora)
        return None
    return None


def _iso(t):
    return f"{t:%Y-%m-%dT%H:%M}"


def _dicha(a, b=""):
    d = [datetime.strptime(x, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc) for x in (a, b) if x]
    return " a ".join(f"{t.astimezone(H.LOCAL):%d/%m %H:%M} local ({t:%H:%M} UTC)" for t in d)


def _nudos(plano):
    for m in NUDOS.finditer(plano):
        if not VIENTO.search(re.split(r"[.,;]", plano[:m.start()])[-1] + re.split(r"[.,;]", plano[m.end():m.end() + 14])[0]):
            v = sorted(float(x.replace(",", ".")) for x in m.groups() if x)
            if 0.5 <= v[0] and v[-1] <= 60:
                return v
    return []


def _nombrado(texto, plano):
    """(nombre, lat, lon) del primer sitio conocido que se nombra en el texto, con mayúscula; si solo hay uno repetido, cuáles son, en texto; None si no hay."""
    repetido = None
    for m in re.finditer(r"(?:\b(?:cala|playa|platja|punta|cap|cabo|puerto|port|isla|illa|faro|es|sa|ses)\s+(?:d[e']\s*(?:la |ses |sa |es )?)?)?[A-ZÀ-Ú][\w'’·À-ú]+(?:\s+(?:d[e']\s*(?:la |ses |sa |es )?)?[A-ZÀ-Ú][\w'’·À-ú]+)*", texto):
        trozo = plano[m.start():m.end()]
        if H.clave(trozo) and trozo not in H.RUMBOS and not re.fullmatch(r"(?:mob|utc|se|una?|el|la|hombre|persona\w*|mayday|epirb|plb|elt)", trozo):
            try:
                _, nombre, punto = _sitio(trozo)
                if punto and (distancia([BALEARES, punto]) < CERCA_MN or H.clave(trozo) in _conocidos()):       # «Tabla» no es un pueblo de Asturias
                    return nombre, *punto
            except ValueError as e:
                if "Hay varios" in str(e) and len(H.clave(trozo)) > 1:
                    repetido = repetido or str(e)
    return repetido


BANO = re.compile(r"\bban(?:aba|ando|ist|arse)|nada(?:r\b|dor|ba|ndo)|playa|platja|orilla|socorrista|vigilante|flotando|mar adentro|\bcala\b")


def _nombre_cerca(p):
    return next((h[1] for hs in H.lugares().values() for h in hs if abs(h[2] - p[0]) < 1e-6 and abs(h[3] - p[1]) < 1e-6), "")


def _en_seco(lat, lon, mn=1.0):
    """Si es tierra, y todo lo de alrededor a esas millas: ahí no hay nadie en el mar."""
    from .derrota import _tierra
    x, y = zip((0, 0), *(componentes(a, r) for a in range(0, 360, 15) for r in (mn / 2, mn)))
    return bool(_tierra(*a_geo(np.array(x), np.array(y), lat, lon)).all())


def _mar_adentro(lat, lon, mn=0.5):
    """El punto a media milla de la orilla por el lado más abierto al mar; None si alrededor no hay mar."""
    from .derrota import _tierra
    g = np.arange(0, 360, 10)
    def mar(r):
        x, y = zip(*(componentes(a, r) for a in g))
        return ~_tierra(*a_geo(np.array(x), np.array(y), lat, lon))
    abierto = sum(mar(r) for r in (0.5, 1, 1.5, 2, 3)) / 5
    if abierto.max() < 0.6:
        return None
    suave = sum(np.roll(abierto, k) for k in range(-6, 7)) + abierto
    a = g[int(np.argmax(np.where(abierto >= 0.6, suave, -1)))]
    for r in (mn, 2 * mn, 3 * mn):
        p = tuple(float(v) for v in a_geo(*componentes(a, r), lat, lon))
        if not _tierra(*p)[0]:
            return p
    return None


# ---------- Una lectura ----------

def _juntar(dichos, ahora, elige=""):
    """(campos, pistas, notas): lo que da `hipotesis.leer` en cada intervención; lo último dicho de cada cosa manda."""
    campos, faltas, notas, sitio = {}, {}, {}, None
    for i, t in enumerate(dichos):
        if i:       # una contestación: «las 17:30», «3 millas al sur»
            t = re.sub(r"^\s*(las? \d)", r"a \1", t, flags=re.I)
            if sitio and re.search(rf"{H.CANTIDAD}\s*{H.UNIDAD}", p := H.normalizar(H.llano(t))) and not any(r.search(p) for r in H.A_MILLAS) and re.search(H.RUMBO, p):
                corte = re.search(r"[.,;]", p)
                t = (t[:corte.start()] if corte and len(p) == len(t) else t).rstrip() + f" de {sitio}" + (t[corte.start():] if corte and len(p) == len(t) else "")
        d = H.leer(t, ahora, elige)
        nuevo = d["campos"]
        if "posicion" in nuevo:
            campos.pop("cerca", None)
            campos.pop("navegacion", None)
        if i and "objetos" not in nuevo and re.search(r"chaleco|neopreno|traje de superv|fallecid", H.llano(t)):      # «sí, con chaleco»
            if o := H._objetos(H.normalizar(H.llano(t + ". " + dichos[0]))):
                nuevo["objetos"] = o
                notas["Objeto"] = ("", "se calculan los dos supuestos" if len(o) == 2 else "")
        campos |= {k: v for k, v in nuevo.items() if k != "hacia_atras" or v or not i}
        for que, valor, nota in d["entendido"]:
            notas[que] = (valor, nota)
        faltan = {("LKP" if f.startswith(("Posición", "Hay más", "Hay varios")) else f.split(":")[0]): f for f in d["falta"]}
        for que, texto in faltan.items():
            if not i or que == "Nota" or "varios sitios" in texto or "distancia y rumbo" in texto:
                faltas[que] = texto
        for que, clave in (("LKP", "posicion"), ("Hora", "hora"), ("Objeto", "objetos")):
            if clave in campos:
                faltas.pop(que, None)
        if m := re.search(r"distancia y rumbo de (.+?)\? Dilo", faltas.get("LKP", "")):
            sitio = m[1]
        if "varios sitios" in faltas.get("LKP", "") and not (elige and "posicion" not in campos and (x := H._elegido([f"{a} ({texto_posicion(*b)})" for a, *b in H.varios(faltas["LKP"])], elige))):
            continue        # se pregunta cuál: no se pone otro
        if "varios sitios" in faltas.get("LKP", ""):
            sitio, campos["cerca"] = x[0], [x[1], x[2]]
            faltas["LKP"] = f"Posición: ¿a qué distancia y rumbo de {sitio}? Dilo así, «3 millas al sur de {sitio}», o pulsa en el mapa"
        if "posicion" not in campos and "cerca" not in campos and (x := _nombrado(t, H.llano(t))):
            if isinstance(x, str):
                faltas["LKP"] = x + ". Ponla abajo o pulsa en el mapa"
                if not (elige and (x := H._elegido([f"{a} ({texto_posicion(*b)})" for a, *b in H.varios(x)], elige))):
                    continue
            sitio, campos["cerca"] = x[0], [x[1], x[2]]
            faltas["LKP"] = f"Posición: ¿a qué distancia y rumbo de {sitio}? Dilo así, «3 millas al sur de {sitio}», o pulsa en el mapa"
        elif "posicion" not in campos and "cerca" not in campos:       # todo en minúsculas: «salió de cala agulla»
            for m in re.finditer(r"(?:^|, ?|: ?|\b(?:de|desde|en|del|frente a|delante de|al?)\s+)(?=(.{4,40}))", H.llano(t)):
                if isinstance(x := H.buscar_lugar(m[1]), tuple):
                    sitio, campos["cerca"] = x[0], [x[1], x[2]]
                    faltas["LKP"] = f"Posición: ¿a qué distancia y rumbo de {sitio}? Dilo así, «3 millas al sur de {sitio}», o pulsa en el mapa"
                    break
    return campos, faltas, notas


SOLO = re.compile(r"solitari[oa]|(?:unic[oa]|un sol[oa]|una sola) (?:tripulante|persona|ocupante)|tripulante unic[oa]|\b(?:1|una) persona\b|(?:va|iba|navega\w*|viaja\w*|persona|mayor|hombre|mujer|patron|padre|anos) sol[oa]\b")


def _pais(nombre, punto):
    """Servicio de búsqueda que manda en el sitio de donde se salió o a donde se iba, si no es España."""
    de = {"Mediterráneo francés": "fr", "Golfo de León": "fr", "Costa Azul": "fr", "Córcega": "fr", "Cerdeña": "it", "Sicilia": "it", "Liguria": "it", "Italia": "it", "Marruecos": "ma", "Túnez (costa)": "tn"}.get(nombre) or ("dz" if nombre.startswith("Argelia") else None)
    if punto and nombre not in ("Ceuta", "Melilla", "Gibraltar"):
        la, lo = punto
        de = ("it" if lo > 7.53 and la > 43.6 or lo > 7.9 and la < 41.33 and la > 38.5 or lo > 9.6 and la > 37.4 else "fr" if la > 42.44 and lo > 3.1 or la > 41.3 and lo > 8.4 else
              "tn" if la < 37.5 and lo > 8.65 else "dz" if la < H_ARGELIA and lo > -2.2 else "ma" if la < 35.93 and lo <= -2.0 else None)
    return {"fr": "MRCC La Garde (Francia)", "it": "MRCC Roma (Italia)", "dz": "el MRCC de Argelia", "ma": "MRCC Rabat (Marruecos)", "tn": "el servicio SAR de Túnez"}.get(de)


H_ARGELIA = 37.2


LARGO_DIAS = 7


def _amplitud(campos, ahora):
    """Aviso si desde que pudo empezar a derivar ha pasado tanto que la zona va a ser enorme. El cálculo se puede hacer igual."""
    t = (campos.get("travesia", {}).get("salida") or [campos.get("hora")])[0]
    if not t or campos.get("hacia_atras"):
        return None
    dias = (ahora.replace(tzinfo=None) - datetime.fromisoformat(t)).total_seconds() / 86400
    return None if dias < LARGO_DIAS else (f"{dias:.0f} días transcurridos: la zona será previsiblemente muy superior a la que pueden cubrir los medios. El cálculo queda como referencia; "
                                         "antes de asignar medios de búsqueda conviene acotarlo con un último contacto, un avistamiento o el AIS")


_PIERDE = re.compile(r"ultim\w+ (?:contacto|noticia|comunicacion|posicion|vez|llamada)|desapar\w+|perdi\w+|visto|vieron|avista\w+")
_LUGAR = re.compile(rf"(?:(?P<mn>\d+(?:[.,]\d+)?) (?:mn|millas?)(?: nauticas)?,? )?(?:justo )?(?:(?:al?|hacia el|por el) (?P<r>{H._R}) del?|(?P<j>llegando a|entrando en|a la altura de|cerca del?|frente a|por el traves de|pasad[oa]) (?:la |el )?(?:isla de )?)\s*(?P<s>[^.,;]+)")
CENTRO = {"Ibiza": (38.98, 1.43), "Mallorca": (39.62, 2.99), "Menorca": (39.96, 4.08), "Formentera": (38.70, 1.45)}
MARGEN_MN = 15          # a cada lado, si solo se dice «al sur de Ibiza»


def _navega(plano, objetos):
    """Cómo de cerca de la costa iba: «altura» un buque; «cabotaje» una embarcación menor; "" si no se supone nada (pateras, pesqueros en faena, personas)."""
    if re.search(H._BUQUE + r"|\bbuque|mercante|ferry|ferri\b|ro-?pax|crucero(?! de)|petrolero|carguero|portacontenedores|granelero|quimiquero|gasero|remolcador", plano):
        return "altura"
    e = H.eslora(plano)
    if not set(objetos) & ((CASCOS - {"patera", "pesquero"}) | LIGEROS):
        return ""
    return "cabotaje" if not e or float(e) < 24 else "altura"


def _contacto(plano, ruta, patera, navega=""):
    """{que, puntos, hecho, millas, supuesto}: dónde de la ruta se perdió el contacto, si se dice; None si no."""
    from . import derrota
    a, b = ruta["origen"][2], ruta["destino"][2]
    if not a or not b:
        from .travesia import Travesia
        from .toponimia import region
        def medio(x):
            r = region(x[1])
            return Travesia.medio([(p["lat"], p["lon"]) for p in r["costa"]]) if r and r["costa"] else None
        a, b = a or medio(ruta["origen"]), b or medio(ruta["destino"])
    if not a or not b:
        return None
    for m in _LUGAR.finditer(plano):
        frase = re.split(r"[.;]", plano[:m.start()])[-1]
        if not _PIERDE.search(frase):
            continue
        sitio = re.split(r"\b(?:ayer|hoy|anoche|a las|sobre las|sin|con|el \d|hace|de madrugada|por la|y)\b", m["s"])[0].strip()
        try:
            nombre, p = (isla, CENTRO[isla]) if (isla := H._isla(sitio)) in CENTRO else _sitio(sitio, patera)[1:]
        except ValueError:
            continue
        if not p:
            continue
        camino = (tuple(a), *derrota.giros(tuple(a), tuple(b), navega=navega), tuple(b))
        pasos = np.concatenate([np.linspace(u, v, max(int(derrota.millas(u, v)), 2), endpoint=False) for u, v in zip(camino, camino[1:])] + [[camino[-1]]])
        hecho = np.r_[0, np.cumsum(np.hypot(np.diff(pasos[:, 0]), np.diff(pasos[:, 1]) * np.cos(np.radians(pasos[1:, 0]))) * 60)]
        x, y = (pasos[:, 1] - p[1]) * np.cos(np.radians(p[0])) * 60, (pasos[:, 0] - p[0]) * 60
        lejos, hacia = np.hypot(x, y), H.RUMBOS.get(m["r"])
        que = plano[m.start():m.start("s")].strip() + " " + nombre
        if m["mn"] and hacia is not None:
            punto, otra = _a_millas(p, hacia, float(m["mn"].replace(",", ".")))
            if otra:
                que += ", contadas desde la isla que queda en medio"
            k = int(np.hypot(pasos[:, 0] - punto[0], (pasos[:, 1] - punto[1]) * .77).argmin())
            return {"que": que, "puntos": [punto], "hecho": float(hecho[k]), "supuesto": False, "camino": camino, "k": k, "pasos": pasos}
        sirve = np.ones(len(x), bool) if hacia is None else np.abs((np.degrees(np.arctan2(x, y)) - hacia + 180) % 360 - 180) <= 45
        if not sirve.any() or lejos[sirve].min() > 80:
            continue
        k = len(pasos) - 1 if m["j"] and m["j"].startswith(("llegando", "entrando")) and lejos[-1] < 15 else int(np.where(sirve, lejos, np.inf).argmin())
        i, j = (int(np.abs(hecho - np.clip(hecho[k] + d, 0, hecho[-1] - 2)).argmin()) for d in (-MARGEN_MN, MARGEN_MN))
        return {"que": que, "puntos": [tuple(map(float, pasos[i])), tuple(map(float, pasos[j]))], "hecho": float(hecho[k]), "supuesto": True, "camino": camino, "k": i, "pasos": pasos}
    return None


def _antes(q, c):
    """Si ese vértice de la ruta ya se había pasado al perder el contacto."""
    k = int(np.hypot(c["pasos"][:, 0] - q[0], c["pasos"][:, 1] - q[1]).argmin())
    return k < c["k"]


def _a_millas(p, hacia, mn):
    """(punto, si hay otra isla en medio): a `mn` de la costa por ese rumbo, saliendo de un punto que puede estar tierra adentro; si ahí hay otra isla, a `mn` de ella."""
    from .derrota import _tierra
    d = np.arange(0, 45, .25)
    la, lo = a_geo(*componentes(hacia, d), *p)
    tierra = _tierra(la, lo)
    sale = 0 if not tierra[0] else d[int((~tierra).argmax())]
    otra = bool(tierra[(d > sale + .5) & (d <= sale + mn)].any())
    if otra:
        sale = d[np.flatnonzero(tierra)[-1]]
    return tuple(float(v) for v in a_geo(*componentes(hacia, sale + mn), *p)), otra


def _fase(plano, campos, objetos, ruta, baliza):
    """{fase, porque, primero: [texto]}: la fase de emergencia que sugiere lo contado y lo primero que mirar. La declara el SMC, no esto. Manual SAR II, 3.2 y 3.3."""
    persona, barco = any(o.startswith("persona") for o in objetos), bool(set(objetos) & CASCOS)
    if campos.get("hacia_atras"):
        return None
    primero = []
    if baliza:
        return {"fase": "Alerta", "porque": "señal de radiobaliza sin confirmar", "primero": ["Registro de la baliza: llamar al titular y a sus contactos", "Nueva posición en el siguiente paso de satélite", "Descartar activación por error en puerto"]}
    if ruta:
        primero = ["Comunicaciones: llamada general a buques, AIS, MMSI, móvil y última antena", "Radiobaliza registrada, balsa, combustible y víveres"]
        if persona and not barco:
            primero = ["Registro completo del buque y cámaras", "Derrota por AIS; que el buque y los que siguen su ruta vigilen", "Ropa y chaleco de quien falta"]
        elif "patera" in objetos:
            primero = ["Número de personas, menores, motor y combustible", "Aviso a buques y aeronaves en la ruta"]
        else:
            primero.append("Puertos y marinas de salida, de llegada y de abrigo en la ruta")
        fuera = list(dict.fromkeys(filter(None, (_pais(*ruta[k][1:]) for k in ("origen", "destino") if k in ruta))))
        primero = [f"Coordinación con {' y '.join(fuera)}"] * bool(fuera) + primero
    if persona and not barco or APURO.search(plano) or "patera" in objetos and not VACIO.search(plano):
        return {"fase": "Peligro", "porque": "persona en el agua o embarcación en apuros" if "patera" not in objetos or APURO.search(plano) else "embarcación no apta para la travesía",
                "primero": primero or (["Autoridades locales y socorristas: descartar que esté en tierra", "Testigo en el punto desde donde se le vio"] if BANO.search(plano) else ["Aviso a buques próximos", "Chalecos, ropa y número de personas"])}
    if ruta and not SOLO.search(plano) and not re.search(r"mayor|ancian|menor|enferm|averia|sin motor|temporal|mal tiempo", plano):
        return {"fase": "Incertidumbre", "porque": "sin noticias; pasa a alerta si fallan las comunicaciones y los puertos", "primero": primero}
    return {"fase": "Alerta", "porque": "sin noticias y con quien va a bordo en peor situación" if ruta else "embarcación o persona con dificultades", "primero": primero or ["Comunicaciones por VHF y móvil: estado, personas y fondeo posible", "Aviso a buques próximos"]}


def _supuestos(base, plano, objetos):
    """[(título, porqué, objetos, dudas)]: lo que cambia dónde buscar. El primero es lo que se ha dicho; los demás, lo que también cabe."""
    escrito = ("Lo que cuentas", "Con los datos del texto, sin suponer nada más", objetos, [])
    barcos, ligeros = [o for o in objetos if o in CASCOS], [o for o in objetos if o in LIGEROS]
    personas = [o for o in objetos if o.startswith("persona")]
    if objetos and set(objetos) <= set(DERIVANTES):
        va = ("Hacia dónde va", "Dónde estará y dónde puede ser un peligro para la navegación o llegar a la costa", objetos, ["Dar aviso a los navegantes de la zona, si procede"])
        viene = ("De dónde viene", "Hacia atrás, dónde pudo caer o empezar a derivar", objetos, ["Cruzar la zona de origen con los buques que pasaron y con las pérdidas de carga declaradas"] if "contenedor" in objetos[0] else ["Sin la fecha en que empezó a derivar, el origen queda muy abierto"])
        return [viene, va] if base.get("hacia_atras") or re.search(r"\bde donde (?:vino|viene|venia|procede|salio|cayo|pudo)|\borigen\b|where (?:it|did it) (?:comes?|came) from", plano) else [va, viene]
    if base.get("hacia_atras"):
        return [escrito]
    if barcos and not personas and APURO.search(plano):
        balsa = "balsa con lastre" in objetos
        r = [("En la balsa", "Se habla de una balsa: deriva con el viento, aparte del casco", ["balsa con lastre"], ["Confirmar si llegaron a subir y cuántos"])] if balsa else []
        r += [("En el agua", "La embarcación está en apuros: puede haber personas en el agua, que derivan mucho menos", PERSONAS, ["Confirmar chalecos y cuántas personas"]),
              (f"Con {'la patera' if barcos[0] == 'patera' else 'la embarcación'}", "Siguen a bordo o agarrados al casco, si flota", barcos, ["Confirmar si sigue a flote"])]
        return r
    if "travesia" in base and barcos and not personas and "patera" not in barcos:
        el = "el velero" if barcos[0].startswith("velero") else "la embarcación"
        r = [(f"A la deriva, con {el}", "Avería, mal tiempo o sin comunicaciones: sin gobierno, con la gente a bordo", barcos, [])]
        if SOLO.search(plano):
            r.append(("Cayó al agua", f"Iba una sola persona: {el} seguiría sin nadie y nadie habría avisado", PERSONAS, [f"Encontrar {el} vacío no cierra el caso: se recalcula hacia atrás desde ahí".replace("embarcación vacío", "embarcación vacía")]))
        return [*r, ("En balsa", "Abandono de la embarcación, si llevaba balsa", ["balsa con lastre"], ["Confirmar si llevaba balsa"])]
    if ligeros and not personas and not VACIO.search(plano) and re.search(r"kayakista|piraguista|surfista|persona|hombre|mujer|chic[oa]|nin[oa]|palista|tripulante|joven", plano):
        o = ligeros[:1]
        que = CON[o[0]]
        return [(f"Sigue con {que}", f"Lo normal es no separarse de {que}: flota y se ve mejor", o, []),
                (f"Separado de {que}".replace("de el ", "del "), f"Ha perdido {que}: en el agua el viento lo lleva mucho menos", PERSONAS, ["Confirmar chaleco o neopreno"])]
    if ligeros and VACIO.search(plano):
        que = CON[ligeros[0]]
        return [(f"De dónde viene {que}", f"Ha aparecido sin nadie: hacia atrás, dónde pudo empezar a derivar", ligeros, ["Confirmar desde cuándo falta su ocupante"])]
    return [escrito]


def interpretar(dichos, ahora=None, atras=False):
    """{mensaje, preguntas, hipotesis: [{titulo, porque, dudas, campos, entendido}]}. `dichos`: lo contado y cada contestación, por orden. Horas de los campos, en UTC.
    `atras`: se ha elegido BACKTRACK; una travesía sin posición manda sobre eso."""
    dichos = [unicodedata.normalize("NFC", d) for d in ([dichos] if isinstance(dichos, str) else dichos) if d.strip()]
    dichos, sabe = contexto.aparta(dichos)
    dichos, erratas = zip(*map(dicho.corrige, dichos)) if dichos else ((), ())
    dichos, erratas = list(dichos), list(dict.fromkeys(x for e in erratas for x in e))
    ahora = (ahora or datetime.now(timezone.utc)).replace(second=0, microsecond=0)
    entero = ". ".join(d.strip().rstrip(".") for d in dichos)
    plano = H.normalizar(H.llano(entero))
    campos, faltas, notas = _juntar(dichos, ahora, sabe.get("sitio", ""))
    objetos, dudas, preguntas = campos.get("objetos", []), [f"«{a}» se entiende como {b}" for a, b in erratas], []
    if "Hora" in faltas and HALLADO.search(plano) and "última noticia" in faltas["Hora"] and "varias" not in faltas["Hora"]:
        faltas["Hora"] = "Hora: ¿a qué hora se encontró?"
    if re.search(r"(?<![\d.,])[6789]\d{2}[ .-]?\d{3}[ .-]?\d{3}(?![\d.,])", entero):
        dudas.append("Parece que hay un teléfono en el texto: bórralo, no hace falta")
    hallado = HALLADO.search(plano) and (objetos and (VACIO.search(plano) or "persona fallecida" in objetos))
    if hallado:
        campos["hacia_atras"] = True
        if not atras:
            dudas.append("Se entiende que preguntas de dónde vino. Si no, elige FORWARD")
    elif atras and not campos.get("hacia_atras"):
        if "posicion" not in campos and _ruta(plano, "patera" in objetos):
            dudas.append("Salió y no llegó: se calcula en FORWARD. Para BACK hace falta dónde y cuándo se encontró algo")
        else:
            campos["hacia_atras"] = True

    # ----- Desde la playa: el supuesto es que empezó a derivar a la salida
    if "cerca" in campos and "posicion" not in campos and not campos.get("hacia_atras") and not set(objetos) & CASCOS and (set(objetos) & LIGEROS or BANO.search(plano) and any(o.startswith("persona") for o in objetos)) and "destino" not in (_ruta(plano, False) or {}) \
            and not any(re.match(r"\s*(?:iba )?(?:al?|hacia|para) (?!las? \d)", H.llano(t)) for t in dichos[1:]):
        sitio, punto = _nombre_cerca(campos["cerca"]), _mar_adentro(*campos["cerca"])
        if punto:
            campos["posicion"] = texto_posicion(*punto)
            campos.pop("cerca")
            faltas.pop("LKP", None)
            notas["LKP"] = (campos["posicion"], f"supuesta: media milla mar adentro{' de ' + sitio if sitio else ''}")
            dudas.append("Posición supuesta, a la salida de la playa: confirmar distancia y rumbo de la última vez que se vio")

    if "posicion" in campos and _en_seco(*leer_posicion(campos["posicion"])):
        preguntas.append(f"Posición: {campos['posicion']} cae en tierra. Revisar distancia y rumbo")

    # ----- Radiobaliza
    baliza = re.search(r"radiobaliza|\bbaliza\b|epirb|\bplb\b|\belt\b|\b406\b|cospas|sarsat", plano)
    if baliza:
        tipo = "PLB" if re.search(r"\bplb\b|personal", plano) else "ELT" if re.search(r"\belt\b|aeronave|avion|avioneta|helicoptero", plano) else "EPIRB"
        campos["baliza"] = {"tipo": tipo, "por": "doppler" if "doppler" in plano else "meosar" if "meosar" in plano else "gnss"}
        if not re.search(r"epirb|plb|personal|\belt\b|aeronave|avion|helicoptero|barco|buque|velero|pesquero", plano):
            dudas.append("Se supone una EPIRB, de barco: confirmar si es personal (PLB) o de aeronave (ELT)")
        if not re.search(r"gnss|gps|doppler|meosar", plano):
            dudas.append("Confirmar si la posición es GNSS o Doppler: cambia mucho el error")
        objetos = campos["objetos"] = CON_BALIZA[tipo]
        faltas.pop("Objeto", None)

    # ----- Salió y no llegó
    patera, ruta = "patera" in objetos, None
    if not baliza and not campos.get("hacia_atras") and "posicion" not in campos:
        ruta = _ruta(plano, patera)
        if not ruta and "cerca" in campos and set(objetos) & CASCOS and not _PIERDE.search(plano):
            # Un barco y su puerto, sin más, o «a cero millas»: salió de ahí.
            if dicho.CON_LUGAR.search(plano) or any(re.fullmatch(r"\s*(?:a )?(?:0|cero|ninguna|nada|en el (?:mismo )?(?:puerto|sitio)|(?:sale|salio|salia) de (?:ahi|alli|el puerto))(?: ?millas?| ?mn| de distancia)*\.?\s*", H.llano(t)) for t in dichos[1:]):
                nombre = _nombre_cerca(campos["cerca"]) or texto_posicion(*campos["cerca"])
                ruta = {"origen": (nombre, nombre, tuple(campos["cerca"])), "falta": [A_DONDE], "sale": True}
    if ruta and not objetos and _navega(plano, objetos) == "altura":
        objetos = campos["objetos"] = ["buque a la deriva"]
        faltas.pop("Objeto", None)
        dudas.append("Se busca el buque sin gobierno. Si puede haber gente en balsas o en el agua, añádelo en el objeto")
    if ruta:
        for t in dichos[1:]:        # «a Ciutadella», «de Palma»: la contestación a lo que faltaba
            m = re.match(r"\s*(?:iba |salio |creo que )?(a|al|hacia|para|de|desde|del)?\s*(.+)", H.normalizar(H.llano(t)))
            k = "origen" if m and (m[1] in ("de", "desde", "del") or not m[1] and "origen" not in ruta) else "destino"
            if m and (k not in ruta or ruta[k][2] is None):
                try:
                    sitio = _sitio(m[2], patera)
                except ValueError:
                    continue
                ruta[k] = sitio
                ruta["falta"] = [f for f in ruta["falta"] if not f.lower().startswith("salida" if k == "origen" else k)]
        campos.pop("cerca", None)
        faltas.pop("LKP", None)
        faltas.pop("Hora", None)
        travesia = {"origen": [], "destino": [], "salida": [], "nudos": [f"{v:g}".replace(".", ",") for v in _nudos(plano)], **({"navega": n} if (n := _navega(plano, objetos)) else {})}
        desde_argelia = patera or ruta.get("origen") and ruta["origen"][2] and ruta["origen"][2][0] < ARGELIA_LAT
        for k in ("origen", "destino"):
            if k not in ruta:
                continue
            campo, nombre, punto = ruta[k]
            isla = H._isla(nombre)
            if punto is None and not isla:                      # una costa entera: vale como salida y como llegada
                travesia[k] = [campo]
            elif punto is None and k == "destino" and not desde_argelia:
                travesia[k] = [f"Puertos de {isla}"]
                dudas.append(f"Puerto de {isla} al que iba: se reparte entre los principales")
            elif punto is None and not desde_argelia or punto is None and k == "origen":
                preguntas.append(f"{'Salida' if k == 'origen' else 'Destino'}: ¿{'de' if k == 'origen' else 'a'} qué puerto o cala de {nombre}?")
            else:
                travesia[k] = [campo]
        preguntas += ruta["falta"]
        if ruta.get("orden"):
            dudas.append(f"Sentido de la travesía: se entiende de {ruta['origen'][1]} a {ruta['destino'][1]}, por el orden en que se nombran")
        for clave, r in (("visto", r"visto|vieron|ultima (?:vez|noticia|comunicacion)|ultimo contacto|se le vio"), ("falta", r"en falta|de menos|\bausencia|se nota\w* la falta")):
            for t in dichos:
                for f in re.split(r"[.;\n]|,(?! ?\d)", H.normalizar(H.llano(t))):
                    if re.search(r, f) and (h := H._hora(re.sub(r"ech\w+ (?:\w+ )?(?:en|de) (?:falta|menos)|echad[oa]s? en falta|ausencia|la falta|prevista", "", f), ahora)[0]):
                        travesia[clave] = h["hora_hasta"] or h["hora"] if clave == "falta" else h["hora"]
        # La hora: la que va con «salió»; si solo hay una, esa, salvo que sea la de la falta o la de la llegada.
        salida, futura = None, False
        for t in dichos:
            p = H.normalizar(H.llano(t))
            con = [f for f in re.split(r"[.;\n]|,(?! ?\d)", p) if re.search(SALE, f)]
            for f in (*con, p):
                h, _, no = H._hora(f if re.search(r"ayer|anoche|\d/\d|\bde (?:" + "|".join(H.MESES) + ")", f) or H.DIA_SUELTO.search(f) else f + " " + " ".join(re.findall(r"\b(?:anteayer|ayer)\b", p)), ahora)
                futura = futura or "todavía no" in (no or "")
                if h and not re.search(r"\b(?:falta|lleg\w+|esperad\w+|prevista|volver|ultim\w+)\b[^.;,]{0,25}\b(?:a|sobre|desde) las? \d", f):
                    salida = [h["hora"]] + ([h["hora_hasta"]] if h["hora_hasta"] else [])
                    break
                if tr := _tramo(f, ahora):
                    salida = [_iso(x) for x in tr]
                    break
        if salida:
            travesia["salida"] = salida
        else:
            preguntas.append("Salida: la fecha que has escrito todavía no ha llegado. ¿Cuándo salió?" if futura else "Salida: ¿a qué hora salió? Vale un margen, «entre las 20 y las 23», o «anoche»")
        dice = travesia["nudos"]
        if not dice:
            andar = next(((v, q) for r, v, q in ANDARES if re.search(r, plano)), (None, ""))
            if andar[0]:
                v, q = andar
                if q == "un velero" and (e := H.eslora(plano)) and e < 9:
                    v, q = (3, 5.5), "un velero de menos de 9 m"
                travesia["nudos"] = [f"{x:g}".replace(".", ",") for x in v]
                dudas.append(f"Velocidad supuesta, de {' a '.join(travesia['nudos'])} nudos, la de {q}: ponla si se sabe")
            else:
                dudas.append("Sin velocidad: se suponen de 4 a 8 nudos" + ("" if patera else ". Ponla si se sabe"))
        # Dónde se perdió el contacto: lo navegado hasta allí ya no se busca. La travesía sigue desde ese punto.
        contacto_en = _contacto(plano, ruta, patera, travesia.get("navega", "")) if travesia["origen"] and travesia["destino"] else None
        if contacto_en:
            c, v = contacto_en, [float(x.replace(",", ".")) for x in travesia["nudos"]] or [4, 8]
            hora = [travesia["visto"]] if travesia.get("visto") else []
            if not hora and salida:         # sin hora del contacto: la que sale de la salida y la velocidad
                t0, t1 = datetime.fromisoformat(salida[0]), datetime.fromisoformat(salida[-1])
                topes = [min(t, ahora.replace(tzinfo=None) - timedelta(minutes=30)) for t in (t0 + timedelta(hours=c["hecho"] / max(v)), t1 + timedelta(hours=c["hecho"] / min(v)))]
                hora = sorted({_iso(t) for t in topes})
                dudas.append("Hora del último contacto: sale de la velocidad supuesta. Confirmarla acota mucho la zona")
            if hora:
                travesia |= {"origen": [texto_posicion(*p) for p in c["puntos"]], "salida": hora,
                             "previa": [[round(float(x), 4) for x in p] for p in (*(q for q in c["camino"] if _antes(q, c)), c["puntos"][0])]}
                travesia.pop("visto", None)
                preguntas = [q for q in preguntas if not q.startswith("Salida: ¿a qué hora salió")]
                if c["supuesto"]:
                    dudas.append(f"Posición del último contacto, {c['que']}: tramo de {2 * MARGEN_MN} mn de la ruta prevista. Confirmar distancia y demora")
            else:
                preguntas = [q for q in preguntas if not q.startswith("Salida: ¿a qué hora salió")] + ["Último contacto: ¿a qué hora fue?"]
        de_buque = bool(GRANDES.search(plano)) and any(o.startswith("persona") for o in objetos)
        if de_buque:
            travesia |= {"gobierno": "gps", "desvio": "5"}
            if "visto" not in travesia:
                dudas.append("Última vez que se le vio a bordo: acota la parte de la ruta")
            if "falta" not in travesia:
                dudas.append("Hora a la que se le echó en falta, y derrota del buque por AIS")
        if travesia["origen"] and travesia["destino"]:
            a, b = ruta["origen"], ruta["destino"]
            lista = [("Travesía", f"{a[1]} a {b[1]}", "puede haberse parado en cualquier punto de la ruta")]
            if contacto_en and travesia.get("previa"):
                lista.append(("Último contacto", f"{contacto_en['que']}, {_dicha(*travesia['salida'])}", "la búsqueda empieza ahí; lo anterior queda descartado"))
            elif salida:
                lista.append(("Salida", _dicha(*salida), "cualquiera entre las dos" if len(salida) > 1 else ""))
            for k, que in (("visto", "Visto por última vez"), ("falta", "Echado en falta")):
                if travesia.get(k):
                    lista.append((que, _dicha(travesia[k]), ""))
            if travesia["nudos"]:
                if travesia.get("navega"):
                    lista.append(("Derrota", "Cerca de la costa" if travesia["navega"] == "cabotaje" else "A más de una milla de la costa", "supuesto, por la clase de embarcación"))
                lista.append(("Velocidad", " a ".join(travesia["nudos"]) + " kt", "" if dice else "supuesta"))
        else:
            lista = [(k.capitalize(), ruta[k][1], "") for k in ("origen", "destino") if k in ruta]
        campos = {k: v for k, v in campos.items() if k in ("objetos", "hacia_atras", "eslora")} | {"travesia": travesia}
        titulo = "Cayó durante la travesía" if any(o.startswith("persona") for o in objetos) else "Salió y no llegó"
        porque = "No hay última posición: se reparte por toda la ruta, con la hora y la velocidad que se saben"
    else:
        # «anoche» o «esta mañana», sin hora: un margen.
        if "hora" not in campos and "todavía no" not in faltas.get("Hora", "") and "varias" not in faltas.get("Hora", "") and (tr := _tramo(plano, ahora)):
            campos |= {"hora": _iso(tr[0]), "hora_hasta": _iso(tr[1])}
            notas["Hora"] = (_dicha(*map(_iso, tr)), "margen amplio: si se sabe la hora, acota mucho la zona")
            faltas.pop("Hora", None)
        lista = [("Posición de la alerta" if baliza else "LKP", *notas["LKP"])] if "posicion" in campos else []
        if "hora" in campos:
            lista.append(("Hora", *notas["Hora"]))
        titulo, porque = ("Radiobaliza", "Se busca alrededor de la posición de la alerta, con el error de la baliza") if baliza else (None, None)
    if objetos:
        lista.append(("Objeto", " y ".join(o.capitalize() for o in objetos), "los que corresponden a esa baliza" if baliza else notas.get("Objeto", ("", ""))[1]))
    if campos.get("hacia_atras"):
        lista.append(("Sentido", "Hacia atrás", "de dónde vino"))
    for que in ("LKP", "Hora", "Objeto"):
        if que in faltas:
            preguntas.append(faltas[que])
    dudas += [v for k, v in faltas.items() if k not in ("LKP", "Hora", "Objeto")]

    sabe = contexto.dichas(plano, sabe)
    unico = " una persona" if sabe.get("personas") == "1" else ""
    casos = contexto.aplicar(_supuestos(campos, plano + unico, objetos), sabe) if objetos and not baliza else [("Lo que cuentas", "Con los datos del texto, sin suponer nada más", objetos, [])]
    dudas += contexto.dudas(sabe)
    salida = []
    for t, por, o, mas in casos:
        suyos = [("Objeto", " y ".join(x.capitalize() for x in o), "se calculan los dos supuestos" if len(o) == 2 else "") if x[0] == "Objeto" and len(casos) > 1 else x for x in lista]
        salida.append({"titulo": (titulo if t == "Lo que cuentas" else f"{titulo}: {t[0].lower() + t[1:]}") if titulo else t, "porque": porque + (f". {por}" if t != "Lo que cuentas" else "") if porque else por,
                       "dudas": [*mas, *dudas], "campos": {**campos, **({"objetos": o} if o else {}), **({"hacia_atras": True} if t == "De dónde viene" else {"hacia_atras": False} if t == "Hacia dónde va" else {})}, "entendido": suyos})
    mensaje = ("Falta esto para poder calcular." if preguntas else "Está todo: repásalo y calcula." if len(salida) == 1 else
               "Caben varios supuestos. Está puesto el primero; cada uno se calcula aparte.")
    fecha = contexto.fecha(campos, sabe, ahora)        # mientras no se confirme, no se pregunta nada más
    sitio = contexto.sitio(preguntas)
    if sitio:
        preguntas = ["Posición: hay varios sitios con ese nombre" if "Hay varios sitios" in p else p for p in preguntas]
    return {"mensaje": mensaje, "confirmar": bool(fecha), "contexto": [fecha] if fecha else [sitio] if sitio else contexto.preguntas(campos, objetos, sabe) if objetos and not baliza else [], "amplitud": None if fecha else _amplitud(campos, ahora),
            "fase": _fase(plano + unico, campos, objetos, ruta, baliza) if objetos and not set(objetos) <= set(DERIVANTES) else None, "preguntas": preguntas[:3], "hipotesis": salida if lista else []}
