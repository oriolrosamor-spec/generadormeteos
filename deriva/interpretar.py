"""La hipótesis contada con palabras -> una o varias hipótesis con sus campos, y lo que falta por preguntar. Sin IA ni internet.

Son reglas escritas a mano. `hipotesis.py` lee posición, hora y objeto; aquí se decide qué tipo de caso es (última posición, salió y no llegó,
radiobaliza), se separan los supuestos que cambian la búsqueda y se entienden las contestaciones. Lo que no se entiende se pregunta: nunca se inventa.
"""
import re
from datetime import datetime, timedelta, timezone

from . import hipotesis as H
from .geo import texto_posicion
from .unidades import distancia

BALEARES, CERCA_MN = (39.4, 2.9), 200
# Puertos de fuera que el nomenclátor de la costa no da con ese nombre, y el de Ibiza, que se llama como la isla. Situación aproximada de la bocana.
PUERTOS = {("valencia",): ("Valencia", 39.43, -0.30), ("barcelona",): ("Barcelona", 41.34, 2.17), ("eivissa",): ("Puerto de Ibiza", 38.905, 1.447)}
ARGELIA_LAT = 37.6
CON_BALIZA = {"EPIRB": ["balsa con lastre", "radiobaliza suelta"], "ELT": ["balsa con lastre", "persona con chaleco, consciente"], "PLB": ["persona con chaleco, consciente"]}
PERSONAS = ["persona", "persona con chaleco, consciente"]
LIGEROS = {"kayak", "tabla de surf", "windsurf"}
CASCOS = {"velero", "pesquero", "lancha", "embarcación deportiva", "patera", "velero desarbolado"}

SALE = r"(?:salio|salieron|salida|saliendo|sale|zarpo|zarparon|partio|partieron|embarco)"
HACIA = r"(?:hacia|(?:con )?(?:destino|rumbo)(?: a)?|para|direccion(?: a)?|al?(?! las? \d| (?:unos |unas )?\d))"
RUTAS = (re.compile(rf"\b{SALE}\b(?P<medio>[^.;]{{0,60}}?)\bde(?:sde)?l?\s+(?P<a>[^.;]+?)\s+{HACIA}\s+(?P<b>[^.;]+)"),
         re.compile(rf"\b{SALE}\b(?P<medio>[^.;]{{0,60}}?)\b(?:hacia|(?:con )?(?:destino|rumbo) a)\s+(?P<b>[^.;]+?)\s+desde\s+(?P<a>[^.;]+)"),
         re.compile(rf"\b(?:iba|iban|navegaba|navegaban|navegando|cubr\w+|hac\w+|ruta|travesia|trayecto|viaj\w+|ferry|ferri|buque|velero|barco|lancha|yate|pesquero|embarcacion)\b(?P<medio>[^.;,]{{0,40}}?)\b(?:de|desde)l?\s+(?P<a>[^.;]+?)\s+{HACIA}\s+(?P<b>[^.;]+)"),
         re.compile(r"\b(?:iba|navegaba|navegando|ruta|travesia|trayecto|ferry|ferri|buque|velero|barco|lancha|yate|pesquero|embarcacion)\b(?P<medio>[^.;,]{0,40}?)\bentre\s+(?P<a>[^.;]+?)\s+[ye]\s+(?P<b>[^.;]+)"))
SALE_DE = re.compile(rf"\b{SALE}\b[^.;]{{0,60}}?\bde(?:sde)?l?\s+(?P<a>[^.;]+)")
CORTE = re.compile(r"[,;:.()\n]|\b(?:a las?|sobre las?|desde las?|anoche|ayer|anteayer|hoy|esta|este|hace|con|hacia|y no|y que|que|el dia|en|cuando|entre|de madrugada|por la)\b|\d")
NUDOS = re.compile(r"(\d+(?:[.,]\d+)?)(?:\s*(?:a|o|-|y)\s*(\d+(?:[.,]\d+)?))?\s*(?:nudos|kts?\b|kn\b)")
VIENTO = re.compile(r"viento|tramontana|mestral|levante|poniente|garbi|xaloc|siroco|llebeig|gregal|racha|corriente")
TRAMOS = ((r"anoche|ayer (?:por|de) la noche", -1, 20, 30), (r"(?:esta|de) madrugada|esta noche", 0, 0, 6), (r"esta manana|hoy por la manana", 0, 6, 12), (r"esta tarde|hoy por la tarde", 0, 12, 20),
          (r"ayer (?:por|de) la manana", -1, 6, 12), (r"ayer (?:por|de) la tarde", -1, 12, 20), (r"anteayer", -2, 0, 24), (r"\bayer\b", -1, 0, 24))
APURO = re.compile(r"hund|volc|vuelc|naufrag|incend|abandon|se fue a pique|via de agua|zozobr")
VACIO = re.compile(r"vaci[oa]|sin (?:nadie|ocupante|tripulante|persona)|abandonad")
HALLADO = re.compile(r"(?:(?:ha|han|hemos) |se (?:ha |han )?)?(?:encontrad[oa]|encuentr\w+|aparec\w+|hallad[oa]|localizad[oa]|recuperad[oa]|avistad[oa])\b")


def _coma(v, d=0):
    return f"{v:.{d}f}".replace(".", ",")


def _mensaje(e):
    return str(e).replace(": pulsa en el mapa o escribe las coordenadas", "")


def _sitio(trozo, patera=False):
    """(texto para el campo, nombre, (lat, lon) o None si es una isla) del lugar con el que empieza el trozo. ValueError si no se sabe cuál."""
    trozo = re.sub(r"^(?:el |la |los |las )?(?:puerto deportivo|club nautico|puerto|playa|costa|cala|faro|zona) (?:del? |de la )?(?=\w)", lambda m: m[0] if re.search(r"playa|cala", m[0]) else "", trozo.strip())
    corte = CORTE.search(trozo, 1)
    palabras = (trozo[:corte.start()] if corte else trozo).split()[:6]
    fallo = None
    for n in range(len(palabras), 0, -1):
        dicho = " ".join(palabras[:n])
        k = H.clave(dicho)
        if not k:
            continue
        if k in PUERTOS and not (patera and k == ("eivissa",)):
            nombre, lat, lon = PUERTOS[k]
            return f"{nombre} · {texto_posicion(lat, lon)}", nombre, (lat, lon)
        if H.costa(dicho):
            return H._isla(dicho), H._isla(dicho), None
        try:
            nombre, lat, lon = H.situar(dicho)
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


def _ruta(plano, patera):
    """{origen, destino: [(campo, nombre, punto)], falta: [texto]} si alguien salió de un sitio hacia otro; None si no se cuenta eso."""
    fallos = None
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
    if fallos is None and (m := SALE_DE.search(plano)):
        try:
            fallos = {"origen": _sitio(m["a"], patera), "falta": ["Destino: ¿hacia dónde iba? Dilo así, «hacia Cabrera». Si solo salió a dar una vuelta, di dónde se vio por última vez"], "sale": True}
        except ValueError:
            pass
    return fallos


def _tramo(plano, ahora):
    """(primera, última) hora de «anoche», «esta mañana»…; None si no lo dice o si aún no ha llegado."""
    for r, dia, a, b in TRAMOS:
        if re.search(r, plano):
            base = ahora.astimezone(H.LOCAL).replace(hour=0, minute=0, tzinfo=None) + timedelta(days=dia)
            t = [(base + timedelta(hours=h)).replace(tzinfo=H.LOCAL).astimezone(timezone.utc) for h in (a, b)]
            return (t[0], min(t[1], ahora)) if t[0] < ahora else None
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
    """(nombre, lat, lon) del primer sitio conocido que se nombra en el texto, con mayúscula; None si no hay."""
    for m in re.finditer(r"(?:\b(?:cala|playa|platja|punta|cap|cabo|puerto|port|isla|illa|faro|es|sa|ses)\s+(?:d[e']\s*(?:la |ses |sa |es )?)?)?[A-ZÀ-Ú][\w'’·À-ú]+(?:\s+(?:d[e']\s*(?:la |ses |sa |es )?)?[A-ZÀ-Ú][\w'’·À-ú]+)*", texto):
        trozo = plano[m.start():m.end()]
        if H.clave(trozo) and trozo not in H.RUMBOS and not re.fullmatch(r"(?:mob|utc|se|una?|el|la|hombre|persona\w*|mayday|epirb|plb|elt)", trozo):
            try:
                _, nombre, punto = _sitio(trozo)
                if punto:
                    return nombre, *punto
            except ValueError:
                pass
    return None


# ---------- Una lectura ----------

def _juntar(dichos, ahora):
    """(campos, pistas, notas): lo que da `hipotesis.leer` en cada intervención; lo último dicho de cada cosa manda."""
    campos, faltas, notas, sitio = {}, {}, {}, None
    for i, t in enumerate(dichos):
        if i:       # una contestación: «las 17:30», «3 millas al sur»
            t = re.sub(r"^\s*(las? \d)", r"a \1", t, flags=re.I)
            if sitio and re.search(rf"{H.CANTIDAD}\s*{H.UNIDAD}", p := H.normalizar(H.llano(t))) and not any(r.search(p) for r in H.A_MILLAS) and re.search(H.RUMBO, p):
                corte = re.search(r"[.,;]", p)
                t = (t[:corte.start()] if corte and len(p) == len(t) else t).rstrip() + f" de {sitio}" + (t[corte.start():] if corte and len(p) == len(t) else "")
        d = H.leer(t, ahora)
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
        if "posicion" not in campos and "cerca" not in campos and (x := _nombrado(t, H.llano(t))):
            sitio, campos["cerca"] = x[0], [x[1], x[2]]
            faltas["LKP"] = f"Posición: ¿a qué distancia y rumbo de {sitio}? Dilo así, «3 millas al sur de {sitio}», o pulsa en el mapa"
    return campos, faltas, notas


def _supuestos(base, plano, objetos):
    """[(título, porqué, objetos, dudas)]: lo que cambia dónde buscar. El primero es lo que se ha dicho; los demás, lo que también cabe."""
    escrito = ("Lo que cuentas", "Con los datos del texto, sin suponer nada más", objetos, [])
    barcos, ligeros = [o for o in objetos if o in CASCOS], [o for o in objetos if o in LIGEROS]
    personas = [o for o in objetos if o.startswith("persona")]
    if base.get("hacia_atras"):
        return [escrito]
    if barcos and not personas and APURO.search(plano):
        balsa = "balsa con lastre" in objetos
        r = [("En la balsa", "Se habla de una balsa: deriva con el viento, aparte del casco", ["balsa con lastre"], ["Confirmar si llegaron a subir y cuántos"])] if balsa else []
        r += [("En el agua", "La embarcación está en apuros: puede haber personas en el agua, que derivan mucho menos", PERSONAS, ["Confirmar chalecos y cuántas personas"]),
              (f"Con {'la patera' if barcos[0] == 'patera' else 'la embarcación'}", "Siguen a bordo o agarrados al casco, si flota", barcos, ["Confirmar si sigue a flote"])]
        return r
    if ligeros and not personas and not VACIO.search(plano) and re.search(r"kayakista|piraguista|surfista|persona|hombre|mujer|chic[oa]|nin[oa]|palista|tripulante|joven", plano):
        o = ligeros[:1] if "windsurf" not in ligeros else ["windsurf"]
        que = {"kayak": "el kayak", "windsurf": "el windsurf"}.get(o[0], "la tabla")
        return [(f"Sigue con {que}", f"Lo normal es no soltar {que}: flota y se ve mejor", o, []),
                (f"Separado de {que}".replace("de el ", "del "), f"Ha perdido {que}: en el agua el viento lo lleva mucho menos", PERSONAS, ["Confirmar chaleco o neopreno"])]
    if ligeros and VACIO.search(plano):
        que = "el kayak" if "kayak" in ligeros else "la tabla"
        return [(f"De dónde viene {que}", f"Ha aparecido sin nadie: hacia atrás, dónde pudo empezar a derivar", ligeros, ["Confirmar desde cuándo falta su ocupante"])]
    return [escrito]


def interpretar(dichos, ahora=None):
    """{mensaje, preguntas, hipotesis: [{titulo, porque, dudas, campos, entendido}]}. `dichos`: lo contado y cada contestación, por orden. Horas de los campos, en UTC."""
    dichos = [dichos] if isinstance(dichos, str) else [d for d in dichos if d.strip()]
    ahora = (ahora or datetime.now(timezone.utc)).replace(second=0, microsecond=0)
    entero = ". ".join(d.strip().rstrip(".") for d in dichos)
    plano = H.normalizar(H.llano(entero))
    campos, faltas, notas = _juntar(dichos, ahora)
    objetos, dudas, preguntas = campos.get("objetos", []), [], []
    if "Hora" in faltas and HALLADO.search(plano) and "última noticia" in faltas["Hora"] and "varias" not in faltas["Hora"]:
        faltas["Hora"] = "Hora: ¿a qué hora se encontró?"
    if re.search(r"(?<![\d.,])[6789]\d{2}[ .-]?\d{3}[ .-]?\d{3}(?![\d.,])", entero):
        dudas.append("Parece que hay un teléfono en el texto: bórralo, no hace falta")
    hallado = HALLADO.search(plano) and (objetos and (VACIO.search(plano) or "persona fallecida" in objetos))
    if hallado:
        campos["hacia_atras"] = True
        dudas.append("Se entiende que preguntas de dónde vino. Si no, cambia el sentido abajo")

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
    if ruta:
        for t in dichos[1:]:        # «a Ciutadella», «de Palma»: la contestación a lo que faltaba
            m = re.match(r"\s*(?:iba |salio |creo que )?(a|al|hacia|para|de|desde|del)?\s*(.+)", H.normalizar(H.llano(t)))
            k = "origen" if m and m[1] in ("de", "desde", "del") else "destino"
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
        travesia = {"origen": [], "destino": [], "salida": [], "nudos": [f"{v:g}".replace(".", ",") for v in _nudos(plano)]}
        desde_argelia = patera or ruta.get("origen") and ruta["origen"][2] and ruta["origen"][2][0] < ARGELIA_LAT
        for k in ("origen", "destino"):
            if k not in ruta:
                continue
            campo, nombre, punto = ruta[k]
            if punto is None and not (k == "destino" and desde_argelia):
                preguntas.append(f"{'Salida' if k == 'origen' else 'Destino'}: ¿{'de' if k == 'origen' else 'a'} qué puerto o cala de {nombre}?")
            else:
                travesia[k] = [campo]
        preguntas += ruta["falta"]
        # La hora: la que va con «salió»; si solo hay una, esa, salvo que sea la de la falta o la de la llegada.
        salida = None
        for t in dichos:
            p = H.normalizar(H.llano(t))
            con = [f for f in re.split(r"[.;\n]|,(?! ?\d)", p) if re.search(SALE, f)]
            for f in (*con, p):
                h, _, no = H._hora(f if re.search(r"ayer|anoche|\d/\d|\bde (?:" + "|".join(H.MESES) + ")", f) else f + " " + " ".join(re.findall(r"\b(?:anteayer|ayer)\b", p)), ahora)
                if h and not re.search(r"\b(?:falta|lleg\w+|esperad\w+|prevista|volver|ultim\w+)\b[^.;,]{0,25}\b(?:a|sobre|desde) las? \d", f):
                    salida = [h["hora"]] + ([h["hora_hasta"]] if h["hora_hasta"] else [])
                    break
                if tr := _tramo(f, ahora):
                    salida = [_iso(x) for x in tr]
                    break
        if salida:
            travesia["salida"] = salida
        else:
            preguntas.append("Salida: ¿a qué hora salió? Vale un margen, «entre las 20 y las 23», o «anoche»")
        if not travesia["nudos"]:
            dudas.append("Sin velocidad: se suponen de 4 a 8 nudos" + ("" if patera else ". A remo es menos: ponla" if LIGEROS & set(objetos) else ". Si era un buque rápido, ponla"))
        if travesia["origen"] and travesia["destino"]:
            a, b = ruta["origen"], ruta["destino"]
            lista = [("Travesía", f"{a[1]} a {b[1]}", "puede haberse parado en cualquier punto de la ruta")]
            if salida:
                lista.append(("Salida", _dicha(*salida), "cualquiera entre las dos" if len(salida) > 1 else ""))
            if travesia["nudos"]:
                lista.append(("Velocidad", " a ".join(travesia["nudos"]) + " kt", ""))
        else:
            lista = [(k.capitalize(), ruta[k][1], "") for k in ("origen", "destino") if k in ruta]
        campos = {k: v for k, v in campos.items() if k in ("objetos", "hacia_atras")} | {"travesia": travesia}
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

    casos = _supuestos(campos, plano, objetos) if objetos and not baliza else [("Lo que cuentas", "Con los datos del texto, sin suponer nada más", objetos, [])]
    salida = []
    for t, por, o, mas in casos:
        suyos = [("Objeto", " y ".join(x.capitalize() for x in o), "se calculan los dos supuestos" if len(o) == 2 else "") if x[0] == "Objeto" and len(casos) > 1 else x for x in lista]
        salida.append({"titulo": (titulo if t == "Lo que cuentas" else f"{titulo}: {t[0].lower() + t[1:]}") if titulo else t, "porque": porque + (f". {por}" if t != "Lo que cuentas" else "") if porque else por,
                       "dudas": [*mas, *dudas], "campos": {**campos, **({"objetos": o} if o else {})}, "entendido": suyos})
    mensaje = ("Falta esto para poder calcular." if preguntas else "Está todo: repásalo y calcula." if len(salida) == 1 else
               "Caben varios supuestos. Está puesto el primero; cada uno se calcula aparte.")
    return {"mensaje": mensaje, "preguntas": preguntas[:3], "hipotesis": salida if lista else []}
