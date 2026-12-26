"""Revisión automática de las traducciones: compara el español de AEMET con el
inglés generado y devuelve la lista de problemas (vacía si todo está bien).

No depende de internet ni de ninguna IA: son comprobaciones fijas."""
import re
from collections import Counter

# Palabras inglesas admitidas. Cualquier otra palabra en la traducción se
# considera español sin traducir (o una errata) mientras no sea un topónimo.
VOCABULARIO = set("""
A ABATING ABOUT ABOVE ACROSS ACTIVE ADVANCING AFRICA AFTER AFTERNOON AGAIN AHEAD ALBORAN ALGERIA ALIGNED ALL ALMOST
ALONG ALSO AN AND ANOTHER ANTICYCLONE ANTICYCLONIC ANY APPROACHING AREA AREAS AROUND AS ASSOCIATED AT ATLANTIC AZORES
BACKING BALEARIC BALKANS BANKS BAY BAYS BE BECOMES BECOMING BEFORE BEHIND BELOW BETWEEN BISCAY BOTH BREAKING BREEZE
BREEZES BRIEF BRIEFLY BRITAIN BRITISH BUT BY CALM CANARY CANTABRIAN CAPE CENTRAL CENTRE CENTRED CENTRES CHANGE CHANGES
CHANNEL CHANNELS CLEARING CLOSE COAST COASTAL COASTS COLD COMBINED CONDITIONS CONTINUING CORSICA CROSSING CYCLONIC DAWN
DAY DECREASING DEEP DEEPENING DENSE DEPRESSION DEVELOPING DISSIPATING DISTURBANCE DRIZZLE DUE DURING DUSK DUST E EARLY EAST
EASTERLY EASTERN EASTWARD EASTWARDS EDGE ELSEWHERE END ESPECIALLY EUROPE EVENING EVENINGS EVERYWHERE EXCEPT EXIT EXPECTED
EXTENDING EXTENSIVE EXTREME FALLING FAR FEW FILLING FIRST FOG FOLLOWED FOR FORCE FORMATION FORMING FRANCE FREQUENT FRESH
FROM FRONT FRONTS GALE GENERALLY GOOD GRADUALLY GREAT GREECE GREENLAND GULF GUST GUSTS GUSTY HAIL HALF HARBOURS HAZE HEADLANDS
HEAVY HIGH HIGHER HOUR HOURS IBERIAN ICELAND ID IMPROVING IN INCREASING INLAND INTENSE INTENSIFYING INTERIOR INTERMITTENT INTO
IRELAND IS ISLAND ISLANDS ISLES ISOLATED IT ITALY ITS KM LAND LARGE LAST LATE LATER LATTER LEAST LEE LEEWARD LESS LIGHT LION LITTLE
LOCAL LOCALLY LOCATED LOW LOWER LOWS M MAIN MAINLY MARITIME MAY MEDITERRANEAN MERGING MERIDIONALLY MET METRE METRES MID
MIDDAY MIDDLE MIDNIGHT MIST MODERATE MORE MORNING MOROCCAN MOROCCO MOSTLY MOUTH MOVING N NAMED NE NEAR NEARBY NEARLY NEWFOUNDLAND NEXT
NIGHT NIGHTFALL NNE NNW ENE ESE SSE SSW WSW WNW NO NOON NORTH NORTHERLY NORTHERN NORTHWARD NORTHWARDS NOT NW OCCASIONAL OCCASIONALLY OF
OFF OFFSHORE ON ONE ONLY ONSHORE OPEN OR OTHER OVER OVERNIGHT PARTIALLY PASSAGE PASSING PATCHES PATCHY PENINSULA PERSISTENT PERSISTING
PHENOMENAL POOR PORTUGAL POSSIBLE POSSIBLY PRECIPITATION PREDOMINANTLY PRESSURE PREVAILING PREVIOUS PROGRESS PROVENCE QUADRANT
RAIN RAPIDLY REACHING RELATIVE REMAINING RIDGE RIPPLED ROUGH S SAME SCANDINAVIA SCATTERED SE SEA SEAS SECOND SECONDARY SECTOR SEVERAL
SEVERE SHALLOW SHELTERED SHIFTING SHOWER SHOWERS SLIGHT SLIGHTLY SLOWLY SMALL SMOOTH SOME SOON SOUTH SOUTHERLY SOUTHERN SOUTHWARD
SOUTHWARDS SPAIN SPELLS SQUALL SQUALLS STATIONARY STORM STORMS STRAIT STRENGTHENING STRONG SUBTROPICAL SUNRISE SUNSET SURFACE SW SWELL
SYSTEM TEMPORARILY THAN THE THEN THIRD THROUGH THROUGHOUT THUNDERSTORM THUNDERSTORMS TIMES TIP TO TODAY TOMORROW TOWARD
TOWARDS TROPICAL TROUGH TUNISIA TURNING TWO UNTIL UP UTC VARIABLE VEERING VERY VISIBILITY VRB W WARM WARNING WARNINGS WATERS WAVE WAVES
WEAK WEAKENING WEST WESTERLY WESTERN WESTWARD WESTWARDS WHERE WHOLE WIDESPREAD WIND WINDS WINDWARD WITH WITHIN WITHOUT
BUILDING CHOPPY REDUCED REDUCING LIMITED CLEAR CLEARS DROPPING DYING EASE EASING FADING FRESHENING LULL LULLS MODERATING RISING SETTLING SUBSIDING VEER
MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY ST ND RD TH
""".split())

# Nombres propios que se dejan tal cual. La IA puede proponer más.
TOPONIMOS = {
    "A CORUÑA", "LA CORUÑA", "ALBORÁN", "ALMERÍA", "AGAETE", "ANAGA", "ANNABA", "ASTURIAS", "BARCELONA", "BEGUR", "BIZKAIA",
    "BONIFACIO", "CABRERA", "CANTABRIA", "CAPDEPERA", "CASTELLÓN", "CEUTA", "CREUS", "CÁDIZ", "DIANE", "DRAGONERA", "EBRO DELTA",
    "EL HIERRO", "EMPORDÀ", "FISTERRA", "FINISTERRE", "FORMENTERA", "FORMENTOR", "FUENCALIENTE", "FUERTEVENTURA",
    "GIPUZKOA", "GIRONA", "GRAN CANARIA", "GRANADA", "HUELVA", "IBIZA", "JANDÍA", "LA GOMERA", "LA ISLETA", "LA PALMA",
    "LANZAROTE", "LAS PALMAS", "LIGURIA", "LOS GIGANTES", "LUGO", "MALLORCA", "MAR MENOR", "MASPALOMAS", "MELILLA", "MENORCA", "MOGÁN",
    "MURCIA", "MÁLAGA", "PALOS", "PEÑAS", "PONTEVEDRA", "PUNTA CUMPLIDA", "PUNTA DE ANAGA", "PUNTA DE LA RASCA",
    "PUNTA DE LOS SALTOS", "PUNTA DE ORCHILLA", "PRIOR", "PUNTA GORDA", "PUNTA SALINAS", "PUNTA UMBRÍA", "ROSES", "SALINAS", "SISARGAS", "TARIFA", "TARRAGONA", "TENERIFE",
    "TRAFALGAR", "VALENCIA", "VILÁN",
}

# Palabras corrientes que nunca pueden colarse dentro de un "topónimo".
NO_TOPONIMO = set("""
AL CON SIN DESDE HASTA ENTRE SOBRE HACIA POR PARA SALVO EXCEPTO RESTO COSTA COSTAS AGUAS ZONA ZONAS MITAD TERCIO EXTREMO
NORTE SUR ESTE OESTE NORESTE NORDESTE NOROESTE SURESTE SUDESTE SUROESTE VIENTO VIENTOS RACHAS MAR FONDO MAREJADA MAREJADILLA
GRUESA RIZADA ARBOLADA MONTAÑOSA CALMA AGUACERO AGUACEROS CHUBASCO CHUBASCOS LLUVIA LLUVIAS TORMENTA TORMENTAS NIEBLA NIEBLAS
BRUMA BRUMAS CALIMA VISIBILIDAD REGULAR MALA BUENA MAÑANA TARDE NOCHE MADRUGADA MEDIANOCHE MEDIODÍA ANTICICLÓN BORRASCA BAJA ALTA
FRENTE ARRECIANDO AMAINANDO AUMENTANDO DISMINUYENDO ROLANDO TENDIENDO GIRANDO FUERTE FUERTES LOCAL VARIABLE
""".split())

_RUMBO = r"NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W"
_NOMBRE_ES = {"NORTE": "N", "SUR": "S", "ESTE": "E", "OESTE": "W", "NORESTE": "NE", "NORDESTE": "NE", "NOROESTE": "NW",
              "SURESTE": "SE", "SUDESTE": "SE", "SUROESTE": "SW", "SUDOESTE": "SW", "LEVANTE": "E", "PONIENTE": "W",
              "OCCIDENTAL": "W", "OCCIDENTALES": "W", "ORIENTAL": "E", "ORIENTALES": "E", "SEPTENTRIONAL": "N", "MERIDIONAL": "S",
              "PRIMER CUADRANTE": "NE", "SEGUNDO CUADRANTE": "SE", "TERCER CUADRANTE": "SW", "CUARTO CUADRANTE": "NW"}
_NOMBRE_EN = {f"{n}{s}": r for n, r in (("NORTH", "N"), ("SOUTH", "S"), ("EAST", "E"), ("WEST", "W"))
              for s in ("", "ERN", "ERLY", "WARD", "WARDS")}
_RE_ES = re.compile(r"\b(" + "|".join(sorted(_NOMBRE_ES, key=len, reverse=True)) + "|" + _RUMBO + r")\b")
_RE_EN = re.compile(r"\b(" + "|".join(sorted(_NOMBRE_EN, key=len, reverse=True)) + "|" + _RUMBO + r")\b")

# (concepto, patrón en español, patrón en inglés): deben aparecer las mismas veces.
_CONCEPTOS = [
    ("rizada", r"\bRIZADA\b", r"\bRIPPLED\b"),
    ("marejadilla", r"\bMAREJADILLA\b", r"\bSMOOTH\b"),
    ("marejada", r"(?<!FUERTE )\bMAREJADA\b", r"\bSLIGHT\b"),
    ("fuerte marejada", r"\bFUERTE MAREJADA\b", r"\bMODERATE\b(?! (?:VISIBILITY|OR POOR|TO POOR))"),
    ("visibilidad regular", r"\bREGULAR\b", r"\bMODERATE (?:VISIBILITY|OR POOR|TO POOR)\b"),
    ("visibilidad mala", r"\bMALA\b", r"\bPOOR\b"),
    ("muy gruesa", r"\bMUY GRUESA\b", r"\bVERY ROUGH\b"),
    ("gruesa", r"(?<!MUY )\bGRUESA\b", r"(?<!VERY )\bROUGH\b"),
    ("montañosa", r"\bMONTAÑOSA\b", r"\bPHENOMENAL\b"),
    ("arreciar/aumentar", r"\b(?:ARRECIANDO|ARRECIENDO|ARRECIADO|AUMENTANDO)\b", r"\bINCREASING\b"),
    ("amainar/disminuir", r"\b(?:AMAINANDO|DISMINUYENDO|DISMINIYENDO)\b", r"\bDECREASING\b"),
    ("mar de fondo", r"\bMAR DE FONDO\b", r"\bSWELL\b"),
    ("excepto/salvo", r"\b(?:EXCEPTO|SALVO)\b", r"\bEXCEPT\b"),
    ("rachas", r"\bRACHAS?\b", r"\bGUSTS?\b"),
    ("tormentas", r"\bTORMENTAS?\b", r"\bTHUNDERSTORMS?\b"),
]

_PREP = r"(?:IN|ON|AT|FROM|TO|OF|WITH|BY|UNTIL|TOWARDS)"
_CONSTRUCCIONES = [
    r"\b(?:IN|FROM|TO|OF|AT) THROUGHOUT\b",
    rf"\b{_PREP} (?:IN|ON|AT|WITH|UNTIL)\b(?! LEAST)",
    r"\b(?:MOVING|EXTENDING)(?: SLOWLY| RAPIDLY| SLIGHTLY)? (?:IN|UNTIL)\b",
    r"\b(?:INCREASING|DECREASING) UNTIL (?:RIPPLED|SMOOTH|SLIGHT|MODERATE|ROUGH|VERY|\d)",
    r"\b(?!THE THE THE)(THE|OF|TO|IN|FROM|CAPE|AND) \1\b",
    r"\bIN CHANNEL\b",
    r"\bBECOMING (?:IN|AT|FROM|DURING|LATER|SOON|BY)\b[^.,;&]*? TO (?=[NSEW]{1,3}\b|[NSEW]{1,2}'LY|VRB|\d)",
    r"\bWINDS (?:EXPECTED|IN PROGRESS) (?:TO|OR) \d+",
]


def _limpio(t):
    return re.sub(r"\s+", " ", (t or "").upper()).strip()


def _quitar_nombres(t, nombres):
    for n in sorted(nombres, key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(n)}\b", " · ", t)
    return t


def _dif(a, b):
    """Texto con lo que falta y lo que sobra entre dos recuentos."""
    falta, sobra = a - b, b - a
    trozos = []
    if falta:
        trozos.append("falta " + ", ".join(sorted(falta.elements())))
    if sobra:
        trozos.append("sobra " + ", ".join(sorted(sobra.elements())))
    return "; ".join(trozos)


def palabras_raras(en, toponimos=()):
    t = _quitar_nombres(_limpio(en), TOPONIMOS | set(toponimos))
    t = re.sub(r"'LY\b", "", t)
    return [w for w in re.findall(r"[^\W\d_]+", t) if w not in VOCABULARIO]


def rumbos(t, ingles=False):
    if not ingles:  # «se esperan», «se extiende»... es el pronombre, no el sureste
        t = re.sub(r"\bSE (?=(?:ESPERA|EXTIENDE|EXTENDER|PREV|DESPLAZA|MANT|UNE|UNIR|FORMA|INTENSIFIC|DEBILIT|MUEVE|SITÚA|APROXIMA|ACERCA|PROFUNDIZA|RELLENA|REPITE))", "", t)
    regex, nombres = (_RE_EN, _NOMBRE_EN) if ingles else (_RE_ES, _NOMBRE_ES)
    return Counter(nombres.get(r, r) for r in regex.findall(t))


def revisar(es, en, toponimos=()):
    es, en = _limpio(es), _limpio(en)
    problemas = []
    if es and not en:
        return ["traducción vacía"]

    raras = palabras_raras(en, toponimos)
    if raras:
        problemas.append("sin traducir: " + ", ".join(dict.fromkeys(raras)))

    d = _dif(Counter(str(int(n)) for n in re.findall(r"\d+", es)), Counter(str(int(n)) for n in re.findall(r"\d+", en)))
    if d:
        problemas.append("números distintos: " + d)

    d = _dif(rumbos(es), rumbos(en, ingles=True))
    if d:
        problemas.append("rumbos distintos: " + d)

    for nombre, p_es, p_en in _CONCEPTOS:
        if len(re.findall(p_es, es)) != len(re.findall(p_en, en)):
            problemas.append(f"no coincide «{nombre}»")

    for p in _CONSTRUCCIONES:
        m = re.search(p, en)
        if m:
            problemas.append(f"inglés incorrecto: «{m.group(0)}»")
    return problemas
