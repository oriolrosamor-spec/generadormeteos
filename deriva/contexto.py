"""Lo que falta por saber del caso y cambia la búsqueda: qué preguntar, según el tipo de caso, y qué se hace con cada respuesta.

Se pregunta de tres en tres y por orden de lo que más mueve la zona. «No se sabe» vale: no se vuelve a preguntar y queda como duda.
Una respuesta es una frase corta, «Radiobaliza: no llevaba»: así la charla entera se puede volver a leer desde el principio.
"""
import re

from datetime import datetime, timedelta, timezone

from .geo import texto_posicion
from .hipotesis import LOCAL, MESES, SIN, isla_de, llano, normalizar, varios

NOSE = "no se sabe"
NO_SABE = re.compile(r"^(?:ni idea|no (?:lo )?(?:se\b|sabe\w*|consta)|(?:de momento )?sin datos|se desconoce|desconocid[oa]|ns/?nc|ns)")

# clave: (cómo empieza la respuesta, pregunta, botones, por qué importa)
PREGUNTAS = {
    "fecha": ("Fecha", "", (), ""),         # su pregunta la hace `fecha`
    "sitio": ("Sitio", "", (), ""),         # la suya, `sitio`
    "baliza": ("Radiobaliza", "¿Llevaba radiobaliza y se ha recibido alguna señal?", ("sí, sin señal recibida", "no llevaba"), "Si llevaba y no hay señal, es más probable que siga a flote"),
    "personas": ("Personas a bordo", "¿Cuántas personas iban a bordo?", ("1", "2", "3 o más"), "Con una sola cabe que cayera al agua y el barco siga sin nadie"),
    "balsa": ("Balsa", "¿Llevaba balsa salvavidas?", ("sí", "no"), "Una balsa deriva mucho más que una persona y distinto que el casco"),
    "ais": ("AIS", "¿Llevaba AIS? ¿Cuál es su último punto?", ("no llevaba",), "El último punto AIS acorta la ruta y la zona"),
    "contacto": ("Último contacto", "¿Cuándo fue el último contacto: móvil, VHF o alguien que los viera?", ("ninguno",), "Lo navegado antes de esa hora queda descartado"),
    "chaleco": ("Chaleco", "¿Llevaba chaleco o traje de neopreno?", ("sí, chaleco", "sí, neopreno", "no"), "Cambia la deriva, lo que se ve y el tiempo de supervivencia"),
    "movil": ("Móvil", "¿Llevaba móvil? ¿Hay última antena o posición?", ("no llevaba",), "Una última posición reduce la zona más que ninguna otra cosa"),
    "motor": ("Propulsión", "¿Se sabe si tenía avería o se quedaba sin combustible?", ("avería", "sin combustible", "ninguna conocida"), "Con avería la deriva empieza antes de llegar"),
}
_RESPUESTA = re.compile(r"\s*(" + "|".join(llano(v[0]) for v in PREGUNTAS.values()) + r"): *(.+)")
DE = {llano(v[0]): k for k, v in PREGUNTAS.items()}

_BALIZA = r"(?:radiobaliza|baliza|epirb|plb)"
_NEGADA = re.compile(r"(?:(?:sin|no (?:llev\w+|tiene|tenia|hay|habia|disp\w+(?: de)?)) (?:(?:ninguna?|la|una|ni) )?(?:senal(?:es)? (?:de (?:la )?)?)?" + _BALIZA + r"|" + _BALIZA + r"[^.;]{0,30}?\b(?:no llev\w+|no tenia))")
_MUDA = re.compile(_BALIZA + r"[^.;]{0,60}?\b(?:no (?:se )?(?:ha |han |fue )?(?:\w+ )?(?:activ\w+|emit\w+|detect\w+|recib\w+|salt\w+|transmit\w+|sonado|dado)|sin (?:senal|activar|alerta|detectar|emitir)|no hay (?:senal|alerta))"
                   r"|(?:sin|no (?:hay|se (?:ha )?recib\w+|se (?:ha )?detect\w+)) (?:ninguna |la )?(?:senal(?:es)?|alertas?|aviso) de (?:la |su |ninguna )?" + _BALIZA)


# «Lleva radiobaliza» no es que haya saltado.
_LLEVA = re.compile(r"\b(?:llev\w+|con|tiene[n]?|tenia[n]?|disp\w+ de|equipad\w+ con|a bordo)\s+(?:(?:una?|la|su|de) )?(?:(?:ais|vhf|balsa|chalecos?|movil)(?:, | y | e ))*" + _BALIZA + r"\b")
_SALTO = re.compile(r"activ|emit|emis|detect|recib|senal|alerta|salt|transmit|disparad|cospas|sarsat|406|doppler|\d{2}[ º°]\s?\d")
_CALLADOS = re.compile(r"(?:sin|no (?:hay|se tiene[n]?|ha habido|hemos tenido|tenemos)) (?:mas |ninguna? |tener )?(?:noticias?|contacto|comunicacion)|no (?:se )?(?:sabe|ha sabido) nada|no (?:ha|han) (?:llegado|contestado|dado senales)|no (?:contesta|responde)")


def aparta(dichos):
    """(dichos sin lo del contexto, {clave: respuesta}). Lo dicho de la radiobaliza que no es una alerta se quita: si no, parecería que la hay."""
    limpios, sabe = [], {}
    dichos = [re.sub(r"\bRB\b", "radiobaliza", d) for d in dichos]
    callados = any(_CALLADOS.search(normalizar(llano(d))) for d in dichos)
    for d in dichos:
        if m := _RESPUESTA.fullmatch(llano(d)):
            k, r = DE[m[1]], normalizar(m[2]).strip(" .")
            sabe[k] = NOSE if NO_SABE.match(r) else r
            if k == "sitio":
                sabe[k] = d.split(":", 1)[1].strip()
                continue
            if k == "fecha":
                if not r.startswith("si"):
                    limpios, sabe[k] = _otra_fecha(limpios, r), ""
                continue
            # Estas las sabe leer ya el intérprete: se le pasan como si se hubieran contado.
            if sabe[k] != NOSE and (k == "chaleco" and not r.startswith("no") or k in ("ais", "contacto", "movil", "motor") and not re.match(r"ningun|no\b", r)):
                limpios.append({"chaleco": "con " + r.removeprefix("si, ").removeprefix("si "), "contacto": "último contacto " + d.split(":", 1)[1].strip()}.get(k, d.split(":", 1)[1].strip()))
            continue
        trozos = re.split(r"(?<=[.;\n])", d)
        for i, t in enumerate(trozos):
            p = normalizar(llano(t))
            for patron, valor in ((_MUDA, "si, sin senal recibida"), (_NEGADA, "no llevaba")):
                if m := patron.search(p):
                    sabe["baliza"] = valor
                    if _de_balsa(p) == "no":        # «sin radiobaliza ni balsa»: se dice junto y se quitaría con ella
                        sabe.setdefault("balsa", "no")
                    partes = re.split(r"(,| y | pero )", t)
                    trozos[i] = "".join(x for x in _sin_baliza(partes))
                    break
            else:
                if _LLEVA.search(p) and not _SALTO.search(p):
                    if callados:
                        sabe.setdefault("baliza", "si, sin senal recibida")
                    trozos[i] = re.sub(_BALIZA, "equipo", t, flags=re.I)
        limpios.append("".join(trozos))
    return [x for x in limpios if x.strip(" .,;")] or dichos[:1], sabe


_FECHA = re.compile(rf"\b\d{{1,2}} de (?:{'|'.join(MESES)})(?: de 20\d\d)?|\b\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?\b")


def _otra_fecha(dichos, r):
    """Lo contado con la fecha corregida: «no, de 2027» cambia solo el año; «el 3 de enero», la fecha entera."""
    dia, ano = _FECHA.search(r), re.search(r"\b20\d\d\b", r)
    def nueva(m):
        return dia[0] if dia else re.sub(r" de 20\d\d$|(?<=/\d)/\d+$|(?<=/\d\d)/\d+$", "", m[0]) + (f"/{ano[0]}" if "/" in m[0] else f" de {ano[0]}")
    return [_FECHA.sub(nueva, normalizar(llano(d))) for d in dichos] if dia or ano else dichos


RARO_DIAS = 30          # un caso tan antiguo suele ser un año mal puesto: se pregunta antes de calcular


def fecha(campos, sabe, ahora):
    """La pregunta de si la fecha está bien, si es muy antigua y no se ha confirmado; None si no hace falta."""
    t = (campos.get("travesia", {}).get("salida") or [campos.get("hora")])[0]
    if not t or sabe.get("fecha", "").startswith("si"):
        return None
    t = datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
    if (dias := (ahora - t).days) <= RARO_DIAS:
        return None
    dia, hoy = t.astimezone(LOCAL).date(), ahora.astimezone(LOCAL).date()
    ano = hoy.year if (dia.month, dia.day) <= (hoy.month, hoy.day) else hoy.year - 1
    return {"clave": "fecha", "de": "Fecha", "texto": f"¿Seguro que fue el {dia.day} de {MESES[dia.month - 1]} de {dia.year}? Hace {dias} días",
            "opciones": [f"sí, de {dia.year}", *([f"no, de {ano}"] if ano != dia.year else [])], "porque": ""}


def sitio(preguntas):
    """La pregunta de cuál, si hay varios sitios que se llaman como el que se ha dicho; None si no."""
    hay = next((varios(p) for p in preguntas if "Hay varios sitios" in p), [])
    if not hay:
        return None
    return {"clave": "sitio", "de": "Sitio", "texto": f"¿Qué {re.sub('^(?:es|sa) ', '', hay[0][0], flags=re.I)}?", "opciones": [f"{isla_de(*p)} · {texto_posicion(*p)}" for _, *p in hay], "porque": ""}


def _sin_baliza(partes):
    """Quita el trozo que nombra la baliza y el que sigue, si solo dice que calla."""
    salida, quitado = [], False
    for x in partes:
        p = normalizar(llano(x))
        if re.search(_BALIZA, p) or quitado and re.search(r"activ|emit|detect|recib|senal|salt", p) and not re.search(r"\d", p):
            quitado = True
            continue
        salida.append(x)
    return salida


def _de_balsa(plano):
    if re.search(SIN + "balsa", plano):
        return "no"
    return "si" if re.search(r"(?<!se si )(?<!sabe si )\b(?:con|llev\w+|tiene|tenia) (?:una |su )?balsa", plano) else "dicho"


def dichas(plano, sabe):
    """Lo que ya dice el texto, para no preguntarlo."""
    d = dict(sabe)
    if m := re.search(r"\b(\d{1,3}) (?:persona|tripulante|ocupante|pasajero)", plano):
        d.setdefault("personas", m[1])
    elif re.search(r"solitari|\bsol[oa]\b|\b(?:una|un|unic[oa]) (?:persona|tripulante|ocupante)", plano):
        d.setdefault("personas", "1")
    elif re.search(r"\b(?:dos|tres|cuatro|cinco|seis|matrimonio|pareja|familia)\b", plano):
        d.setdefault("personas", "2 o mas")
    for k, r in (("balsa", r"\bbalsa"), ("ais", r"\bais\b"), ("contacto", r"ultim[oa] (?:contacto|comunicacion|noticia|vez|llamada|mensaje)|\bllamo\b|visto por"), ("chaleco", r"chaleco|neopreno|traje de superv"),
                 ("movil", r"\bmovil|telefono|antena"), ("motor", r"averia|sin motor|combustible|gasolina")):
        if re.search(r, plano):
            d.setdefault(k, _de_balsa(plano) if k == "balsa" else "dicho")
    return d


def orden(campos, objetos):
    """Qué conviene saber en este tipo de caso, de lo que más a lo que menos."""
    from .interpretar import LIGEROS
    persona, patera = any(o.startswith("persona") for o in objetos), "patera" in objetos
    from .objetos import DERIVANTES
    if campos.get("hacia_atras") or "persona fallecida" in objetos or set(objetos) <= set(DERIVANTES):
        return ()
    if "travesia" in campos:
        return ("contacto", "chaleco") if persona else ("contacto", "personas", "motor") if patera else ("baliza", "personas", "contacto", "balsa", "ais", "motor")
    if persona and len(objetos) == 1:
        return ("chaleco",)
    if set(objetos) & LIGEROS:
        return ("chaleco", "movil")
    return () if persona or "balsa" in " ".join(objetos) else ("personas", "motor")


def preguntas(campos, objetos, sabe, tope=3):
    """[{clave, texto, opciones, porque}] de lo que aún no se ha dicho ni contestado."""
    return [{"clave": k, "de": PREGUNTAS[k][0], "texto": PREGUNTAS[k][1], "opciones": [*PREGUNTAS[k][2], NOSE], "porque": PREGUNTAS[k][3]} for k in orden(campos, objetos) if k not in sabe][:tope]


def dudas(sabe):
    return [f"{PREGUNTAS[k][0]}: no se sabe" for k, v in sabe.items() if v == NOSE and k != "fecha"]


def aplicar(casos, sabe):
    """Con lo contestado, los supuestos cambian de orden o se caen. `casos`: [(título, porqué, objetos, dudas)]."""
    baliza, balsa, gente = (sabe.get(k, "") for k in ("baliza", "balsa", "personas"))
    if balsa.startswith("no") and balsa != NOSE and len(casos) > 1:
        casos = [c for c in casos if not c[0].startswith("En ba") and c[0] != "En la balsa"] or casos
    elif balsa.startswith("si"):
        casos = [("En balsa", "Abandono de la embarcación: llevaba balsa", c[2], ["Confirmar si llegaron a subir y cuántos"]) if c[0] == "En balsa" else c for c in casos]
    if baliza.startswith("si"):
        def con(c):
            if c[0].startswith("A la deriva"):
                return (c[0], c[1] + ". Llevaba radiobaliza y no consta señal: apunta a que sigue a flote", c[2], [*c[3], "La falta de señal no lo demuestra: radiobaliza sin registrar, averiada, atrapada o sin cielo a la vista"])
            return (c[0], c[1] + ". Menos probable: un hundimiento suele activar la radiobaliza", c[2], c[3]) if c[0].startswith("En balsa") else c
        casos = sorted(map(con, casos), key=lambda c: (not c[0].startswith("A la deriva"), c[0].startswith("En balsa")))
    elif baliza.startswith("no") and baliza != NOSE:
        casos = [(c[0], c[1] + ". Sin radiobaliza, el silencio no aclara si se hundió", *c[2:]) if c[0].startswith("A la deriva") else c for c in casos]
    return casos
