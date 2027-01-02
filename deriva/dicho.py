"""Las muchas maneras de decir de dónde se sale y a dónde se va, puestas en dos: «sale de …» y «hacia …». Así las reglas de `interpretar.py` son pocas.

Entran las de una familia o un club náutico («tenía previsto fondear en…», «salió del pantalán de…») y las normalizadas de la radio, como las frases
de la OMI (SMCP) sobre último puerto, puerto de destino, ETD y ETA. Recibe y devuelve texto llano: minúsculas y sin acentos.
"""
import re
from difflib import get_close_matches
from functools import lru_cache

# De dónde se sale o a dónde se va dentro de un sitio: el sitio es el que se nombra detrás, y la distancia, cero.
LUGAR = (r"(?:real )?(?:club (?:nautico|de vela|maritimo)|club|puerto (?:deportivo|pesquero|comercial|viejo|natural)|marina(?: seca)?|varadero|darsena|pantalan(?:es)?|muelles?|amarres?|amarradero|punto de amarre|"
         r"fondeadero|fondeo|fondeado|rada|ensenada|embarcadero|atraque|espigon|dique|rampa|campo de boyas|boyas|bocana|estacion maritima|astilleros?|instalaciones|zona|aguas|costa de enfrente)")
_DENTRO = re.compile(rf"\b(?:(?:el|la|los|las|un|una|su) )?{LUGAR} (?:del?|d'|en|de la|de los|de las)\s*(?=[a-z])(?!mar\b)")
SIN_NOMBRE = re.compile(rf"\b(?:sale|origen)\b[^.;]{{0,40}}?\bdel?(?: la| su| un)? (?:{LUGAR}|puerto|cala|playa)(?=\s*(?:$|[.,;]|a las?\b|ayer|hoy|anoche|sobre|esta|el \d|con\b|hacia|y\b|sin\b|\d))")
CON_LUGAR = re.compile(rf"\b(?:{LUGAR}|puerto|port|cala|bahia) (?:del? |d'|la |en )*[a-z]{{3}}")

_SALE = re.compile(r"\b(?:(?:ha|habia|han|habian|habria|habrian) (?:salido|zarpado|partido|desatracado|largado)|salia[ns]?|saldria[n]?|saldra[n]?|salen|zarpa(?:n|ba|ban|ria|do)?|zarparia|desatrac\w+|desamarr\w+|(?:larg|solt)\w+ (?:amarras|cabos)|"
                   r"lev\w+ (?:el )?(?:anclas?|fondeo)|part(?:e|ia|ian|en)(?= (?:del?|desde|a las?|ayer|hoy|hacia|el \d|sobre)\b)|se (?:hizo|hace|hicieron) a la mar|inici\w+ (?:la |su )?(?:travesia|navegacion|derrota|ruta)|"
                   r"(?:con )?(?:hora de )?salida(?: prevista)?(?= (?:del?|desde)\b)|departed|departing|sailed|set sail|left|cast off|slipped(?: moorings)?|weighed anchor)\b(?: (?:from|desde)\b(?: port)?)?")
_ORIGEN = re.compile(r"\b(?:(?:ultimo|ultima) (?:puerto de )?(?:escala|puerto|recalada)|puerto de (?:salida|origen|partida|procedencia)|puerto base|last port(?: of call)?|port of (?:departure|origin))\b\s*(?:fue|era|es|was|is)?\s*:?\s*(?=[a-z])|\b(?:origen|procedencia|procedentes? del?|proced(?:ia|ian|e|en) del?)\b\s*:?\s*(?=[a-z])")
_IR = (r"(?:ir|irse|llegar|arribar|recalar|fondear|atracar|amarrar|navegar|dirigirse|arrumbar|cruzar|cruzarse|entrar|alcanzar|tirar|subir|bajar|dormir|pernoctar|hacer (?:noche|escala)|pasar (?:la noche|el dia|el fin de semana|unos dias)|poner (?:rumbo|proa))")
_QUERIA = (r"(?:(?:tenia[n]?|tiene[n]?|habia[n]?|estaba[n]?|esta[n]?|llevaba[n]?|con|su)(?: la| el)? (?:previst[oa]|prevision|pensad[oa]|planead[oa]|planificad[oa]|programad[oa]|idea|intencion|proposito|plan|objetivo|ilusion)(?: era| es)?(?: de| que| en)?|"
           r"queria[n]?|quiere[n]?|pensaba[n]?|piensa[n]?|pretendia[n]?|pretende[n]?|debia[n]?(?: de)?|debe[n]?|deberia[n]?|tenia[n]? que|tiene[n]? que|iba[n]? a|va[n]? a|esperaba[n]?|planeaba[n]?)")
_NO = r"(?! ?(?:las? \d|la deriva|motor|vela|remo|pique|bordo|remolque|\d|la mar|pescar|navegar|por\b|unas|unos))"
_HACIA = [re.compile(rf"\b(?:{_QUERIA} )?(?:se )?(?:{_IR}|arrumb\w+|(?:se )?dirig\w+|se encamin\w+|(?:puso|ponia|pone|ponen) (?:rumbo|proa)|recal(?:ara|ase|aba|aria)|arrib(?:ara|ase|aba|aria)|lleg(?:ara|ase|aria|aba)|fonde(?:ara|ase|aria)|atrac(?:ara|ase|aria)) (?:al?|hacia|hasta|para|en|rumbo al?)\b{_NO}"),
          re.compile(rf"\b(?:iba[n]?|va[n]?|navega(?:ba|ban|ndo|n)?|marcha(?:ba)?|yendo|viaja(?:ba|ndo)?) (?:al?|hacia|hasta|para|(?:con )?rumbo al?|con destino al?|camino del?)\b{_NO}"),
          re.compile(rf"\b(?:{_QUERIA}) (?:al?|hacia|hasta|para)\b{_NO}"),
          re.compile(rf"\b(?:(?:y|con|en|su|cuyo|el|al|la|de|tiene|tenia|como) )*(?:puerto de )?(?:destino|arribada|llegada|proximo puerto(?: de escala)?|proxima escala)(?: final| previst[oa]| declarad[oa]| era| es| seria| al?| en| hacia| el| la)*\b\s*[:=]?{_NO}"),
          re.compile(rf"\b(?:(?:y|con|en|a|poniendo|puso) )*(?:rumbo|direccion|sentido|proa)(?: final| directo)?(?: al?| hacia| para)?\b{_NO}(?! ?(?:norte|sur|este|oeste|fijo|desconocid|nor|sud)\w*)"),
          re.compile(rf"\b(?:(?:y|con|en) )*(?:ruta|derrota|travesia|navegacion|viaje)(?: prevista| directa)? (?:al?|hacia|para|hasta)\b{_NO}"),
          re.compile(rf"\b(?:de |en )?camino (?:del?|al?|hacia)\b{_NO}"),
          re.compile(r"\b(?:bound for|heading (?:for|to)|proceeding to|en route to|destination|port of destination|next port(?: of call)?|to arrive (?:at|in))\b\s*(?:is|was)?\s*:?")]
# «Ciutadella (Menorca)», «Palma, Mallorca»: la isla solo aclara.
_ACLARA = re.compile(r"\s*\((?:(?:isla de |illes )?(?:menorca|mallorca|ibiza|eivissa|formentera|baleares|balears|espana|francia|italia|argelia))\)|, ?(?:menorca|mallorca|baleares|balears|espana|illes balears)\b(?! ?(?:-|a (?!las?\b)|hacia))")


# Un aviso que llega en inglés por radio o por otro centro: lo justo para el objeto, lo que le pasa y cuándo.
INGLES = [(r"(?:sailing (?:yacht|vessel|boat)|sail ?boat|s/v)", "velero"), (r"(?:motor ?(?:yacht|boat|cruiser)|power ?boat|speed ?boat|pleasure craft|m/y)", "embarcacion deportiva"), (r"(?:fishing (?:vessel|boat)|trawler|f/v)", "pesquero"),
          (r"(?:merchant (?:vessel|ship)|cargo (?:vessel|ship)|container (?:ship|vessel)|bulk carrier|tanker|m/v)", "mercante"), (r"(?:man|person|crew member) over ?board", "persona al agua"), (r"life ?raft", "balsa salvavidas"), (r"dinghy|tender", "lancha neumatica"),
          (r"dismasted", "desarbolado"), (r"capsized", "volcado"), (r"(?:adrift|not under command)", "a la deriva"), (r"(?:sinking|foundering)", "hundiendose"), (r"(?:taking (?:on|in) water|flooding)", "con via de agua"), (r"aground", "varado"), (r"engine (?:failure|trouble|breakdown)", "sin motor"),
          (r"overdue", "no ha llegado"), (r"last (?:contact|seen|known position)", "ultimo contacto"), (r"yesterday", "ayer"), (r"today", "hoy"), (r"last night", "anoche"), (r"(\d+) persons? on ?board", r"\1 personas a bordo"), (r"(\d+(?:[.,]\d+)?) (?:knots|kts?)", r"\1 nudos"), (r"(\d) (?:nautical )?miles?", r"\1 millas"), (r"(?:to the )?northeast of", "al nordeste de"), (r"(?:to the )?northwest of", "al noroeste de"), (r"(?:to the )?southeast of", "al sudeste de"), (r"(?:to the )?southwest of", "al sudoeste de"), (r"(?:to the )?north of", "al norte de"), (r"(?:to the )?south of", "al sur de"), (r"(?:to the )?east of", "al este de"), (r"(?:to the )?west of", "al oeste de"),
          (r"at (?=\d{4}\b|\d{1,2}:\d\d)", "a las ")]


def horas(plano):
    """ETD y ETA, «pto.» y las horas pegadas al día: «ayer 10h»."""
    for de, a in INGLES if re.search(r"\b(?:from|for|vessel|boat|yacht|ship|port of|last|overboard|adrift|the|aground|sinking|raft|[msf]/[vy])\b", plano) else ():
        plano = re.sub(rf"\b{de}\b" if not de.endswith(")") or "(?=" not in de else rf"\b{de}", a, plano)
    t = re.sub(r"\bpto\b\.?\s*", "puerto ", plano)
    t = re.sub(r"\b(?:r\.?c\.?n\.?|c\.?n\.?)\s+(?:de )?(?=[a-z]{4})", "club nautico de ", t)
    for que, dicho in (("etd|atd", "salida a las"), ("eta",  ", llegada prevista a las")):
        t = re.sub(rf"\b(?:{que})\b\s*:?\s*(?:a las? )?(\d{{1,2}})[:.h]?(\d{{2}})?\b(?!/)", lambda m: f"{dicho} {m[1]}:{m[2] or '00'}", t)
    return re.sub(r"\b(anteayer|ayer|hoy|salida|sale|salio|zarpo|zarpa)(,| sobre)? (\d{1,2}) ?h(?:oras|rs)?\b(?! ?\d)", r"\1\2 a las \3:00", t)


def sitios(plano):
    """Sin lo que no cambia el sitio: «(Menorca)», «del pantalán del puerto deportivo de…»."""
    t = re.sub(r"\b(ciutadella|ciudadela|palma) de (?:menorca|mallorca)\b", r"\1", _ACLARA.sub("", plano))
    for _ in range(2):
        t = _DENTRO.sub("", t)
    return t


def una(plano):
    """El texto con las salidas como «sale de» y los destinos como «hacia»."""
    t = sitios(plano)
    t = _ORIGEN.sub("sale de ", t)
    t = _SALE.sub("sale", re.sub(r"(amarras|cabos|fondeo|anclas?) en\b", r"\1 de", t))
    for r in _HACIA:
        t = r.sub("hacia ", t)
    t = re.sub(r"\bhacia\s+(?:hacia\s+)*(?:(?:el|la|los|las) (?=puerto|isla|cala|playa|costa|bahia|zona))?", "hacia ", t)
    return re.sub(r"  +", " ", re.sub(r"\bsale (?:de )?sale\b", "sale", t))


@lru_cache(maxsize=1)
def _nombres():
    from .hipotesis import llano
    from .toponimia import _ISLAS, nombres
    return {n for n in map(llano, nombres()) if re.fullmatch(r"[a-z]{7,}", n)} | {"mallorca", "menorca", "formentera", "cabrera"}


_GENTE = re.compile(r"(?:in|ina|ino|inos|inas|es|esa|eses|an|ana|ano|anos|ense|enses|era|ero)$")


def corrige(texto):
    """(texto, [(escrito, nombre)]): los puertos con una errata, «cituadella», bien escritos."""
    from .hipotesis import clave, llano, situar
    hechas = []

    def una_(m):
        p = llano(m[0])
        if p in _nombres():
            return m[0]
        parecido = next((n for n in get_close_matches(p, _nombres(), 3, 0.84) if abs(len(n) - len(p)) <= 1 and n[0] == p[0]), None)
        if not parecido or _GENTE.search(p) and not _GENTE.search(parecido) or clave(p) == clave(parecido):
            return m[0]
        try:
            situar(p)
            return m[0]                 # existe tal como está escrito
        except ValueError as e:
            if "varios" in str(e):
                return m[0]
        hechas.append((m[0], parecido.capitalize()))
        return parecido.capitalize() if m[0][0].isupper() else parecido
    return re.sub(r"[^\W\d_]{6,}", una_, texto), hechas
