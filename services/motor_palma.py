import os
os.environ["PATH"] = os.path.expanduser("~/bin") + os.pathsep + os.environ.get("PATH", "")
import re
_RE_CACHE = {}
_orig_re_sub = re.sub
def _fast_re_sub(pattern, repl, string, count=0, flags=0):
    if isinstance(pattern, str):
        key = (pattern, flags)
        comp = _RE_CACHE.get(key)
        if comp is None:
            comp = re.compile(pattern, flags)
            _RE_CACHE[key] = comp
        return comp.sub(repl, string, count=count)
    return _orig_re_sub(pattern, repl, string, count=count, flags=flags)
re.sub = _fast_re_sub
import sys
import time
import asyncio
import smtplib
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from email.message import EmailMessage

# import edge_tts
# from pydub import AudioSegment
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ZONA_PALMA = ZoneInfo("Europe/Madrid")

URLS_AEMET = {
    "altamar": "https://www.aemet.es/xml/maritima/FQMQ42MM.xml",
    "avisos_am": "https://www.aemet.es/xml/maritima/WOMQ40MM.xml",
    "costera": "https://www.aemet.es/xml/maritima/FQXX44MM.xml"
}

DIAS_ES = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
DIAS_EN = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]

def ordinal_en(n):
    if 11 <= (n % 100) <= 13:
        suf = "TH"
    else:
        suf = {1: "ST", 2: "ND", 3: "RD"}.get(n % 10, "TH")
    return f"{n}{suf}"

def limpiar_texto(txt):
    if not txt:
        return ""
    return re.sub(r"\s+", " ", txt).strip()

def determinar_turno():
    ahora_utc = datetime.now(ZoneInfo("UTC"))
    f_str = ahora_utc.strftime("%y%m%d")
    hm = ahora_utc.hour * 60 + ahora_utc.minute
    if hm <= 7 * 60 + 35: return f_str, "METEO1", "07:35", "TODAY AT 10:35 HOURS UTC", "HOY A LAS 10:35 HORAS UTC"
    elif hm <= 10 * 60 + 35: return f_str, "METEO2", "10:35", "TODAY AT 15:35 HOURS UTC", "HOY A LAS 15:35 HORAS UTC"
    elif hm <= 15 * 60 + 35: return f_str, "METEO3", "15:35", "TODAY AT 20:35 HOURS UTC", "HOY A LAS 20:35 HORAS UTC"
    elif hm <= 20 * 60 + 35: return f_str, "METEO4", "20:35", "TOMORROW AT 07:35 HOURS UTC", "MAÑANA A LAS 07:35 HORAS UTC"
    else: return (ahora_utc + timedelta(days=1)).strftime("%y%m%d"), "METEO1", "07:35", "TODAY AT 10:35 HOURS UTC", "HOY A LAS 10:35 HORAS UTC"

ANGULOS_RUMBO = {
    "N": 0.0, "NNE": 22.5, "NE": 45.0, "ENE": 67.5,
    "E": 90.0, "ESE": 112.5, "SE": 135.0, "SSE": 157.5,
    "S": 180.0, "SSW": 202.5, "SW": 225.0, "WSW": 247.5,
    "W": 270.0, "WNW": 292.5, "NW": 315.0, "NNW": 337.5
}

TOPONIMOS_PROTEGIDOS = [
    "LA GOMERA", "LA PALMA", "EL HIERRO", "LAS PALMAS", "LA CORUÑA", "A CORUÑA", "PUNTA DE ORCHILLA", "PUNTA DE LOS SALTOS", "PUNTA DE ANAGA", "PUNTA DE LA RASCA", "LOS GIGANTES", "LA ISLETA", "EL FERROL", "LA LINEA", "LA LÍNEA"
]

def proteger_toponimos(t):
    for idx, top in enumerate(TOPONIMOS_PROTEGIDOS):
        t = re.sub(rf"\b{re.escape(top)}\b", f"__TOP{idx}__", t)
    return t

def restaurar_toponimos(t):
    for idx, top in enumerate(TOPONIMOS_PROTEGIDOS):
        t = t.replace(f"__TOP{idx}__", top)
    return t

def angulo_grupo(grupo_txt):
    # Eliminar nombres geograficos para no confundir el rumbo del viento
    limpio = re.sub(r"\b(?:NOROESTE|NORDESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE|DRAGONERA|MENORCA|MALLORCA|IBIZA|CABRERA|FORMENTERA)\b", "", grupo_txt)
    rumbos = re.findall(r"\b(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)\b", limpio)
    if not rumbos:
        return None
    if len(rumbos) == 1:
        return ANGULOS_RUMBO[rumbos[0]]
    a1, a2 = ANGULOS_RUMBO[rumbos[0]], ANGULOS_RUMBO[rumbos[-1]]
    diff = (a2 - a1) % 360
    if diff > 180:
        diff -= 360
    return (a1 + diff / 2.0) % 360

def clasificar_giro(origen_txt, destino_txt):
    a1 = angulo_grupo(origen_txt)
    if a1 is None:
        return "TURNING"
    tramos = [p.strip() for p in destino_txt.split("|") if p.strip()]
    sentidos = set()
    actual = a1
    for tr in tramos:
        rumbos_tr = re.findall(r"\b(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)\b", tr)
        if not rumbos_tr:
            continue
        for r in rumbos_tr:
            delta = (ANGULOS_RUMBO[r] - actual) % 360
            if delta == 0 or 165 <= delta <= 195:
                return "SHIFTING"
            sentidos.add("V" if delta < 165 else "B")
        actual = angulo_grupo(tr)
    if len(sentidos) > 1:
        return "SHIFTING"
    return "VEERING" if "V" in sentidos else "BACKING"

def aplicar_giros_viento(t):
    pat = re.compile(r"\bROLANDO\b(\s+TEMPORALMENTE(?:\s+EN\s+EL\s+GOLFO)?|\s+EN\s+EL\s+(?:NOROESTE|NORDESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE))?(?:\s+A)?(\s+(?:COMPONENTE\s+)?(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)(?:\s*[OY]\s*(?:COMPONENTE\s+)?(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W))?)")
    def repl(m):
        ctx_prev = t[max(0, m.start() - 65):m.start()]
        ctx_post = t[m.end():min(len(t), m.end() + 45)]
        extra = (m.group(1) or "").replace("TEMPORALMENTE", " TEMPORARILY").replace("EN EL GOLFO", " IN THE GULF").replace("EN EL NOROESTE", " IN THE NW").replace("EN EL NORDESTE", " IN THE NE").replace("EN EL SUROESTE", " IN THE SW").replace("EN EL SURESTE", " IN THE SE")
        dest_total = m.group(2)
        m2 = re.search(r"^(?:[^,.]*?)\s+Y\s+A\s+((?:COMPONENTE\s+)?(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)(?:\s*[OY]\s*(?:COMPONENTE\s+)?(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W))?)\b", ctx_post)
        if m2:
            dest_total = dest_total + " | " + m2.group(1)
        verbo = clasificar_giro(ctx_prev, dest_total)
        return f"{verbo}{extra} TO{m.group(2)}"
    t = pat.sub(repl, t)
    t = re.sub(r"\bROLANDO\b", "SHIFTING", t)
    return t

def traducir_en(txt):
    if not txt:
        return ""
    t = limpiar_texto(txt).upper()
    if t in ("ID", "ÍDEM", "ID."):
        return "ID"

    t = re.sub(r"\bMAÑANA\s+(LUNES|MARTES|MI[EÉ]RCOLES|JUEVES|VIERNES|S[AÁ]BADO|DOMINGO)\s+D[IÍ]A\s+(\d{1,2})\b",
               lambda m: f"TOMORROW, {DIAS_EN[DIAS_ES.index(m.group(1).replace('E','É').replace('A','Á') if m.group(1) in ['MIERCOLES','SABADO'] else m.group(1))]} THE {ordinal_en(int(m.group(2)))}", t)
    for d_es, d_en in zip(DIAS_ES, DIAS_EN):
        d_sin = d_es.replace("É", "E").replace("Á", "A")
        t = re.sub(rf"\bEL\s+(?:{d_es}|{d_sin})\s+D[IÍ]A\s+(\d{{1,2}})\b", lambda m, de=d_en: f"{de} THE {ordinal_en(int(m.group(1)))}", t)
        t = re.sub(rf"\b(?:{d_es}|{d_sin})\s+D[IÍ]A\s+(\d{{1,2}})\b", lambda m, de=d_en: f"{de} THE {ordinal_en(int(m.group(1)))}", t)
        t = re.sub(rf"\b(?:{d_es}|{d_sin})\b", d_en, t)

    t = proteger_toponimos(t)
    t = aplicar_giros_viento(t)
    # Nuevas expresiones 261224 (METEO1)
    t = re.sub(r"\bEN\s+TORNO\s+A\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "AROUND THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bSALVO\s+DE\s+A\s+(\d+)\s+A\s+(\d+)\s*M\b", r"EXCEPT \1 TO \2 M", t)
    t = re.sub(r"\bCUARTO\s+CUADRANTE\b", "NW'LY QUADRANT", t)
    t = re.sub(r"\bAL\s+AVANZAR\s+EL\s+D[IÍ]A\b", "DURING THE DAY", t)
    t = re.sub(r"\bDISMINUYENDO\s+LOCALMENTE\s+HASTA\s+MAREJADA\b", "DECREASING LOCALLY TO SLIGHT", t)
    t = re.sub(r"\bEN\s+EL\s+SUR\s+Y\s+LA\s+COSTA\b", "IN THE SOUTH & ON THE COAST", t)
    t = re.sub(r"\bTERCIO\s+ESTE\b", "EASTERN THIRD", t)
    t = re.sub(r"\bTERCIO\s+OESTE\b", "WESTERN THIRD", t)
    t = re.sub(r"\b(\d+)\s+EL\s+ESTE\b", r"\1 IN THE EAST", t)
    t = re.sub(r"\bESTE\s+DE\s+CABRERA\b", "EAST OF CABRERA", t)
    t = re.sub(r"\bOESTE\s+DE\s+PROVENZA\b", "WEST OF PROVENCE", t)
    t = re.sub(r"\bDEL\s+ESTRECHO\b", "OF THE STRAIT", t)
    t = re.sub(r"\bNORDESTE\s+DE\s+MALLORCA\b", "NE MALLORCA", t)
    t = re.sub(r"\bDEL\s+NORTE\s+DE\s+GIRONA\b", "OF NORTHERN GIRONA", t)
    t = re.sub(r"\bFUERTES\s+EN\s+CREUS\b", "STRONG IN CREUS", t)

    # Nuevas expresiones 261224 y 261225
    t = re.sub(r"\bEN\s+TORNO\s+A\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "AROUND THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bSALVO\s+DE\s+A\s+(\d+)\s+A\s+(\d+)\s*M\b", r"EXCEPT \1 TO \2 M", t)
    t = re.sub(r"\bCUARTO\s+CUADRANTE\b", "NW'LY QUADRANT", t)
    t = re.sub(r"\bAL\s+AVANZAR\s+EL\s+D[IÍ]A\b", "DURING THE DAY", t)
    t = re.sub(r"\bDISMINUYENDO\s+(?:LOCALMENTE\s+)?HASTA\s+(MAREJADILLA|MAREJADA|FUERTE\s+MAREJADA|GRUESA)\b", lambda m: "DECREASING " + ("LOCALLY " if "LOCALMENTE" in m.group(0) else "") + "TO " + {"MAREJADILLA":"SMOOTH","MAREJADA":"SLIGHT","FUERTE MAREJADA":"MODERATE","GRUESA":"ROUGH"}[m.group(1)], t)
    t = re.sub(r"\bEN\s+EL\s+SUR\s+Y\s+LA\s+COSTA\b", "IN THE SOUTH & ON THE COAST", t)
    t = re.sub(r"\b(?:EN\s+EL\s+)?TERCIO\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: ("IN THE " if "EN EL" in m.group(0) else "") + {"ESTE":"EASTERN","OESTE":"WESTERN","NORTE":"NORTHERN","SUR":"SOUTHERN"}[m.group(1)] + " THIRD", t)
    t = re.sub(r"\b(\d+)\s+EL\s+ESTE\b", r"\1 IN THE EAST", t)
    t = re.sub(r"\b(ESTE|OESTE|NORTE|SUR|NORDESTE|NOROESTE|SURESTE|SUROESTE)\s+DE\s+(CABRERA|PROVENZA|MALLORCA|MENORCA|IBIZA)\b", lambda m: {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH","NORDESTE":"NE","NOROESTE":"NW","SURESTE":"SE","SUROESTE":"SW"}[m.group(1)] + " OF " + ("PROVENCE" if m.group(2)=="PROVENZA" else m.group(2)), t)
    t = re.sub(r"\bDEL\s+ESTRECHO\b", "OF THE STRAIT", t)
    t = re.sub(r"\bDEL\s+NORTE\s+DE\s+GIRONA\b", "OF NORTHERN GIRONA", t)
    t = re.sub(r"\bFUERTES\s+EN\s+CREUS\b", "STRONG IN CREUS", t)
    t = re.sub(r"\bHACIA\s+EL\s+(SUR|NORTE|ESTE|OESTE)\b", lambda m: "TOWARDS THE " + {"SUR":"SOUTH","NORTE":"NORTH","ESTE":"EAST","OESTE":"WEST"}[m.group(1)], t)
    t = re.sub(r"\bA\s+LO\s+LARGO\s+DEL\s+D[IÍ]A\b", "THROUGHOUT THE DAY", t)
    t = re.sub(r"\bDESDE\s+EL\s+ATARDECER\b", "FROM DUSK", t)
    t = re.sub(r"\bDESDE\s+LA\s+TARDE\s+A\s+LA\s+MADRUGADA\b", "FROM THE AFTERNOON TO EARLY MORNING", t)
    t = re.sub(r"\bSALVO\s+EN\s+EL\s+TERCIO\s+(OESTE|ESTE|NORTE|SUR)\b", lambda m: "EXCEPT IN THE " + {"OESTE":"WESTERN","ESTE":"EASTERN","NORTE":"NORTHERN","SUR":"SOUTHERN"}[m.group(1)] + " THIRD", t)
    t = re.sub(r"\bTODA\s+EL\s+[AÁ]REA\b", "THROUGHOUT THE AREA", t)
    t = re.sub(r"\bBAJA\s+SOBRE\s+ISLANDIA\b", "LOW OVER ICELAND", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL\s+([NSEW]{1,2})\s+EN\s+TORNO\s+A\s+LOS\s+(\d+)\s*M\b", r"\1 SWELL AROUND \2 M", t)
    t = re.sub(r"\bEN\s+EL\s+CANAL\s+ENTRE\s+TENERIFE\s+Y\s+__TOP0__\b", "IN THE CHANNEL BETWEEN TENERIFE & LA GOMERA", t)
    t = re.sub(r"\bEN\s+EL\s+MEDITERR[AÁ]NEO\s+ORIENTAL\b", "IN THE EASTERN MEDITERRANEAN", t)
    t = re.sub(r"\bALG[UÚ]N\s+INTERVALO\s+DE\b", "OCCASIONAL SPELLS OF", t)

    # Nuevas expresiones 261223 (METEO3)
    t = re.sub(r"\bSISTEMA\s+DE\s+BAJAS\s+PRESIONES\s+ENTRE\s+TERRANOVA\s+Y\s+ESCANDINAVIA,\s*CON\s+UN\s+CENTRO\s+PRINCIPAL\s+AL\s+SW\s+DE\s+ISLANDIA,\s*(\d+),\s*Y\s+VARIOS\s+FRENTES\s+Y\s+BAJAS\s+SECUNDARIAS\s+ASOCIADAS\s+DESPLAZ[AÁ]NDOSE\s+AL\s+ESTE\b", r"LOW PRESSURE SYSTEM BETWEEN NEWFOUNDLAND & SCANDINAVIA, WITH A MAIN CENTRE SW OF ICELAND, \1, & SEVERAL FRONTS & ASSOCIATED SECONDARY LOWS MOVING TO THE EAST", t)
    t = re.sub(r"\bANTICICL[OÓ]N\s+CENTRADO\s+AL\s+E\s+DE\s+AZORES,\s*(\d+),\s*EXTENDI[EÉ]NDOSE\s+A\s+EUROPA\s+OCCIDENTAL,\s*N\s+DE\s+[AÁ]FRICA\s+Y\s+ATL[AÁ]NTICO\s+SUBTROPICAL\b", r"HIGH CENTRED EAST OF THE AZORES, \1, EXTENDING TO WESTERN EUROPE, NORTHERN AFRICA & SUBTROPICAL ATLANTIC", t)
    t = re.sub(r"\bEXTENSO\s+ANTICICL[OÓ]N\s+CENTRADO\s+AL\s+E\s+DE\s+AZORES,\s*(\d+),\s*EXTENDI[EÉ]NDOSE\s+AL\s+N\s+DE\s+[AÁ]FRICA\s+Y\s+ATL[AÁ]NTICO\s+SUBTROPICAL\b", r"EXTENSIVE HIGH CENTRED EAST OF THE AZORES, \1, EXTENDING TO NORTHERN AFRICA & SUBTROPICAL ATLANTIC", t)
    t = re.sub(r"\bEXTENSA\s+[AÁ]REA\s+DE\s+BAJAS\s+PRESIONES\s+EN\s+EL\s+ATL[AÁ]NTICO\s+NORTE,\s*CON\s+CENTRO\s+PRINCIPAL\s+AL\s+SUR\s+DE\s+ISLANDIA,\s*(\d+)\s+Y\s+PROFUNDIZ[AÁ]NDOSE\s+A\s+(\d+),\s*EXTENDI[EÉ]NDOSE\s+HASTA\s+EL\s+NORTE\s+DE\s+EUROPA\b", r"EXTENSIVE AREA OF LOW PRESSURE IN THE NORTH ATLANTIC, WITH MAIN CENTRE SOUTH OF ICELAND, \1 & DEEPENING TO \2, EXTENDING TO NORTHERN EUROPE", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+OESTE\b", "IN THE WESTERN HALF", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+ESTE\b", "IN THE EASTERN HALF", t)
    t = re.sub(r"\bHASTA\s+PRIMERAS\s+HORAS\s+DE\s+LA\s+MADRUGADA\b", "UNTIL THE EARLY HOURS OF THE MORNING", t)
    t = re.sub(r"\bDESPU[EÉ]S\s+DEL\s+MEDIOD[IÍ]A\b", "AFTER MIDDAY", t)
    t = re.sub(r"\bAL\s+ATARDECER\b", "AT DUSK", t)
    t = re.sub(r"\bVIENTO\s+DEL\s+LEVANTE\s+DE\s+FUERZA\s+(\d+)\b", r"EASTERLY FORCE \1", t)
    t = re.sub(r"\bEN\s+AGUAS\s+DE\b", "IN WATERS OF", t)
    t = re.sub(r"\bAL\s+OESTE\s+DE\s+PEÑAS\b", "WEST OF CAPE PEÑAS", t)
    t = re.sub(r"\bDEL\s+SUR\s+DE\s+GIRONA\b", "OF SOUTHERN GIRONA", t)
    t = re.sub(r"\bTIENDE\s+A\s+VARIABLE\b", "BECOMES VRB", t)
    t = re.sub(r"\b(AUMENTANDO|DISMINUYENDO)\s+(A\s+MEDIANOCHE|AL\s+AMANECER|AL\s+AVANZAR\s+LA\s+MADRUGADA|A\s+PARTIR\s+DE\s+LA\s+MADRUGADA)\s+DE\s+(\d+)\b", r"\1 \2 TO \3", t)
    t = re.sub(r"\b(AUMENTANDO|DISMINUYENDO)\s+DE\s+(\d+)\b", r"\1 TO \2", t)

    # Nuevas expresiones 261223 (METEO1)
    t = re.sub(r"\bSISTEMA\s+DE\s+BAJAS\s+PRESIONES\s+ENTRE\s+TERRANOVA\s+Y\s+ESCANDINAVIA,\s*CON\s+DOS\s+CENTROS\s+PRINCIPALES,\s*UNO\s+AL\s+S\s+DE\s+GROENLANDIA,\s*(\d+),\s*Y\s+OTRO\s+AL\s+SE\s+DE\s+ISLANDIA,\s*(\d+)\b", r"LOW PRESSURE SYSTEM BETWEEN NEWFOUNDLAND & SCANDINAVIA, WITH TWO MAIN CENTRES, ONE SOUTH OF GREENLAND, \1, & ANOTHER SE OF ICELAND, \2", t)
    t = re.sub(r"\bEXTENSO\s+ANTICICL[OÓ]N\s+CENTRADO\s+AL\s+SE\s+DE\s+AZORES,\s*(\d+),\s*EXTENDI[EÉ]NDOSE\s+AL\s+W\s+DE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA,\s*N\s+DE\s+[AÁ]FRICA\s+Y\s+ATL[AÁ]NTICO\s+SUBTROPICAL\b", r"EXTENSIVE HIGH CENTRED SE OF THE AZORES, \1, EXTENDING TO THE WEST OF THE IBERIAN PENINSULA, NORTHERN AFRICA & SUBTROPICAL ATLANTIC", t)
    t = re.sub(r"\bPREDOMINIO\s+DE\s+LA\s+COMPONENTE\s+([NSEW]{1,2})\b", r"PREVAILING \1'LY", t)
    t = re.sub(r"\bAL\s+PRINCIPIO\s+DE\s+LA\s+MADRUGADA\b", "EARLY IN THE MORNING", t)
    t = re.sub(r"\bSIN\s+DESCARTAR\s+OCASIONALMENTE\b", "WITH OCCASIONAL", t)
    t = re.sub(r"\bSIN\s+DESCARTAR\b", "WITH POSSIBLE", t)
    t = re.sub(r"\bLAS\s+COMUNIDADES\s+DE\s+VALENCIA\s+Y\s+MURCIA\b", "VALENCIA & MURCIA", t)
    t = re.sub(r"\bISLA\s+DE\s+ALBOR[AÁ]N\b", "ALBORÁN ISLAND", t)
    t = re.sub(r"\bGIRANDO\s+A\s+([NSEW]{1,2})\s+DE\s+(\d+)\s*M\b", r"TURNING TO \1 SWELL OF \2 M", t)

    # Nuevas expresiones 261222 (METEO3)
    t = re.sub(r"\bSISTEMA\s+DE\s+BAJAS\s+PRESIONES\s+ENTRE\s+TERRANOVA\s+Y\s+ESCANDINAVIA,\s*CON\s+DOS\s+CENTROS\s+PRINCIPALES,\s*UNO\s+AL\s+E\s+DE\s+TERRANOVA,\s*(\d+),\s*Y\s+OTRO\s+AL\s+SE\s+DE\s+ISLANDIA,\s*(\d+),\s*ESTE\s+[UÚ]LTIMO\s+CON\s+FRENTE\s+FR[IÍ]O\s+ASOCIADO\s+AL\s+N\s+DE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", r"LOW PRESSURE SYSTEM BETWEEN NEWFOUNDLAND & SCANDINAVIA, WITH TWO MAIN CENTRES, ONE EAST OF NEWFOUNDLAND, \1, & ANOTHER SE OF ICELAND, \2, THE LATTER WITH AN ASSOCIATED COLD FRONT NORTH OF THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bEXTENSO\s+ANTICICL[OÓ]N\s+AL\s+SW\s+DE\s+AZORES,\s*(\d+),\s*EXTENDI[EÉ]NDOSE\s+AL\s+SW\s+DE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA,\s*N\s+DE\s+[AÁ]FRICA\s+Y\s+ATL[AÁ]NTICO\s+SUBTROPICAL\b", r"EXTENSIVE HIGH SW OF THE AZORES, \1, EXTENDING TO THE SW OF THE IBERIAN PENINSULA, NORTHERN AFRICA & SUBTROPICAL ATLANTIC", t)
    t = re.sub(r"\bAUMENTANDO\s+A\s+DEL\s+([NSEW]{1,2})\b", r"INCREASING TO \1 SWELL", t)
    t = re.sub(r"\bY\s+DEL\s+([NSEW]{1,2})\s+AUMENTANDO\s+A\b", r"& \1 SWELL INCREASING TO", t)
    t = re.sub(r"\bMAR\s+COMBINADO\s+DEL\s+NOROESTE\b", "COMBINED SEA FROM THE NW", t)
    t = re.sub(r"\bMAR\s+COMBINADO\s+DEL\s+([NSEW]{1,2})\b", r"COMBINED SEA FROM THE \1", t)
    t = re.sub(r"\bMAR\s+COMBINADO\b", "COMBINED SEA", t)
    t = re.sub(r"\bMITAD\s+OESTE\b", "WESTERN HALF", t)
    t = re.sub(r"\bMITAD\s+ESTE\b", "EASTERN HALF", t)
    t = re.sub(r"\bAL\s+FINAL\s+DE\s+LA\s+NOCHE\b", "AT THE END OF THE NIGHT", t)
    t = re.sub(r"\bEN\s+LAS\s+COSTAS\s+SUROESTE\b", "ON THE SW COASTS", t)
    t = re.sub(r"\bEN\s+EL\s+NORTE\s+DE\s+TENERIFE\b", "IN NORTHERN TENERIFE", t)
    t = re.sub(r"\bNORTE\s+DE\s+TENERIFE\b", "NORTHERN TENERIFE", t)
    t = re.sub(r"\bAL\s+SUR\s+Y\s+OESTE\s+DE\s+FISTERRA\b", "TO THE SOUTH & WEST OF FISTERRA", t)
    t = re.sub(r"\bGRADUALMENTE\b", "GRADUALLY", t)
    t = re.sub(r"\bRACHAS\s+FUERTES\b", "STRONG GUSTS", t)
    t = re.sub(r"\bGRANIZO\s+PEQUEÑO\b", "SMALL HAIL", t)
    t = re.sub(r"\bCON\s+OLEAJE\s+DE\b", "WITH WAVES OF", t)
    t = re.sub(r"\b(?:ARRECIANDO|AMAINANDO)\s+TODO\s+A\b", lambda m: ("INCREASING" if "ARRECIANDO" in m.group(0) else "DECREASING") + " EVERYWHERE TO", t)

    # Nuevas expresiones 261220 (tanda B)
    t = re.sub(r"\bCON\s+FRENTE\s+SOBRE\s+EL\s+CANT[AÁ]BRICO\b", "WITH FRONT OVER THE CANTABRIAN SEA", t)
    t = re.sub(r"\bLAS\s+ISLAS\s+OCCIDENTALES\b", "THE WESTERN ISLANDS", t)
    t = re.sub(r"\bMAR\s+COMBINADA\s+DE\s+", "COMBINED SEA OF ", t)
    t = re.sub(r"\bDESPU[EÉ]S\b", "LATER", t)
    t = re.sub(r"\bVIENTO\s+DEL\s+([NSEW]{1,3})\s+(\d+(?:\s*[OY]\s*\d+)?)\b", r"\1 \2 WIND", t)
    t = re.sub(r"\bOESTE\s+DE\s+GRAN\s+CANARIA\b", "WEST OF GRAN CANARIA", t)
    t = re.sub(r"\bARRECIADO\b", "INCREASING", t)
    # Nuevas expresiones 261220
    t = re.sub(r"\bGROENLANDIA\b", "GREENLAND", t)
    t = re.sub(r"\bGRAN\s+BRETAÑA\b", "GREAT BRITAIN", t)
    t = re.sub(r"\bFRANCIA\b", "FRANCE", t)
    t = re.sub(r"\bITALIA\b", "ITALY", t)
    t = re.sub(r"\bMOVI[EÉ]NDOSE\s+HASTA\s+EL\s+NORTE\s+DE\s+ITALY\b", "MOVING TO NORTHERN ITALY", t)
    t = re.sub(r"\bEXTENDI[EÉ]NDOSE\s+POR\s+EL\s+MEDITERR[AÁ]NEO\b", "EXTENDING ACROSS THE MEDITERRANEAN", t)
    t = re.sub(r"\bHACIA\s+EL\s+SURESTE\s+DE\s+ICELAND\b", "TOWARDS SE ICELAND", t)
    t = re.sub(r"\bEN\s+TODAS\s+LAS\s+ZONAS\b", "IN ALL AREAS", t)
    t = re.sub(r"\bMAR\s+COMBINADA\s+DEL\s+NORTE\b", "COMBINED SEA FROM THE NORTH", t)
    t = re.sub(r"\bEN\s+COSTAS\s+DE\s+", "ON THE COASTS OF ", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\b", lambda m: "ON THE " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bOESTE\s+DE\s+TENERIFE\b", "WEST OF TENERIFE", t)
    t = re.sub(r"\bCON\s+BRISAS\b", "WITH SEA BREEZES", t)
    t = re.sub(r"\bCANAL\s+DE\s+MALLORCA\b", "MALLORCA CHANNEL", t)
    t = re.sub(r"\bCANAL\s+DE\s+MENORCA\b", "MENORCA CHANNEL", t)
    t = re.sub(r"\bCANAL\s+ANAGA-AGAETE\b", "ANAGA-AGAETE CHANNEL", t)
    t = re.sub(r"\bCANAL\s+DE\s+JAND[IÍ]A-LA\s+ISLETA\b", "JANDÍA-LA ISLETA CHANNEL", t)
    t = re.sub(r"\bNOROESTE\s+DE\s+MALLORCA\b", "NW MALLORCA", t)
    t = re.sub(r"\bNOROESTE\s+DE\s+CORUÑA\b", "NW OF A CORUÑA", t)
    t = re.sub(r"\bNORTE\s+DE\s+TARRAGONA\b", "NORTHERN TARRAGONA", t)
    t = re.sub(r"\bVARAIBLE\b", "VRB", t)
    # Nuevas expresiones 261218 (borrasca Diane y temporal)
    t = re.sub(r"\bSISTEMA\s+DE\s+BAJAS\s+PRESIONES\s+EN\s+EL\s+ATL[AÁ]NTICO\s+NORTE\b", "LOW PRESSURE SYSTEM IN THE NORTH ATLANTIC", t)
    t = re.sub(r"\bCON\s+DOS\s+CENTROS\s+PRINCIPALES,\s*UNO\s+AL\s+NORTE\s+DE\s+LAS\s+ISLAS\s+BRIT[AÁ]NICAS\s+(\d+),\s*Y\s+OTRO\s+NOMBRADO\s+([A-Z]+)\s+AL\s+SUR\s+DE\s+GROENLANDIA\s+(\d+)\b", r"WITH TWO MAIN CENTRES, ONE NORTH OF THE BRITISH ISLES \1, & ANOTHER NAMED \2 SOUTH OF GREENLAND \3", t)
    t = re.sub(r"\bCON\s+DOS\s+CENTROS\s+PRINCIPALES,\s*UNO\s+AL\s+NOROESTE\s+DE\s+LAS\s+ISLAS\s+BRIT[AÁ]NICAS\s+(\d+),\s*Y\s+OTRO\s+AL\s+ESTE\s+DE\s+TERRANOVA\s+(\d+)\b", r"WITH TWO MAIN CENTRES, ONE NW OF THE BRITISH ISLES \1, & ANOTHER EAST OF NEWFOUNDLAND \2", t)
    t = re.sub(r"\bAL\s+NOROESTE\s+DE\s+ISLAS\s+BRIT[AÁ]NICAS\b", "NW OF THE BRITISH ISLES", t)
    t = re.sub(r"\bEXTENDI[EÉ]NDOSE\s+AL\s+GOLFO\s+DE\s+LE[OÓ]N\b", "EXTENDING TO THE GULF OF LION", t)
    t = re.sub(r"\bHASTA\s+EL\s+GOLFO\s+DE\s+LE[OÓ]N\b", "TO THE GULF OF LION", t)
    t = re.sub(r"\bEN\s+EL\s+GOLFO\s+DE\s+VALENCIA\b", "IN THE GULF OF VALENCIA", t)
    t = re.sub(r"\bMOVI[EÉ]NDOSE\s+AL\s+ESTE\s+HACIA\s+IRLANDA\s+Y\s+UNI[EÉ]NDOSE\s+A\s+LA\s+ANTERIOR\b", "MOVING EASTWARDS TOWARDS IRELAND & MERGING WITH THE PREVIOUS ONE", t)
    t = re.sub(r"\bPROFUNDIZ[AÁ]NDOSE\b", "DEEPENING", t)
    t = re.sub(r"\bDEBILIT[AÁ]NDOSE\s+LIGERAMENTE\b", "WEAKENING SLIGHTLY", t)
    t = re.sub(r"\bDEBILIT[AÁ]NDOSE\b", "WEAKENING", t)
    t = re.sub(r"\bCASI\s+ESTACIONARIO\b", "NEARLY STATIONARY", t)
    t = re.sub(r"\bCON\s+POCOS\s+CAMBIOS\b", "WITH LITTLE CHANGE", t)
    t = re.sub(r"\bHASTA\s+EL\s+FINAL\b", "UNTIL LATER", t)
    t = re.sub(r"\bEN\s+LA\s+MADRUGADA\b", "IN THE EARLY MORNING", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+MEDIOD[IÍ]A(?:\s+DEL\s+D[IÍ]A\s+(\d{1,2}))?\b", lambda m: "FROM MIDDAY" + (f" OF THE {ordinal_en(int(m.group(1)))}" if m.group(1) else ""), t)
    t = re.sub(r"\bDEL\s+D[IÍ]A\s+(\d{1,2})\b", lambda m: f"OF THE {ordinal_en(int(m.group(1)))}", t)
    t = re.sub(r"\bVIENTO\s+DEL\s+(NORTE|SUR|ESTE|OESTE|NOROESTE|NORDESTE|SUROESTE|SURESTE)\s+DE\s+(\d+)\s+A\s+(\d+)\s+KM/H\s*\(FUERZA\s+(\d+)\)\b", lambda m: f"{'NORTH' if m.group(1)=='NORTE' else 'SOUTH' if m.group(1)=='SUR' else 'EAST' if m.group(1)=='ESTE' else 'WEST' if m.group(1)=='OESTE' else 'NW' if m.group(1)=='NOROESTE' else 'NE' if m.group(1)=='NORDESTE' else 'SW' if m.group(1)=='SUROESTE' else 'SE'} WIND OF {m.group(2)} TO {m.group(3)} KM/H (FORCE {m.group(4)})", t)
    t = re.sub(r"\bMAR\s+COMBINADA\s+DEL\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE|NW|NE|SW|SE)\b", lambda m: f"COMBINED SEA FROM THE {'NW' if m.group(1) in ('NOROESTE','NW') else 'NE' if m.group(1) in ('NORDESTE','NE') else 'SW' if m.group(1) in ('SUROESTE','SW') else 'SE'}", t)
    t = re.sub(r"\bY\s+DEL\s+SUR\s+DE\s+CASTELL[OÓ]N\b", "& SOUTHERN CASTELLÓN", t)
    t = re.sub(r"\bMETROS\b", "METRES", t)
    t = re.sub(r"\bAGUAS\s+COSTERAS\s+DE\s+LA\s+ISLA\s+DE\s+ALBOR[AÁ]N\b", "COASTAL WATERS OF ALBORÁN ISLAND", t)
    t = re.sub(r"\bCERCA\s+DE\s+LA\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "NEAR THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bEN\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bALGUNA\s+TORMENTAS\b", "ISOLATED THUNDERSTORMS", t)
    t = re.sub(r"\bIRLANDA\b", "IRELAND", t)
    # Nuevas expresiones 261217
    t = re.sub(r"\bEN\s+EL\s+CUADRANTE\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\b", lambda m: "IN THE " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE"}[m.group(1)] + " QUADRANT", t)
    t = re.sub(r"\bPORLA\s+TARDE\b", "IN THE AFTERNOON", t)
    t = re.sub(r"\bAGUAS\s+COSTERAS\s+DEL\s+MAR\s+MENOR\b", "COASTAL WATERS OF THE MAR MENOR", t)
    t = re.sub(r"\bEN\s+AGUAS\s+COSTERAS\s+DEL\s+SUR\s+DE\s+ALMER[IÍ]A\b", "IN COASTAL WATERS OF SOUTHERN ALMERÍA", t)
    t = re.sub(r"\bA\s+POR\s+LA\s+TARDE\b", "IN THE AFTERNOON", t)
    t = re.sub(r"\bPOSTERIORMENTE\b", "LATER", t)
    t = re.sub(r"\bTORMENTAS\s+OCASIONALES\b", "OCCASIONAL THUNDERSTORMS", t)
    # Nuevas expresiones 261216 (tanda B - sinoptica avanzada y avisos costeros)
    t = re.sub(r"\bSISTEMA\s+DE\s+BAJAS\s+PRESIONES\s+ENTRE\s+TERRANOVA\s+Y\s+ESCANDINAVIA\b", "LOW PRESSURE SYSTEM BETWEEN NEWFOUNDLAND & SCANDINAVIA", t)
    t = re.sub(r"\bCON\s+DOS\s+CENTROS\s+PRINCIPALES,\s*UNO\s+AL\s+S\s+DE\s+GROENLANDIA,\s*(\d+),\s*Y\s+OTRO\s+SOBRE\s+ISLANDIA,\s*(\d+)\b", r"WITH TWO MAIN CENTRES, ONE SOUTH OF GREENLAND, \1, & ANOTHER OVER ICELAND, \2", t)
    t = re.sub(r"\bCON\s+BAJAS\s+SECUNDARIAS\s+Y\s+FRENTE\s+FR[IÍ]O\s+ASOCIADO\s+DISPUESTO\s+MERIDIONALMENTE\s+Y\s+SITUADO\s+AL\s+W\s+DE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "WITH SECONDARY LOWS & ASSOCIATED COLD FRONT ALIGNED MERIDIONALLY & LOCATED WEST OF THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bANTICICL[OÓ]N\s+SOBRE\s+LOS\s+BALCANES,\s*(\d+),\s*EXTENDI[EÉ]NDOSE\s+A\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\s+Y\s+N\s+DE\s+[AÁ]FRICA\s+Y\s+UNI[EÉ]NDOSE\s+AL\s+ANTERIOR\b", r"HIGH OVER THE BALKANS, \1, EXTENDING TO THE IBERIAN PENINSULA & NORTHERN AFRICA & MERGING WITH THE PREVIOUS ONE", t)
    t = re.sub(r"\bANTICICL[OÓ]N\s+AL\s+W\s+DE\s+AZORES\b", "HIGH WEST OF AZORES", t)
    t = re.sub(r"\bALTA\s+EXTENSA\b", "EXTENSIVE HIGH", t)
    t = re.sub(r"\bALTA\s+EN\s+EL\s+NORTE\s+DE\s+T[UÚ]NEZ\b", "HIGH IN NORTHERN TUNISIA", t)
    t = re.sub(r"\bEN\s+EUROPA\s+OCCIDENTAL\s+EXTENDI[EÉ]NDOSE\s+HASTA\s+EL\s+MEDITERR[AÁ]NEO\s+ORIENTAL\b", "OVER WESTERN EUROPE EXTENDING TO THE EASTERN MEDITERRANEAN", t)
    t = re.sub(r"\bEN\s+EUROPA\s+ORIENTAL\s+EXTENDI[EÉ]NDOSE\s+HASTA\s+EL\s+MEDITERR[AÁ]NEO\b", "OVER EASTERN EUROPE EXTENDING TO THE MEDITERRANEAN", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+LENTAMENTE\s+AL\s+SUDESTE\b", "MOVING SLOWLY SE", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+R[AÁ]PIDAMENTE\b", "MOVING RAPIDLY", t)
    t = re.sub(r"\bAL\s+NOROESTE\s+DE\s+IRLANDA\b", "NW OF IRELAND", t)
    t = re.sub(r"\bEN\s+(\d{2}[NS]\s+\d{2,3}[EW])\b", r"AT \1", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+LA\s+TARDE\s+DEL\s+D[IÍ]A\s+(\d{1,2})\b", lambda m: f"FROM THE AFTERNOON OF THE {ordinal_en(int(m.group(1)))}", t)
    t = re.sub(r"\bVIENTO\s+DEL\s+(NORTE|SUR|ESTE|OESTE)\s+O\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\s+DE\s+(\d+)\s+A\s+(\d+)\s+KM/H\s*\(FUERZA\s+(\d+)\)\b", lambda m: f"{'NORTH' if m.group(1)=='NORTE' else 'SOUTH' if m.group(1)=='SUR' else 'EAST' if m.group(1)=='ESTE' else 'WEST'} OR {'NW' if m.group(2)=='NOROESTE' else 'NE' if m.group(2)=='NORDESTE' else 'SW' if m.group(2)=='SUROESTE' else 'SE'} WIND OF {m.group(3)} TO {m.group(4)} KM/H (FORCE {m.group(5)})", t)
    t = re.sub(r"\bMAR\s+COMBINADO\s+DEL\s+(NORTE|SUR|ESTE|OESTE)\s+O\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\s+DE\s+", lambda m: f"COMBINED SEA FROM THE {'NORTH' if m.group(1)=='NORTE' else 'SOUTH' if m.group(1)=='SUR' else 'EAST' if m.group(1)=='ESTE' else 'WEST'} OR {'NW' if m.group(2)=='NOROESTE' else 'NE' if m.group(2)=='NORDESTE' else 'SW' if m.group(2)=='SUROESTE' else 'SE'} OF ", t)
    t = re.sub(r"\bAL\s+AVANZAR\s+LA\s+MADRUGADA\b", "DURING THE EARLY MORNING", t)
    t = re.sub(r"\bEN\s+EL\s+[AÁ]REA\s+DE\s+DRAGONERA\b", "IN THE DRAGONERA AREA", t)
    t = re.sub(r"\b(NORTE|SUR)\s+DE\s+FISTERRA:", lambda m: ("NORTH" if m.group(1)=="NORTE" else "SOUTH") + " OF FISTERRA:", t)
    t = re.sub(r"\bTORMENTAS?\b", "THUNDERSTORMS", t)
    # Nuevas expresiones 261216
    t = re.sub(r"\bSOBRE\s+ESPAÑA\b", "OVER SPAIN", t)
    t = re.sub(r"\bESTACIONARI[OA]\b", "STATIONARY", t)
    t = re.sub(r"\bCON\s+FRENTE\s+ASOCIADO\s+ESTACIONARIO\b", "WITH STATIONARY ASSOCIATED FRONT", t)
    t = re.sub(r"\bEXTENDI[EÉ]NDOSE\s+POR\s+EL\s+MEDITERR[AÁ]NEO\s+OCCIDENTAL\b", "EXTENDING ACROSS THE WESTERN MEDITERRANEAN", t)
    t = re.sub(r"\bEXTENDIDA\s+HASTA\b", "EXTENDING TO", t)
    t = re.sub(r"\bEN\s+EL\s+ESTRECHO\b", "IN THE STRAIT", t)
    t = re.sub(r"\bEXTREMO\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "EXTREME " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)], t)
    t = re.sub(r"\b(?:DESPU[EÉ]S\s+DEL|TRAS\s+EL)\s+MEDIOD[IÍ]A\b", "AFTER MIDDAY", t)
    t = re.sub(r"\bA\s+LA\s+NOCHE\b", "AT NIGHT", t)
    t = re.sub(r"\bDESDE\s+POR\s+LA\s+MAÑANA\b", "FROM THE MORNING", t)
    t = re.sub(r"\bEN\s+LAS\s+COSTAS\s+DE\s+", "ON THE COASTS OF ", t)
    t = re.sub(r"\bCERCA\s+DE\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\s+DE\b", lambda m: "NEAR THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST OF", t)
    t = re.sub(r"\bCERCA\s+DE\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "NEAR THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bAGUACEROS\s+FUERTES\b", "HEAVY SHOWERS", t)
    # Nuevas expresiones 261215
    t = re.sub(r"\bBORRASCA\s+SOBRE\s+ISLANDIA\b", "LOW OVER ICELAND", t)
    t = re.sub(r"\bEN\s+MITAD\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "IN THE " + {"ESTE":"EASTERN","OESTE":"WESTERN","NORTE":"NORTHERN","SUR":"SOUTHERN"}[m.group(1)] + " HALF", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+AUMENTANDO\s+PRONTO\s+A\s+(\d+(?:\s*[AO]\s*\d+)?)\s*M\b", r"\1 SWELL INCREASING SOON TO \2 M", t)
    t = re.sub(r"\bDESDE\s+FRANCIA\s+HASTA\s+EL\s+NORTE\s+DE\s+ARGELIA\b", "FROM FRANCE TO NORTHERN ALGERIA", t)
    t = re.sub(r"\bTRAS\s+LA\s+MADRUGADA\b", "AFTER EARLY MORNING", t)
    t = re.sub(r"\bEN\s+TORNO\s+A\s+LA\s+BAJA\b", "AROUND THE LOW", t)
    t = re.sub(r"\bCANAL\s+ENTRE\s+ISLAS\b", "CHANNEL BETWEEN ISLANDS", t)
    t = re.sub(r"\bDE\s+AMBAS\s+ISLAS\b", "OF BOTH ISLANDS", t)
    t = re.sub(r"\bEN\s+TORNO\s+AL\s+DELTA\b", "AROUND THE DELTA", t)
    t = re.sub(r"\bY\s+LA\s+COMPONENTE\s+([NSEW]{1,2})\b", r"& \1'LY", t)
    t = re.sub(r"\bOCASIONAL\b", "OCCASIONAL", t)
    t = re.sub(r"\bLOCALES\b", "LOCALLY", t)
    t = re.sub(r"\bLOCAL\b", "LOCALLY", t)
    t = re.sub(r"\bEN\s+LAS\s+COSTAS\s+(ESTE|OESTE|NORTE|SUR)\s+Y\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " & " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(2)] + " COASTS", t)
    t = re.sub(r"\bEN\s+LAS\s+COSTAS\s+(ESTE|OESTE|NORTE|SUR)\s+DE\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COASTS", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\s+DE\b", lambda m: "ON THE " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE"}[m.group(1)] + " COAST OF", t)
    t = re.sub(r"\bPREDOMINANDO\s+EL\s+([NSEW]{1,2})\b", r"PREVAILING \1", t)
    t = re.sub(r"\bEN\s+LAS\s+BAH[IÍ]AS\b", "IN THE BAYS", t)
    t = re.sub(r"\bEN\s+LA\s+BAH[IÍ]A\b", "IN THE BAY", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+MEDIANOCHE\b", "FROM MIDNIGHT", t)
    t = re.sub(r"\bEN\s+TODA\s+LA\s+ZONA\b", "THROUGHOUT THE AREA", t)
    t = re.sub(r"\bDURANTE\s+LAS\s+HORAS\s+NOCTURNAS\b", "OVERNIGHT", t)
    # Nuevas expresiones 261214
    t = re.sub(r"\bEN\s+EL\s+EXTREMO\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "IN THE EXTREME " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)], t)
    t = re.sub(r"\bEN\s+EL\s+SUR\s+DE\s+ITALIA\b", "IN SOUTHERN ITALY", t)
    t = re.sub(r"\bQUE\s+SE\s+EXTIENDE\s+POR\s+EL\s+MEDITERR[AÁ]NEO\s+OCCIDENTAL\b", "EXTENDING THROUGHOUT THE WESTERN MEDITERRANEAN", t)
    t = re.sub(r"\bNORTE\s+DE\s+ARGELIA\b", "NORTHERN ALGERIA", t)
    t = re.sub(r"\bA\s+PARTIR\s+DEL\s+MEDIOD[IÍ]A\b", "FROM MIDDAY", t)
    t = re.sub(r"\bNORDESTE\s+DE\s+PROVENZA\b", "NE PROVENCE", t)
    t = re.sub(r"\bCON\s+PREDOMINIO\s+DE\s+LA\s+COMPONENTE\s+([NSEW]{1,2})\b", r"WITH PREVAILING \1'LY", t)

    DIRS = r"(?:COMPONENTE\s+)?[NSEW]{1,3}(?:\s+[OY]\s+(?:COMPONENTE\s+)?[NSEW]{1,3})?"
    t = re.sub(rf"\bTENDIENDO\s+POR\s+LA\s+(TARDE|MAÑANA|NOCHE)\s+A\s+({DIRS})(\s+\d+(?:\s+[AO]\s+\d+)?)?",
               lambda m: f"BECOMING {m.group(2)}{m.group(3) or ''} IN THE " +
                         {"TARDE":"AFTERNOON","MAÑANA":"MORNING","NOCHE":"NIGHT"}[m.group(1)], t)
    t = re.sub(r"\bNO\s+SE\s+ESPERAN\s+CONDICIONES\s+DE\s+AVISO\s+EN\s+NINGUNA\s+ZONA\b", "NO WARNING CONDITIONS EXPECTED IN ANY AREA", t)
    t = re.sub(r"\bSE\s+ESPERAN\s+CONDICIONES\s+DE\s+AVISO\s+EN\b", "WARNING CONDITIONS EXPECTED IN", t)
    t = re.sub(r"\b(?:NO\s+HAY|SIN)\s+AVISOS?\b", "NO WARNINGS", t)
    t = re.sub(r"\bSIN\s+CAMBIOS\b", "NO CHANGE", t)
    t = re.sub(r"\bEXTENSO\s+ANTICICL[OÓ]N\s+ESTACIONARIO\b", "EXTENSIVE STATIONARY HIGH", t)
    # Nuevas expresiones 261213 (tanda C)
    t = re.sub(r"\bA\s+LA\s+SALIDA\s+DEL\s+ESTRECHO\b", "AT THE EXIT OF THE STRAIT", t)
    t = re.sub(r"\bEN\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "OVER THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bQUE\s+SE\s+EXTIENDE\s+POR\s+TODO\s+EL\s+MEDITERR[AÁ]NEO\s+OCCIDENTAL\b", "EXTENDING THROUGHOUT THE WESTERN MEDITERRANEAN", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+HACIA\s+EL\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\b", lambda m: "MOVING TOWARDS THE " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE"}[m.group(1)], t)
    t = re.sub(r"\bEXTREMO\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE)\s+DE\s+", lambda m: "EXTREME " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE","NORTE":"NORTH","SUR":"SOUTH","ESTE":"EAST","OESTE":"WEST"}[m.group(1)] + " OF ", t)
    t = re.sub(r"\bENTRE\s+LA\s+MADRUGADA\s+Y\s+LA\s+TARDE\b", "BETWEEN EARLY MORNING & AFTERNOON", t)
    t = re.sub(r"\bISLANDIA\b", "ICELAND", t)
    t = re.sub(r"\bLEVANTE\b", "E'LY", t)

    # Nuevas expresiones 261213 (tanda B)
    t = re.sub(r"\bSOBRE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "OVER THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bA\s+SOTAVENTO\s+DE\s+", "IN THE LEE OF ", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+NORTE\b", "IN THE NORTHERN HALF", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+SUR\b", "IN THE SOUTHERN HALF", t)
    t = re.sub(r"\bRELLEN[AÁ]NDOSE\b", "FILLING", t)
    t = re.sub(r"\bNORESTE\b", "NE", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+EN\s+TORNO\s+A\s+(\d+)\s*M,\s*DE\s+", r"SWELL AROUND \1 M, ", t)

    # Nuevas expresiones 261213
    t = re.sub(r"\bEXTENSA\s+BORRASCA\b", "EXTENSIVE LOW", t)
    t = re.sub(r"\bDE\s+ISLANDIA\b", "OF ICELAND", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+A\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "MOVING TO THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bEL\s+ATL[AÁ]NTICO\s+SUBTROPICAL\b", "THE SUBTROPICAL ATLANTIC", t)
    t = re.sub(r"\bEL\s+NORTE\s+DE\s+[AÁ]FRICA\b", "NORTHERN AFRICA", t)
    t = re.sub(r"\bSOBRE\s+AZORES\b", "OVER THE AZORES", t)
    t = re.sub(r"\bA\s+SOTAVENTO\s+DEL\s+ESTRECHO\b", "IN THE LEE OF THE STRAIT", t)
    t = re.sub(r"\bCERCA\s+DE\s+LA\s+COSTA\s+SUR\b", "NEAR THE SOUTH COAST", t)
    t = re.sub(r"\bDE\s+NUEVO\b", "AGAIN", t)
    t = re.sub(r"\bAVANZANDO\b", "ADVANCING", t)
    t = re.sub(r"\bPUNTUALMENTE\b", "LOCALLY", t)
    t = re.sub(r"\bEN\s+TODA\s+EL\s+[AÁ]REA\b", "THROUGHOUT THE AREA", t)
    t = re.sub(r"\bNOROESTE\s+DE\s+TENERIFE\b", "NW OF TENERIFE", t)
    t = re.sub(r"\bAL\s+(?:NORESTE|NE)\s+DE\s+TENERIFE\b", "NE OF TENERIFE", t)
    t = re.sub(r"\bMAR\s+RIZADA\b", "RIPPLED", t)
    t = re.sub(r"\bPRIMER\s+CUADRANTE\b", "NE'LY QUADRANT", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+(NE'LY QUADRANT|SW'LY QUADRANT|COMPONENTE\s+[NSEW]{1,2}|[NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+(?:DE\s+)?EN\s+TORNO\s+A\s+(\d+)\s*M\b", r"\1 SWELL AROUND \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+AUMENTANDO\s+A\s+(\d+)\s*M\b", r"\1 SWELL INCREASING TO \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DE\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\b", r"\1 SWELL", t)
    t = re.sub(r"\b[AÁ]FRICA\b", "AFRICA", t)

    # Nuevas expresiones METEO4 + mejoras de estilo
    t = re.sub(r"\bBORRASCA\b", "LOW", t)
    t = re.sub(r"\bHACIA\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "TOWARDS THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bEN\s+COSTAS\s+DE\s+[AÁ]FRICA\b", "ON THE COASTS OF AFRICA", t)
    t = re.sub(r"\bTERCER\s+CUADRANTE\b", "SW'LY QUADRANT", t)
    t = re.sub(r"\bEN\s+EL\s+TERCIO\s+(NORTE|SUR|ESTE|OESTE)\b", lambda m: "IN THE " + {"NORTE":"NORTHERN","SUR":"SOUTHERN","ESTE":"EASTERN","OESTE":"WESTERN"}[m.group(1)] + " THIRD", t)
    t = re.sub(r"\bEN\s+EL\s+GOLFO\b", "IN THE GULF", t)
    t = re.sub(r"\bAL\s+PRINCIPIO\s+DE\s+LA\s+NOCHE\b", "EARLY IN THE NIGHT", t)
    t = re.sub(r"\bA\s+MEDIA\s+MAÑANA\b", "BY MID-MORNING", t)
    t = re.sub(r"\b(?:AL|EL)\s+AMANECER\b", "AT DAWN", t)
    t = re.sub(r"\bHASTA\s+AT\s+DAWN\b", "UNTIL DAWN", t)
    t = re.sub(r"\bDESDE\s+AT\s+DAWN\b", "FROM DAWN", t)
    t = re.sub(r"\bDESDE\s+(?:EL\s+)?MEDIOD[IÍ]A\b", "FROM MIDDAY", t)
    t = re.sub(r"\bPREDOMINANDO\s+(?:LA\s+)?COMPONENTE\s+([NSEW]{1,2})\b", r"PREVAILING \1'LY", t)
    t = re.sub(r"\bPREDOMINANDO\s+(?:LA\s+)?([NSEW]{1,2})\b", r"PREVAILING \1", t)
    t = re.sub(r"\bCON\s+PREDOMINIO\s+DEL?\s+", "WITH PREVAILING ", t)
    t = re.sub(r"\bTORMENTAS\s+AISLADAS\b", "ISOLATED THUNDERSTORMS", t)

    # Nuevas expresiones AEMET (METEO3)
    t = re.sub(r"\bEXTENSO\s+ANTICICL[OÓ]N\b", "EXTENSIVE HIGH", t)
    t = re.sub(r"\bFORMACI[OÓ]N\s+DE\s+UNA\s+BAJA\s+RELATIVA\b", "FORMATION OF A RELATIVE LOW", t)
    t = re.sub(r"\bSOBRE\s+EL\s+SUR\s+DE\s+ITALIA\b", "OVER SOUTHERN ITALY", t)
    t = re.sub(r"\bEN\s+GRECIA\b", "IN GREECE", t)
    t = re.sub(r"\bEL\s+NOROESTE\s+DE\s+[AÁ]FRICA\b", "NW AFRICA", t)
    t = re.sub(r"\bEL\s+MEDITERR[AÁ]NEO\s+OCCIDENTAL\b", "THE WESTERN MEDITERRANEAN", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+HACIA\s+[EÉ]STA\b", "MOVING TOWARDS IT", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+HACIA\s+EL\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "MOVING " + {"ESTE":"EASTWARDS","OESTE":"WESTWARDS","NORTE":"NORTHWARDS","SUR":"SOUTHWARDS"}[m.group(1)], t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+LIGERAMENTE\b", "MOVING SLIGHTLY", t)
    t = re.sub(r"\bCERCA\s+DEL\s+ESTRECHO\b", "NEAR THE STRAIT", t)
    t = re.sub(r"\b(ESTE|OESTE|NORTE|SUR)\s+DE\s+PEÑAS\b", lambda m: {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " OF CAPE PEÑAS", t)
    t = re.sub(r"\bAGUAS\s+ADENTRO\b", "OFFSHORE", t)
    t = re.sub(r"\bEN\s+AMBOS\b", "IN BOTH", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bCOSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bPREDOMINANDO\s+LA\s+COMPONENTE\s+([NSEW]{1,2})\b", r"PREDOMINANTLY \1'LY", t)
    t = re.sub(r"\bLLUVIA\s+D[EÉ]BIL\b", "LIGHT RAIN", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+(?:LA\s+)?TARDE\b", "FROM THE AFTERNOON", t)
    t = re.sub(r"\bDURANTE\s+LA\s+MADRUGADA\b", "IN THE EARLY MORNING", t)
    t = re.sub(r"\bHASTA\s+LA\s+MEDIANOCHE\b", "UNTIL MIDNIGHT", t)
    t = re.sub(r"\bPOR\s+TARDE\b", "IN THE AFTERNOON", t)
    t = re.sub(r"\bTEMPORALMENTE\s+DE\s+(\d+)\s+([OY])\s+(\d+)\s*M\b", r"TEMPORARILY \1 \2 \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+AUMENTANDO\s+A\s+(\d+)\s+[AO]\s+(\d+)\s*M\b", r"\1 SWELL INCREASING TO \2 TO \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+EN\s+TORNO\s+A\s+(\d+)\s*M\b", r"\1 SWELL AROUND \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DE\s+(\d+)\s+[AO]\s+(\d+)\s*M\b", r"SWELL OF \1 TO \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DE\s+([\d\-]+)\s*M\b", r"SWELL OF \1 M", t)

    t = re.sub(r"\bANTICICL[OÓ]N\b", "HIGH", t)
    t = re.sub(r"\bBAJAS\s+PRESIONES\b", "LOW PRESSURE", t)
    t = re.sub(r"\bBAJA\s+RELATIVA\b", "RELATIVE LOW", t)
    t = re.sub(r"\bBAJA\b", "LOW", t)
    t = re.sub(r"\bPROFUNDIZ[AÁ]NDOSE\s+A\b", "DEEPENING TO", t)
    t = re.sub(r"\bALTA\s+DE\s+(\d+)\b", r"HIGH OF \1", t)
    t = re.sub(r"\bALTA\b", "HIGH", t)
    t = re.sub(r"\bEL\s+CENTRO\s+DE\s+EUROPA\b", "CENTRAL EUROPE", t)
    t = re.sub(r"\bBAJA\s+DE\s+(\d+)\b", r"LOW OF \1", t)
    t = re.sub(r"\bCON\s+CENTRO\s+PRINCIPAL\b", "WITH MAIN CENTRE", t)
    t = re.sub(r"\bCON\s+CENTRO\s+SECUNDARIO\b", "WITH SECONDARY CENTRE", t)
    t = re.sub(r"\b(?:QUE\s+SE\s+EXTIENDE|EXTENDI[EÉ]NDOSE)\s+(?:HASTA|A)\b", "EXTENDING TO", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+AL\b", "MOVING TO THE", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\s+HACIA\b", "MOVING TOWARDS", t)
    t = re.sub(r"\bDESPLAZ[AÁ]NDOSE\b", "MOVING", t)
    t = re.sub(r"\bHACIA\b", "TOWARDS", t)
    t = re.sub(r"\bDE\s+EN\s+TORNO\s+A\b", "AROUND", t)
    t = re.sub(r"\bEN\s+TORNO\s+AL\s+DELTA\s+DEL\s+EBRO\b", "AROUND THE EBRO DELTA", t)
    t = re.sub(r"\bEN\s+TORNO\s+A\b", "AROUND", t)
    t = re.sub(r"\bOLAS\s+DE\b", "WAVES OF", t)
    t = re.sub(r"\bINTERVALOS\s+DE\b", "SPELLS OF", t)
    t = re.sub(r"\bAMBAS\s+ZONAS\b", "BOTH AREAS", t)

    t = re.sub(r"\bC[OÓ]RCEGA\b", "CORSICA", t)
    t = re.sub(r"\bPROVENZA\b", "PROVENCE", t)
    t = re.sub(r"\bARGELIA\b", "ALGERIA", t)
    t = re.sub(r"\bCANARIAS\b", "CANARY ISLANDS", t)
    t = re.sub(r"\bTERRANOVA\b", "NEWFOUNDLAND", t)
    t = re.sub(r"\bAZORES\b", "THE AZORES", t)
    t = re.sub(r"\bAMPURD[AÁ]N\b", "EMPORDÀ", t)
    t = re.sub(r"\bFINISTERRE\b", "CAPE FINISTERRE", t)
    t = re.sub(r"\bPEÑAS\b", "CAPE PEÑAS", t)
    t = re.sub(r"\bTRAFALGAR\b", "CAPE TRAFALGAR", t)
    t = re.sub(r"\bSUR\s+DE\s+TARRAGONA\b", "SOUTHERN TARRAGONA", t)
    t = re.sub(r"\bAL\s+OESTE\s+DE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "WEST OF THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bDE\s+LA\s+PEN[IÍ]NSULA\s+IB[EÉ]RICA\b", "OF THE IBERIAN PENINSULA", t)
    t = re.sub(r"\bLAS\s+ISLAS\s+BRIT[AÁ]NICAS\b", "THE BRITISH ISLES", t)
    t = re.sub(r"\bSALVO\s+DE\s+COMPONENTE\s+([NSEW]{1,2})\s+AL\s+SUR\s+DE\s+LAS\s+ISLAS\b", r"EXCEPT \1'LY SOUTH OF THE ISLANDS", t)
    t = re.sub(r"\bAL\s+SUR\s+DE\s+LAS\s+ISLAS\b", "SOUTH OF THE ISLANDS", t)
    t = re.sub(r"\bDE\s+LAS\s+ISLAS\b", "OF THE ISLANDS", t)
    t = re.sub(r"\bAGUAS\s+COSTERAS\s+DEL?\b", "COASTAL WATERS OF", t)
    t = re.sub(r"\bZONAS\s+COSTERAS\s+DEL?\b", "COASTAL AREAS OF", t)

    t = re.sub(r"\bAL\s+(NORTE|SUR|ESTE|OESTE)\s+DEL\s+CANAL\b", lambda m: {"NORTE":"NORTH","SUR":"SOUTH","ESTE":"EAST","OESTE":"WEST"}[m.group(1)] + " OF THE CHANNEL", t)
    for es_d, en_d in [("NOROESTE", "NW"), ("NORDESTE", "NE"), ("SUROESTE", "SW"), ("SURESTE", "SE"), ("NORTE", "NORTH"), ("SUR", "SOUTH"), ("ESTE", "EAST"), ("OESTE", "WEST")]:
        t = re.sub(rf"\bAL\s+{es_d}\s+DE(?:L|\s+LA|\s+LAS|\s+EL|\s+LOS)?\b", lambda m, ed=en_d: f"{ed} OF" + (" THE" if any(x in m.group(0) for x in (" LA"," LAS"," EL"," LOS")) else ""), t)

    t = re.sub(r"\bLAS\s+COSTAS\s+OESTE\s+Y\s+ESTE\b", "THE WEST & EAST COASTS", t)
    t = re.sub(r"\bLA\s+COSTAS\s+ESTE\s+Y\s+OESTE\b", "THE EAST & WEST COASTS", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\s+DE\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST OF", t)
    t = re.sub(r"\bLA\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bEL\s+CANAL\s+ENTRE\s+ISLAS\b", "THE CHANNEL BETWEEN ISLANDS", t)
    t = re.sub(r"\bAL\s+(NORTE|SUR|ESTE|OESTE)\s+DEL\s+CANAL\b", lambda m: {"NORTE":"NORTH","SUR":"SOUTH","ESTE":"EAST","OESTE":"WEST"}[m.group(1)] + " OF THE CHANNEL", t)
    t = re.sub(r"\bSOUTH\s+OF\s+CANAL\b", "SOUTH OF THE CHANNEL", t)
    t = re.sub(r"\bSALVO\s+DE\s+([NSEW]{1,2}'LY)\b", r"EXCEPT \1", t)
    t = re.sub(r"\bDE\s+(\d+)\s+A\s+(\d+)\s*M\b", r"OF \1 TO \2 M", t)
    t = re.sub(r"\bDE\s+([NSEW]{1,2}'LY)\b", r"FROM \1", t)
    t = re.sub(r"\bDESDE\s+EL\s+NORTE\b", "FROM THE NORTH", t)
    t = re.sub(r"\bEN\s+EL\s+(NORESTE|NOROESTE|SURESTE|SUROESTE)\b", lambda m: "IN THE " + {"NORESTE":"NE","NOROESTE":"NW","SURESTE":"SE","SUROESTE":"SW"}[m.group(1)], t)
    t = re.sub(r"\bDE\s+(\d{4})\b", r"OF \1", t)

    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DE\s+COMPONENTE\s+([NSEW]{1,2})\s+(?:DE|OF)\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"\1'LY SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DE\s+COMPONENTE\s+([NSEW]{1,2})\s+(?:DE\s+|OF\s+)+([\d\-]+)\s*M\b", r"\1'LY SWELL OF \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+(?:DE|OF)\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"\1 SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+([NSEW]{1,2}(?:\s*[OY]\s*[NSEW]{1,2})?)\s+(?:EN\s+TORNO\s+A|AROUND)\s+(\d+)\s*M\b", r"\1 SWELL AROUND \2 M", t)
    t = re.sub(r"\bCON\s+MAR\s+DE\s+FONDO\s+DEL\s+SECTOR\s+([A-Z\-]+)\s+(?:DE|OF)\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"WITH \1'LY SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bCON\s+MAR\s+DE\s+FONDO\s+DEL\s+SECTOR\s+([A-Z\-]+)\s+(?:DE\s+|OF\s+)+([\d\-]+)\s*M\b", r"WITH \1'LY SWELL OF \2 M", t)
    t = re.sub(r"\bCON\s+MAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(?:DE|OF)\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"WITH \1 SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bCON\s+MAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(?:DE\s+|OF\s+)+([\d\-]+)\s*M\b", r"WITH \1 SWELL OF \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL\s+SECTOR\s+([A-Z\-]+)\s+(?:DE|OF)\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"\1'LY SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL\s+SECTOR\s+([A-Z\-]+)\s+(?:DE\s+|OF\s+)+([\d\-]+)\s*M\b", r"\1'LY SWELL OF \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(?:(?:DE|OF)\s+)?(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"\1 SWELL OF \2 TO \3 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(?:DE\s+|OF\s+)+([\d\-]+)\s*M\b", r"\1 SWELL OF \2 M", t)
    t = re.sub(r"\bAUMENTANDO\s+DE\s+(\d+)\s+(?:[AO]|TO)\s+(\d+)\s*(?:M|METROS|METRES)\b", r"INCREASING TO \1 TO \2 M", t)
    t = re.sub(r"\bAL\s+AVANZAR\s+LA\s+(TARDE|MAÑANA|NOCHE)\b", lambda m: "DURING THE " + {"TARDE":"AFTERNOON","MAÑANA":"MORNING","NOCHE":"NIGHT"}[m.group(1)], t)
    t = re.sub(r"\bDURANTE\s+LA\s+(TARDE|MAÑANA)\s+(?:Y|&)\s+(?:LA\s+)?(TARDE|NOCHE)\b", lambda m: "DURING THE " + {"TARDE":"AFTERNOON","MAÑANA":"MORNING","NOCHE":"NIGHT"}[m.group(1)] + " & " + {"TARDE":"AFTERNOON","NOCHE":"NIGHT"}[m.group(2)], t)
    t = re.sub(r"\bDURANTE\s+LA\s+(TARDE|MAÑANA|NOCHE)\b", lambda m: {"TARDE":"DURING THE AFTERNOON","MAÑANA":"DURING THE MORNING","NOCHE":"OVERNIGHT"}[m.group(1)], t)
    t = re.sub(r"\bPOR\s+(?:AL|LA)\s+(TARDE|MAÑANA|NOCHE)\b", lambda m: "IN THE " + {"TARDE":"AFTERNOON","MAÑANA":"MORNING","NOCHE":"NIGHT"}[m.group(1)], t)
    t = re.sub(r"\bDESDE\s+LA\s+(TARDE|MAÑANA|NOCHE|MADRUGADA)\b", lambda m: "FROM " + {"TARDE":"THE AFTERNOON","MAÑANA":"THE MORNING","NOCHE":"THE NIGHT","MADRUGADA":"EARLY MORNING"}[m.group(1)], t)
    t = re.sub(r"\bHASTA\s+LA\s+(TARDE|MAÑANA|NOCHE|MADRUGADA)\b", lambda m: "UNTIL " + {"TARDE":"AFTERNOON","MAÑANA":"MORNING","NOCHE":"NIGHT","MADRUGADA":"EARLY MORNING"}[m.group(1)], t)
    t = re.sub(r"\bDESPU[EÉ]S\s+DE\s+MEDIANOCHE\b", "AFTER MIDNIGHT", t)
    t = re.sub(r"\bDESPU[EÉ]S\s+DEL?\s+ANOCHECER\b", "AFTER DUSK", t)
    t = re.sub(r"\bAL\s+ANOCHECER\b", "AT DUSK", t)
    t = re.sub(r"\bANOCHECER\b", "DUSK", t)
    t = re.sub(r"\bA\s+MEDIANOCHE\b", "AT MIDNIGHT", t)
    t = re.sub(r"\bMEDIANOCHE\b", "MIDNIGHT", t)
    t = re.sub(r"\bAL?\s+MEDIOD[IÍ]A\b", "AT MIDDAY", t)
    t = re.sub(r"\bHASTA\s+MEDIOD[IÍ]A\b", "UNTIL MIDDAY", t)
    t = re.sub(r"\bMEDIOD[IÍ]A\b", "MIDDAY", t)
    t = re.sub(r"(?<!\bAT )(?<!\bAROUND )(?<!\bUNTIL )(?<!\bTOWARDS )(?<!\bFROM )(?<!\bBY )(?<!\bAFTER )\bMIDDAY\b", "AT MIDDAY", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+(?:LA\s+)?MADRUGADA\b", "FROM EARLY MORNING", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+(?:LA\s+)?MAÑANA\b", "FROM THE MORNING", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+(?:LA\s+)?NOCHE\b", "FROM THE NIGHT", t)
    t = re.sub(r"\bDE\s+MADRUGADA\b", "IN THE EARLY MORNING", t)
    t = re.sub(r"\bMADRUGADA\b", "EARLY MORNING", t)
    t = re.sub(r"\bAL\s+PRINCIPIO\b", "AT FIRST", t)
    t = re.sub(r"\b(?:AL\s+FINAL|M[AÁ]S\s+TARDE)\b", "LATER", t)
    t = re.sub(r"\bPRONTO\b", "SOON", t)
    t = re.sub(r"\bA\s+LAS\s+(\d{2}):(\d{2})\s+HORAS\s+UTC\b", r"AT \1:\2 HOURS UTC", t)
    t = re.sub(r"\bA\s+LAS\s+(\d{2})\s+HORAS\s+UTC\b", r"AT \1:00 HOURS UTC", t)
    t = re.sub(r"\bHORAS\s+UTC\b", "HOURS UTC", t)
    t = re.sub(r"\bAL\s+MENOS\b", "AT LEAST", t)
    t = re.sub(r"\bAUMENTANDO\s+HASTA\b", "INCREASING TO", t)
    t = re.sub(r"\bHASTA\b", "UNTIL", t)
    t = re.sub(r"\bDESDE\b", "FROM", t)
    t = re.sub(r"\bENTRE\b", "BETWEEN", t)
    t = re.sub(r"\bMAÑANA\b", "TOMORROW", t)
    t = re.sub(r"\bHOY\b", "TODAY", t)

    t = re.sub(r"\bSE\s+ESPERAN\s+VIENTOS\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(\d+(?:\s*[AOUY]\s*\d+)?)\b", r"\1 \2 WINDS EXPECTED", t)
    t = re.sub(r"\bVIENTOS\s+DEL?\s+([A-Z\-]+(?:\s*[OY]\s*[A-Z\-]+)?)\s+(\d+(?:\s*[AOUY]\s*\d+)?)\s+EN\s+CURSO(?:\s+[OU]\s+(\d+))?\b", lambda m: f"{m.group(1)} {m.group(2)}" + (f" OR {m.group(3)}" if m.group(3) else "") + " WINDS IN PROGRESS", t)
    t = re.sub(r"\bEN\s+CURSO\b", "IN PROGRESS", t)
    t = re.sub(r"\bDE\s+OESTE\s+A\s+ESTE\b", "FROM WEST TO EAST", t)
    t = re.sub(r"\bDE\s+ESTE\s+A\s+OESTE\b", "FROM EAST TO WEST", t)
    t = re.sub(r"\bMAR\s+ADENTRO\b", "OFFSHORE", t)
    t = re.sub(r"\bCERCA\s+DE\s+LA\s+COSTA\b", "NEAR THE COAST", t)
    t = re.sub(r"\bEN\s+ZONAS\s+COSTERAS\b", "IN COASTAL AREAS", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "ON THE " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)] + " COAST", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\s+SUR\b", "ON THE SOUTH COAST", t)
    t = re.sub(r"\bEN\s+LA\s+COSTA\b", "ON THE COAST", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+ESTE\b", "IN THE EASTERN HALF", t)
    t = re.sub(r"\bEN\s+LA\s+MITAD\s+OESTE\b", "IN THE WESTERN HALF", t)
    t = re.sub(r"\bEN\s+EL\s+TERCIO\s+ESTE\b", "IN THE EASTERN THIRD", t)
    t = re.sub(r"\bEN\s+EL\s+TERCIO\s+OESTE\b", "IN THE WESTERN THIRD", t)
    t = re.sub(r"\bEN\s+LOS\s+EXTREMOS\b", "IN EXTREME AREAS", t)
    t = re.sub(r"\bEN\s+(?:EL\s+)?EXTREMO\s+(NOROESTE|NORDESTE|SUROESTE|SURESTE)\b", lambda m: "IN THE EXTREME " + {"NOROESTE":"NW","NORDESTE":"NE","SUROESTE":"SW","SURESTE":"SE"}[m.group(1)], t)
    t = re.sub(r"\bEN\s+(?:EL\s+)?EXTREMO\s+([NSEW]{1,2})\b", r"IN THE EXTREME \1", t)
    t = re.sub(r"\bEN\s+EL\s+EXTREMO\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "IN THE EXTREME " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)], t)
    t = re.sub(r"\bEN\s+(?:EL\s+)?EXTREMO\s+(ESTE|OESTE|NORTE|SUR)\b", lambda m: "IN THE EXTREME " + {"ESTE":"EAST","OESTE":"WEST","NORTE":"NORTH","SUR":"SOUTH"}[m.group(1)], t)
    t = re.sub(r"\bNORDESTE\s+DE\s+MENORCA\b", "NE MENORCA", t)
    t = re.sub(r"\bNOROESTE\s+DE\s+MENORCA\b", "NW MENORCA", t)
    t = re.sub(r"\bSURESTE\s+DE\s+MENORCA\b", "SE MENORCA", t)
    t = re.sub(r"\bSUROESTE\s+DE\s+MENORCA\b", "SW MENORCA", t)
    t = re.sub(r"\b(?:EN\s+EL\s+)?RESTO\b", "ELSEWHERE", t)
    t = re.sub(r"\b(?:EXCEPTO|SALVO)\b", "EXCEPT", t)
    t = re.sub(r"\bGIRANDO,\s*EN\s+DRAGONERA,\s*A\s+([A-Z0-9\s]+?)(?=\.|$)", r"TURNING TO \1 OFF DRAGONERA", t)
    t = re.sub(r"\bEN\s+DRAGONERA\b", "OFF DRAGONERA", t)
    t = re.sub(r"\bDE\s+NORTE\s+A\s+SUR\b", "FROM NORTH TO SOUTH", t)
    t = re.sub(r"\bDE\s+SUR\s+A\s+NORTE\b", "FROM SOUTH TO NORTH", t)
    for es_dir, en_dir in [("NOROESTE", "NW"), ("NORDESTE", "NE"), ("SUROESTE", "SW"), ("SURESTE", "SE"), ("NORTE", "NORTH"), ("SUR", "SOUTH"), ("ESTE", "EAST"), ("OESTE", "WEST")]:
        t = re.sub(rf"\b(?:EN\s+EL|AL)\s+{es_dir}\b", f"IN THE {en_dir}", t)
        t = re.sub(rf"\bDEL?\s+{es_dir}\b", f"FROM THE {en_dir}", t)
        t = re.sub(rf"\b{es_dir}\b", en_dir, t)
    t = re.sub(r"\bEN\s+(?:EL\s+)?([NSEW]{1,2})\b", r"IN THE \1", t)

    t = re.sub(r"\bCOMPONENTE\s+([NSEW]{1,2})\b", r"\1'LY", t)
    t = re.sub(r"\b(?:DEL\s+)?SECTOR\s+([NSEW]{1,2})\b", r"\1'LY SECTOR", t)
    t = re.sub(r"\bVARIABLE\s+(CICL[OÓ]NICO|ANTICICL[OÓ]NICO)\b", r"\1", t)
    t = re.sub(r"\bANTICICL[OÓ]NICO\b", "ANTICYCLONIC", t)
    t = re.sub(r"\bCICL[OÓ]NICO\b", "CYCLONIC", t)
    t = re.sub(r"\bPRINCIPALMENTE\b", "MAINLY", t)
    t = re.sub(r"\bVARIABLE\b", "VRB", t)
    t = re.sub(r"\bTEMPORALMENTE\b", "TEMPORARILY", t)
    t = re.sub(r"\bLOCALMENTE\b", "LOCALLY", t)
    t = re.sub(r"\bOCASIONALMENTE\b", "OCCASIONALLY", t)
    t = re.sub(r"\bTENDIENDO\s+PRONTO\s+A\s+([A-Z0-9\s]+?)(?=,|\.|$)", r"BECOMING \1 SOON", t)
    t = re.sub(r"\bTENDIENDO\s+A\b", "BECOMING", t)
    t = re.sub(r"\bTENDIENDO\b", "BECOMING", t)
    t = re.sub(r"\bARRECIANDO\s+A\b", "INCREASING TO", t)
    t = re.sub(r"\bARRECIANDO\s+(\d)", r"INCREASING TO \1", t)
    t = re.sub(r"\bARRECIANDO\b", "INCREASING", t)
    t = re.sub(r"\bAMAINANDO\s+A\b", "DECREASING TO", t)
    t = re.sub(r"\bAMAINANDO\b", "DECREASING", t)
    t = re.sub(r"\bGIRANDO\s+A\b", "TURNING TO", t)
    t = re.sub(r"\bGIRANDO\b", "TURNING", t)
    t = re.sub(r"\bCON\s+RACHAS\b", "WITH GUSTS", t)
    t = re.sub(r"\bRACHAS\b", "GUSTS", t)

    t = re.sub(r"\b[AÁ]REAS\s+DE\s+BRUMA\s+O\s+NIEBLA\b", "AREAS OF MIST OR FOG", t)
    t = re.sub(r"\b[AÁ]REAS\s+DE\s+REGULAR\b", "AREAS OF MODERATE VISIBILITY", t)
    t = re.sub(r"\bCON\s+[AÁ]REAS\s+DE\b", "WITH AREAS OF", t)
    t = re.sub(r"\b[AÁ]REAS\s+DE\b", "AREAS OF", t)
    t = re.sub(r"\bREGULAR\s+O\s+MALA\b", "MODERATE OR POOR VISIBILITY", t)
    t = re.sub(r"\bPOR\s+CALIMA\b", "DUE TO DUST HAZE", t)
    t = re.sub(r"\bCALIMA\b", "DUST HAZE", t)
    t = re.sub(r"\bBRUMA\b", "MIST", t)
    t = re.sub(r"\bNIEBLA\b", "FOG", t)
    t = re.sub(r"\bREGULAR\b", "MODERATE VISIBILITY", t)
    t = re.sub(r"\bMALA\b", "POOR", t)
    t = re.sub(r"\bBUENA\b", "GOOD", t)
    t = re.sub(r"\bAUMENTANDO\s+(?:A|HASTA)(?=\s+(?:RIZADA|MAREJADILLA|MAREJADA|FUERTE|GRUESA|MUY|ARBOLADA|MONTAÑOSA))\b", "INCREASING TO", t)
    t = re.sub(r"\bAUMENTANDO\b", "INCREASING", t)
    t = re.sub(r"\bDISMINUYENDO\s+A\b", "DECREASING TO", t)
    t = re.sub(r"\bDISMINUYENDO\b", "DECREASING", t)
    t = re.sub(r"\bRIZADA\s+O\s+MAREJADILLA\b", "RIPPLED OR SMOOTH", t)
    t = re.sub(r"\bMAREJADILLA\s+O\s+MAREJADA\b", "SMOOTH OR SLIGHT", t)
    t = re.sub(r"\bMAREJADILLA\s+A\s+MAREJADA\b", "SMOOTH TO SLIGHT", t)
    t = re.sub(r"\bMAREJADA\s+A\s+FUERTE\s+MAREJADA\b", "SLIGHT TO MODERATE", t)
    t = re.sub(r"\bMAREJADA\s+A\s+GRUESA\b", "SLIGHT TO ROUGH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\s+A\s+MUY\s+GRUESA\b", "MODERATE TO VERY ROUGH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\s+A\s+GRUESA\b", "MODERATE TO ROUGH", t)
    t = re.sub(r"\bCALMA\b", "CALM", t)
    t = re.sub(r"\bRIZADA\b", "RIPPLED", t)
    t = re.sub(r"\bMAREJADILLA\b", "SMOOTH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\b", "MODERATE", t)
    t = re.sub(r"\bMUY\s+GRUESA\b", "VERY ROUGH", t)
    t = re.sub(r"\bMAREJADA\b", "SLIGHT", t)
    t = re.sub(r"\bGRUESA\b", "ROUGH", t)
    t = re.sub(r"\bARBOLADA\b", "HIGH", t)
    t = re.sub(r"\bMONTAÑOSA\b", "PHENOMENAL", t)
    t = re.sub(r"\bAGUACEROS\s+LOCALMENTE\s+FUERTES\b", "LOCALLY HEAVY SHOWERS", t)
    t = re.sub(r"\b(?:AGUACEROS|CHUBASCOS)\s+OCASIONALES\b", "OCCASIONAL SHOWERS", t)
    t = re.sub(r"\bAGUACEROS\s+AISLADOS\b", "ISOLATED SHOWERS", t)
    t = re.sub(r"\bAGUACEROS\s+DISPERSOS\b", "SCATTERED SHOWERS", t)
    t = re.sub(r"\b(?:ALGUNOS\s+AGUACEROS|ALG[UÚ]N\s+AGUACERO)\b", "SOME SHOWERS", t)
    t = re.sub(r"\b(?:AGUACEROS|CHUBASCOS)\b", "SHOWERS", t)
    t = re.sub(r"\bALGUNA\s+TORMENTA\b", "ISOLATED THUNDERSTORMS", t)
    t = re.sub(r"\bTORMENTAS\s+OCASIONALES\b", "OCCASIONAL THUNDERSTORMS", t)
    t = re.sub(r"\bTORMENTAS\b", "THUNDERSTORMS", t)
    t = re.sub(r"\bLLUVIA\s+OCASIONAL\b", "OCCASIONAL RAIN", t)
    t = re.sub(r"\b(?:LLUVIAS|LLUVIA)\b", "RAIN", t)

    t = re.sub(r"\b(\d+)\s+A\s+(\d+)\b", r"\1 TO \2", t)
    t = re.sub(r"\bCON\b", "WITH", t)
    t = re.sub(r"\bPERO\b", "BUT", t)
    t = re.sub(r"\s+A\s+", " TO ", t)
    t = re.sub(r"\s+Y(?=[,\s])", " &", t)
    t = re.sub(r"\s+[OU]\s+", " OR ", t)
    t = re.sub(r"\bFROM\s+EL\s+(NORTH|SOUTH|EAST|WEST|NW|NE|SW|SE)\b", r"FROM THE \1", t)
    t = re.sub(r"\bEN\s+([A-ZÁÉÍÓÚÑ]+)\b", r"IN \1", t)
    t = restaurar_toponimos(t)
    t = re.sub(r"\bTO\s+FEW\s+SHOWERS\b", "SOME SHOWERS", t)
    t = t.replace("CAPE CAPE ", "CAPE ").replace("EXCEPT IN EL ", "EXCEPT IN THE ").replace("WITH TO MAIN CENTRE", "WITH A MAIN CENTRE").replace("FORMATION OF TO ", "FORMATION OF A ")
    t = t.replace("OVER THE THE AZORES", "OVER THE AZORES").replace("TURNING TO THROUGHOUT THE AREA TO", "SHIFTING THROUGHOUT THE AREA TO").replace("IN ELSEWHERE", "ELSEWHERE")
    t = re.sub(r"\bBETWEEN\s+([A-Z]+)\s+&\s+AT\s+MIDDAY\b", r"BETWEEN \1 & MIDDAY", t)
    t = re.sub(r"\bIN\s+LAS\s+COSTAS\s+(EAST|WEST|NORTH|SOUTH)\b", r"ON THE \1 COASTS", t)
    t = re.sub(r"\bVIENTO\s+FROM\s+THE\s+(NORTH|SOUTH|EAST|WEST)\s+OR\s+(NW|NE|SW|SE)\s+DE\s+(\d+)\s+TO\s+(\d+)\s+KM/H\s*\(FUERZA\s+(\d+)\)", r"\1 OR \2 WIND OF \3 TO \4 KM/H (FORCE \5)", t)
    t = s_fix = t.replace("THE THE AZORES", "THE AZORES").replace("WEST DE THE AZORES", "WEST OF THE AZORES")
    t = t.replace("WITH BAJAS SECUNDARIAS & FRENTE ASOCIADOS", "WITH SECONDARY LOWS & ASSOCIATED FRONTS").replace("IN COSTAS SW", "ON THE SW COASTS").replace("EXCEPT COSTA SW", "EXCEPT THE SW COAST").replace("INCREASING OF 2 TO 3 M", "INCREASING TO 2 TO 3 M")
    t = t.replace("IN EL EXTREME ", "IN THE EXTREME ").replace("NW DE A CORUÑA", "NW OF A CORUÑA")
    t = re.sub(r"\bVIENTO\s+FROM\s+THE\s+(NORTH|SOUTH|EAST|WEST|NW|NE|SW|SE)\s+DE\s+(\d+)\s+TO\s+(\d+)\s+KM/H\s*\(FUERZA\s+(\d+)\)", r"\1 WIND OF \2 TO \3 KM/H (FORCE \4)", t)
    t = re.sub(r"\bGRANIZO\b", "HAIL", t)
    t = t.replace("FUERTE SLIGHT TO ROUGH", "MODERATE TO ROUGH").replace("N OR NW DE 5 TO 7", "N OR NW 5 TO 7").replace("LOW DIANE DE 980", "LOW DIANE OF 980")
    t = t.replace("COAST OF DE LA GOMERA", "COAST OF LA GOMERA").replace("WEST DE LA GOMERA", "WEST OF LA GOMERA").replace("COAST NE DE TENERIFE", "NE COAST OF TENERIFE")
    t = t.replace("OF EMPORDÀ, DE BARCELONA", "OF EMPORDÀ, BARCELONA")
    t = re.sub(r"\bVIENTO\s+([NSEW]{1,3}\s+\d+(?:\s+OR\s+\d+)?)\b", r"\1 WIND", t)
    t = t.replace("TOWARDS EL SE DE ICELAND", "TOWARDS SE ICELAND").replace("SOUTH COAST DE LA GOMERA", "SOUTH COAST OF LA GOMERA").replace("CANAL DE JANDÍA-LA ISLETA", "JANDÍA-LA ISLETA CHANNEL")
    t = t.replace("TOWARDS EL SE DE ICELAND", "TOWARDS SE ICELAND").replace("SOUTH COAST DE LA GOMERA", "SOUTH COAST OF LA GOMERA").replace("CANAL DE JANDÍA-LA ISLETA", "JANDÍA-LA ISLETA CHANNEL")
    t = t.replace("NW OF TO CORUÑA", "NW OF A CORUÑA").replace("HIGH THE AZORES", "AZORES HIGH").replace("ALGUNA THUNDERSTORMS", "ISOLATED THUNDERSTORMS").replace("ON THE COAST NE", "ON THE NE COAST")
    t = t.replace("IN THE SE DE TENERIFE", "IN SE TENERIFE")
    t = t.replace("LOW DIANE DE 992", "LOW DIANE OF 992").replace("DECREASING TO DEL W OF", "DECREASING TO W OF")
    t = t.replace("NORTH DE GIRONA: :", "NORTH OF GIRONA:").replace("NORTH DE CASTELLÓN", "NORTHERN CASTELLÓN")
    t = t.replace("DECREASING TO LATER", "DECREASING LATER")
    t = re.sub(r"\bAL\s+(NE|NW|SE|SW)\b", r"IN THE \1", t)
    t = re.sub(r"\bPONIENTE\b", "W", t)
    t = re.sub(r"\bLEVANTE\b", "E", t)
    t = t.replace("LOW PRESSURE RELATIVAS", "RELATIVE LOW PRESSURE").replace("IN THE NORTH DE ITALY", "IN NORTHERN ITALY")
    t = t.replace("EXTENDING TO LA PENÍNSULA IBÉRICA", "EXTENDING TO THE IBERIAN PENINSULA").replace("MOVIÉNDOSE IN THE NE", "MOVING NE")
    t = re.sub(r"\b([NSEW]{1,3})\s+OF\s+SWELL\b", r"\1 SWELL", t)
    t = t.replace("IN THE GULF DE LEÓN", "IN THE GULF OF LION").replace("COSTAS DE LUGO", "COASTS OF LUGO")
    t = t.replace("EAST DE A CORUÑA", "EAST OF A CORUÑA").replace("EAST DE ASTURIAS", "EAST OF ASTURIAS")
    t = t.replace("DECREASING DE 1 TO 3", "DECREASING TO 1 TO 3").replace("DECREASING OF 1 TO 3", "DECREASING TO 1 TO 3").replace("DECREASING OF 2 TO 3", "DECREASING TO 2 TO 3")
    t = t.replace("MAR COMBINADA DEL N", "COMBINED SEA FROM THE N")
    t = t.replace("SE DE GRAN CANARIA", "SE OF GRAN CANARIA").replace("SW DE TENERIFE", "SW OF TENERIFE")
    t = t.replace("MOVING LENTAMENTE IN THE EAST", "MOVING SLOWLY TO THE EAST")
    t = t.replace("SOBRE ITALY", "OVER ITALY").replace("ALGUNO AGUACERO", "SOME SHOWERS")
    t = t.replace("EN A CORUÑA", "IN A CORUÑA").replace("MOVING UNTIL EL SE DE ICELAND", "MOVING TO SE ICELAND")
    t = t.replace("BUT DEL N IN EXTREME AREAS", "BUT N SWELL IN EXTREME AREAS").replace("DEL SW DE 1 M ELSEWHERE", "SW SWELL OF 1 M ELSEWHERE")
    t = t.replace("ROUGH LA FINAL", "ROUGH LATER").replace("IN EL SOUTHERN TARRAGONA", "IN SOUTHERN TARRAGONA")
    t = t.replace("NORTH DE GIRONA:", "NORTH OF GIRONA:")
    t = t.replace("THUNDERSTORMS AISLADAS", "ISOLATED THUNDERSTORMS").replace("ALGUNAS THUNDERSTORMS", "SOME THUNDERSTORMS")
    t = re.sub(r"\bARRECIENDO\b", "INCREASING", t)
    t = t.replace("TO THE SOUTH DE GREENLAND", "TO THE SOUTH OF GREENLAND").replace("MOVING UNTIL EL NORTH DE ESPAÑA", "MOVING TO NORTHERN SPAIN").replace("DISMINIYENDO", "DECREASING")
    t = normalizar_estilo_omm_en(t)
    return limpiar_texto(t)


def normalizar_estilo_omm_es(txt):
    if not txt: return ""
    t = re.sub(r"\b([1-9]|1[0-2])\s+(?:a|o|u)\s+([1-9]|1[0-2])\b", lambda m: f"{m.group(1)} {'u' if int(m.group(2))==8 else 'o'} {m.group(2)}" if abs(int(m.group(2))-int(m.group(1)))==1 else f"{m.group(1)} a {m.group(2)}", txt, flags=re.IGNORECASE)
    for a, b in [("noreste","nordeste"),("Noreste","Nordeste"),("NORESTE","NORDESTE"),("sureste","sudeste"),("Sureste","Sudeste"),("SURESTE","SUDESTE")]:
        t = re.sub(rf"\b{a}\b", b, t)
    return t

def normalizar_estilo_omm_en(txt):
    if not txt: return ""
    return re.sub(r"\b([1-9]|1[0-2])\s+(?:TO|OR)\s+([1-9]|1[0-2])\b", lambda m: f"{m.group(1)} OR {m.group(2)}" if abs(int(m.group(2))-int(m.group(1)))==1 else f"{m.group(1)} TO {m.group(2)}", txt)


def agrupar_zonas_audio(lista_zonas, cos, lang="en"):
    grupos = []
    for sid, nom in lista_zonas:
        d = cos.get(sid, {})
        v = exp_en(d.get("vto_en", "")) if lang == "en" else exp_es(d.get("vto_es", ""))
        m = (exp_en(d.get("mar_en", "")) if lang == "en" else exp_es(d.get("mar_es", ""))).lower()
        if grupos and grupos[-1]["v"] == v and grupos[-1]["m"] == m:
            grupos[-1]["noms"].append(nom)
        else:
            grupos.append({"noms": [nom], "v": v, "m": m})
    conj = " and " if lang == "en" else " y "
    out = []
    for g in grupos:
        cab = (g["noms"][0] if len(g["noms"]) == 1 else ", ".join(g["noms"][:-1]) + conj + g["noms"][-1]) + ":"
        out.append(f"{cab} {g['v']}, {g['m']}.")
    return out

def preparar_es_audio(txt):
    t = limpiar_texto(txt)
    t = re.sub(r"\b(?:SE\s+)?ESPERAN\s+VIENTOS\b", "se esperan vientos", t, flags=re.IGNORECASE)
    return t

def formatear_hora_24h_en(m):
    hh, mm = int(m.group(1)), int(m.group(2))
    h_str = f"zero {hh}" if hh < 10 else f"{hh}"
    if mm == 0:
        return f"{h_str} hours UTC"
    return f"{h_str} hours {mm} minutes UTC"

def exp_en(txt):
    rumbos = {
        "NNE": "north-northeast", "NNW": "north-northwest",
        "ENE": "east-northeast", "ESE": "east-southeast",
        "SSE": "south-southeast", "SSW": "south-southwest",
        "WSW": "west-southwest", "WNW": "west-northwest",
        "NE": "northeast", "NW": "northwest", "SE": "southeast", "SW": "southwest",
        "N": "north", "S": "south", "E": "east", "W": "west",
        "VRB": "variable"
    }
    t = txt
    t = re.sub(r"\b([NSEW]{1,3})'LY\b", lambda m: f"{rumbos.get(m.group(1), m.group(1))}erly", t)
    t = re.sub(r"\b([NSEW]{1,3})-([NSEW]{1,3})\b", lambda m: f"{rumbos.get(m.group(1), m.group(1))} to {rumbos.get(m.group(2), m.group(2))}", t)
    t = re.sub(r"\b(NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W|VRB)\b", lambda m: rumbos.get(m.group(1), m.group(1)), t)
    t = re.sub(r"\b(\d+)\s+TO\s+(\d+)\s*M\b", r"\1 to \2 meters", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)-(\d+)\s*M\b", r"\1 to \2 meters", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)\s*M\b", r"\1 meter", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)-(\d+)\b", r"\1 to \2", t)
    t = t.replace("&", "and").lower()
    t = re.sub(r"\b(\d{2}):(\d{2})\s*hours\s*utc\b", formatear_hora_24h_en, t)
    t = re.sub(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lambda m: m.group(1).capitalize(), t)
    t = t.replace(" utc", " u-t-c")
    return t

def exp_es(txt):
    rumbos = {
        "NNE": "nornordeste", "NNW": "nornoroeste",
        "ENE": "estenordeste", "ESE": "estesureste",
        "SSE": "sursureste", "SSW": "sursuroeste",
        "WSW": "oestesuroeste", "WNW": "oestenoroeste",
        "NE": "nordeste", "NW": "noroeste", "SE": "sureste", "SW": "suroeste",
        "N": "norte", "S": "sur", "E": "este", "W": "oeste"
    }
    t = preparar_es_audio(txt)
    t = re.sub(r"\b([NSEW]{1,3})-([NSEW]{1,3})\b", lambda m: f"{rumbos.get(m.group(1), m.group(1))} a {rumbos.get(m.group(2), m.group(2))}", t)
    t = re.sub(r"\b(NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)\b", lambda m: rumbos.get(m.group(1), m.group(1)), t)
    t = re.sub(r"\b(\d+)\s*(?:-|A)\s*(\d+)\s*M\b", r"\1 a \2 metros", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)\s*M\b", lambda m: "un metro" if int(m.group(1)) == 1 else f"{m.group(1)} metros", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)-(\d+)\b", r"\1 a \2", t)
    t = re.sub(r"\b(\d{2}):00\s+HORAS\s+UTC\b", lambda m: f"{int(m.group(1)):02d} horas u-t-c", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d{2}):(\d{2})\s+HORAS\s+UTC\b", lambda m: f"{int(m.group(1)):02d} horas {int(m.group(2))} minutos u-t-c", t, flags=re.IGNORECASE)
    t = re.sub(r"\bUTC\b", "u-t-c", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(hoy|mañana)\s+(lunes|martes|miércoles|jueves|viernes|sábado|domingo)\s+día\s+(\d{1,2})\b", r"\1, \2 día \3,", t, flags=re.IGNORECASE)
    return t

def descargar_bytes(url, intentos=3):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/xml,text/xml,text/html,*/*"
    })
    ultimo_error = None
    for intento in range(1, intentos + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as e:
            ultimo_error = e
            print(f"Intento {intento}/{intentos} fallido para {url}: {e}")
            if intento < intentos:
                time.sleep(4 * intento)
    raise ultimo_error

def parsear_xml(raw):
    for enc in ("iso-8859-15", "iso-8859-1", "utf-8"):
        try:
            return ET.fromstring(raw.decode(enc))
        except Exception:
            continue
    return ET.fromstring(raw)

def obtener_costera_web():
    raw = descargar_bytes(URLS_AEMET["costera_web"], intentos=3)
    html = raw.decode("iso-8859-15", errors="ignore")
    texto = re.sub(r"<[^>]+>", " ", html)
    texto = limpiar_texto(texto)

    patrones = [
        ("8040731", r"Menorca:\s*Costa\s*Norte:?"),
        ("8040732", r"Costa\s*Sur:?"),
        ("8040740", r"Canal\s*de\s*Menorca:?"),
        ("8040711", r"Costa\s*Noroeste\s*\(de\s*Dragonera\s*a\s*Formentor\):?"),
        ("8040712", r"Costa\s*Noreste\s*\(de\s*Formentor\s*a\s*Capdepera\):?"),
        ("8040713", r"Costa\s*Este\s*\(de\s*Capdepera\s*a\s*Salinas\):?"),
        ("8040714", r"Costa\s*Sur\s*\(de\s*Salinas\s*a\s*Dragonera\):?"),
        ("8040760", r"Aguas\s*costeras\s*de\s*Cabrera:?"),
        ("8040720", r"Canal\s*de\s*Mallorca:?"),
        ("8040770", r"Aguas\s*costeras\s*de\s*Ibiza:?"),
        ("8040780", r"Aguas\s*costeras\s*de\s*Formentera:?"),
    ]

    posiciones = []
    idx_busqueda = 0
    for sid, pat in patrones:
        m = re.search(pat, texto[idx_busqueda:], flags=re.IGNORECASE)
        if m:
            inicio = idx_busqueda + m.start()
            fin_cab = idx_busqueda + m.end()
            posiciones.append((sid, inicio, fin_cab))
            idx_busqueda = fin_cab

    cos = {}
    for i, (sid, inicio, fin_cab) in enumerate(posiciones):
        fin_bloque = posiciones[i + 1][1] if i + 1 < len(posiciones) else fin_cab + 450
        bloque = limpiar_texto(texto[fin_cab:fin_bloque])
        bloque = re.split(r"(?:4\.-|Tendencia|©\s*AEMET|Nota\s*legal)", bloque, maxsplit=1, flags=re.IGNORECASE)[0]
        partes = [limpiar_texto(p) for p in bloque.split(".") if limpiar_texto(p)]
        vto_es = (partes[0] + ".").upper() if len(partes) >= 1 else ""
        mar_es = (". ".join(partes[1:]) + ".").upper() if len(partes) >= 2 else ""
        cos[sid] = {
            "vto_es": vto_es,
            "vto_en": traducir_en(vto_es),
            "mar_es": mar_es,
            "mar_en": traducir_en(mar_es)
        }
    return cos

def es_frase_mar_fen(s):
    if re.search(r"\bRACHAS\b", s):
        return False
    return bool(re.search(r"\b(?:RIZADA|MAREJADILLA|MAREJADA|FUERTE\s+MAREJADA|GRUESA|MUY\s+GRUESA|ARBOLADA|MONTAÑOSA|CALMA|MAR\s+DE\s+FONDO|AGUACERO|AGUACEROS|CHUBASCOS|LLUVIA|LLUVIAS|TORMENTA|TORMENTAS|NIEBLA|BRUMA|CALIMA|REGULAR|MALA|BUENA)\b", s))

def partir_vto_mar(texto_raw):
    t = limpiar_texto(texto_raw).upper()
    if not t:
        return "", ""
    if t in ("ID", "ÍDEM", "ID."):
        return "ID", "ID"
    partes = [limpiar_texto(p) for p in t.split(".") if limpiar_texto(p)]
    if len(partes) <= 1:
        return (partes[0] + ".") if partes else "", ""

    if any(":" in p for p in partes[1:]):
        vto_list, mar_list = [], []
        pref_mar = ""
        for p in partes:
            if ":" in p:
                cab, cuerpo = [x.strip() for x in p.split(":", 1)]
                if es_frase_mar_fen(cuerpo):
                    mar_list.append(f"{cab}: {cuerpo}.")
                else:
                    vto_list.append(f"{cab}: {cuerpo}.")
                    pref_mar = f"{cab}: "
            else:
                if es_frase_mar_fen(p):
                    mar_list.append(f"{pref_mar}{p}.")
                    pref_mar = ""
                else:
                    vto_list.append(f"{p}.")
        return " ".join(vto_list), " ".join(mar_list)

    vto_list = [partes[0] + "."]
    mar_list = []
    for p in partes[1:]:
        if re.search(r"\bRACHAS\b", p) and not es_frase_mar_fen(p):
            vto_list.append(p + ".")
        else:
            mar_list.append(p + ".")
    return " ".join(vto_list), " ".join(mar_list)

def formatear_ddhhmm_es(ddhhmm, ahora_utc):
    dia, hora, minu = int(ddhhmm[0:2]), int(ddhhmm[2:4]), int(ddhhmm[4:6])
    if not (1 <= dia <= 31 and 0 <= hora <= 24 and 0 <= minu <= 59):
        return ddhhmm
    extra_dia = 1 if hora == 24 else 0
    if hora == 24:
        hora = 0
    try:
        dt = ahora_utc.replace(day=dia, hour=hora, minute=minu, second=0, microsecond=0) + timedelta(days=extra_dia)
    except ValueError:
        return ddhhmm
    if dia < ahora_utc.day and ahora_utc.day > 20:
        dt = dt.replace(year=dt.year + 1, month=1) if dt.month == 12 else dt.replace(month=dt.month + 1)
    diff = (dt.date() - ahora_utc.date()).days
    d_sem = DIAS_ES[dt.weekday()]
    pref = f"HOY {d_sem} DÍA {dt.day}" if diff == 0 else (f"MAÑANA {d_sem} DÍA {dt.day}" if diff == 1 else f"EL {d_sem} DÍA {dt.day}")
    h_txt = "A MEDIANOCHE" if (hora == 0 and minu == 0) else ("AL MEDIODÍA" if (hora == 12 and minu == 0) else f"A LAS {hora:02d}:{minu:02d} HORAS UTC")
    return f"{pref} {h_txt}"
def expandir_fechas_aviso(texto_es, ahora_utc):
    return re.sub(r"\b(\d{6})(?:\s*UTC)?\b", lambda m: formatear_ddhhmm_es(m.group(1), ahora_utc), texto_es)

# Si AEMET no responde no se puede decir que no hay avisos.
AVISOS_CAIDOS_EN = "GALE WARNINGS NOT AVAILABLE – CHECK WITH AEMET."
AVISOS_CAIDOS_ES = "AVISOS NO DISPONIBLES – CONSULTAR AEMET."

def parsear_avisos(raw):
    """Como parsear_xml, pero rechaza lo que no sea un boletín de avisos (p. ej. una página de error)."""
    root = parsear_xml(raw)
    if not (root.get("id") or "").upper().startswith("WO"):
        raise ValueError("la respuesta no es un boletín de avisos de AEMET")
    return root

def obtener_datos(f_str=None, cab_utc=None):
    dt_emision = datetime.strptime(f"{f_str} {cab_utc}", "%y%m%d %H:%M").replace(tzinfo=ZoneInfo("UTC")) if (f_str and cab_utc) else datetime.now(ZoneInfo("UTC"))
    root_am = parsear_xml(descargar_bytes(URLS_AEMET["altamar"]))
    root_cos = parsear_xml(descargar_bytes(URLS_AEMET["costera"]))
    try:
        root_av = parsear_avisos(descargar_bytes(URLS_AEMET["avisos_am"], intentos=2))
    except Exception as e:
        print(f"AVISOS NO DISPONIBLES: {type(e).__name__}: {e}")
        root_av = None

    av_en, av_es, av_meta, am, cos = [], [], [], {}, {}
    if root_av is None:
        av_en, av_es, av_meta = [AVISOS_CAIDOS_EN], [AVISOS_CAIDOS_ES], [{"no_disponible": True}]
    ahora_utc = datetime.now(ZoneInfo("UTC"))

    for zid, nom_en, nom_es in [("9204", "CABRERA HSA", "AM CABRERA"), ("9205", "BALEARES HSA", "AM BALEARES"), ("9206", "MENORCA HSA", "AM MENORCA")]:
        z = next((x for x in root_am.findall(".//zona") if x.get("id") == zid), None)
        if z is not None:
            v, m = partir_vto_mar(z.find(".//texto").text if z.find(".//texto") is not None else "")
            v_o, m_o = normalizar_estilo_omm_es(v), normalizar_estilo_omm_es(m)
            am[zid] = {"vto_es": v_o, "vto_en": traducir_en(v), "mar_es": m_o, "mar_en": traducir_en(m)}

        if root_av is not None:
            az = next((x for x in root_av.findall(".//zona") if x.get("id") == zid), None)
            if az is not None and az.find(".//texto") is not None and limpiar_texto(az.find(".//texto").text):
                raw_av = limpiar_texto(az.find(".//texto").text).upper()
                m_ini = re.search(r"\bDESDE\s+(\d{2})(\d{2})(\d{2})\s*UTC\b", raw_av)
                en_curso = False
                if m_ini:
                    dia_av, h_av, min_av = int(m_ini.group(1)), int(m_ini.group(2)), int(m_ini.group(3))
                    try:
                        dt_av = ahora_utc.replace(day=dia_av, hour=h_av, minute=min_av, second=0, microsecond=0)
                        if dt_av <= ahora_utc + timedelta(minutes=55):
                            en_curso = True
                    except Exception:
                        pass
                if "EN CURSO" in raw_av:
                    en_curso = True
                if en_curso and "EN CURSO" not in raw_av:
                    te = re.sub(r"^((?:(?:EN\s+(?:EL\s+)?(?:EXTREMO\s+)?(?:NOROESTE|NORDESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE)|AL\s+(?:NORTE|SUR|ESTE|OESTE))[,:]?\s+)?)([NSEW]{1,3}(?:\s*[OY]\s*[NSEW]{1,3})?\s+\d+(?:\s*[AOUY]\s*\d+)?)", r"\1VIENTOS DEL \2 EN CURSO", raw_av)
                    te = re.sub(r"\s+DESDE\s+\d{6}\s*UTC\s+(?=HASTA\b)", " ", te)
                elif not en_curso and "ESPERAN" not in raw_av:
                    te = re.sub(r"^((?:(?:EN\s+(?:EL\s+)?(?:EXTREMO\s+)?(?:NOROESTE|NORDESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE)|AL\s+(?:NORTE|SUR|ESTE|OESTE))[,:]?\s+)?)([NSEW]{1,3}(?:\s*[OY]\s*[NSEW]{1,3})?\s+\d+(?:\s*[AOUY]\s*\d+)?)", r"\1SE ESPERAN VIENTOS DEL \2", raw_av)
                else:
                    te = raw_av
                te = expandir_fechas_aviso(te, dt_emision)
                tn = traducir_en(te)
                av_en.append(f"{nom_en}: {tn}")
                av_es.append(f"{nom_es}: {te}")
                av_meta.append({"zid": zid, "txt_en": tn, "txt_es": te, "en_curso": en_curso})

    for sid in ["8040731", "8040732", "8040740", "8040711", "8040712", "8040713", "8040714", "8040760", "8040720", "8040770", "8040780"]:
        s = next((x for x in root_cos.findall(".//subzona") if x.get("id") == sid), None)
        if s is not None:
            v, m = partir_vto_mar(s.find(".//texto").text if s.find(".//texto") is not None else "")
            v_o, m_o = normalizar_estilo_omm_es(v), normalizar_estilo_omm_es(m)
            cos[sid] = {"vto_es": v_o, "vto_en": traducir_en(v), "mar_es": m_o, "mar_en": traducir_en(m)}

    return av_en, av_es, av_meta, am, cos

def crear_pdf(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos):
    pdf_path = f"BOLETIN_METEO_{f_str}_{m_num}.pdf"
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        leftMargin=18,
        rightMargin=18,
        topMargin=18,
        bottomMargin=18
    )

    styles = getSampleStyleSheet()
    st_bold = ParagraphStyle("st_bold", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.3, leading=9.0, textColor=colors.black)
    st_norm = ParagraphStyle("st_norm", parent=styles["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.6, textColor=colors.black)
    st_head = ParagraphStyle("st_head", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=10.5, textColor=colors.black)

    def p(txt, bold=False):
        return Paragraph(txt.replace("\n", "<br/>"), st_bold if bold else st_norm)

    filas = [
        [Paragraph("CCS PALMA", st_head), "", Paragraph(f"{f_str} – {m_num}", st_head), ""],
        [p("HORAS UTC DE EMISIÓN", True), "", p("07:35 – 10:35 – 15:35 – 20:35", True), ""],
        [p("CANAL 16", True), "", p("CANAL 16", True), ""],
        [
            p("X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER INFORMATION IN FOLLOWING CHANNELS:\nVESSELS IN MALLORCA & MENORCA AREA CHANGE TO CH10, ONE-ZERO.\nVESSELS IN IBIZA & FORMENTERA AREA CHANGE TO CH11, ONE-ONE."),
            "",
            p("X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA EN LOS SIGUIENTES CANALES:\nBUQUES EN LAS ZONAS DE MALLORCA Y MENORCA CANAL 10, UNO-CERO.\nBUQUES EN LAS ZONAS DE IBIZA Y FORMENTERA CANAL 11, UNO-UNO."),
            ""
        ],
        [p("CANAL 10 + 11", True), "", p("CANAL 10 + 11", True), ""],
        [
            p("X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR BALEARIC WATERS PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS."),
            "",
            p("X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE BALEARES FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS"),
            ""
        ]
    ]

    spans = [
        ("SPAN", (0, 0), (1, 0)), ("SPAN", (2, 0), (3, 0)),
        ("SPAN", (0, 1), (1, 1)), ("SPAN", (2, 1), (3, 1)),
        ("SPAN", (0, 2), (1, 2)), ("SPAN", (2, 2), (3, 2)),
        ("SPAN", (0, 3), (1, 3)), ("SPAN", (2, 3), (3, 3)),
        ("SPAN", (0, 4), (1, 4)), ("SPAN", (2, 4), (3, 4)),
        ("SPAN", (0, 5), (1, 5)), ("SPAN", (2, 5), (3, 5)),
    ]
    gris_rows = [0, 1, 2, 4]

    if True:
        r = len(filas)
        filas.append([p("GALE WARNING:", True), "", p("AVISO DE TEMPORAL:", True), ""])
        spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
        gris_rows.append(r)

        r = len(filas)
        txt_av_en = "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE (WARNINGS: NIL)."
        txt_av_es = "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL)."
        filas.append([p(txt_av_en), "", p(txt_av_es), ""])
        spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]

    r = len(filas)
    filas.append([p("HIGH SEA AREAS:", True), "", p("ZONAS DE ALTA MAR:", True), ""])
    spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
    gris_rows.append(r)

    for zid, nom_en, nom_es in [("9204", "CABRERA HSA", "AM CABRERA:"), ("9205", "BALEARES HSA", "AM BALEARES:"), ("9206", "MENORCA HSA", "AM MENORCA:")]:
        r = len(filas)
        filas.append([p(nom_en, True), "", p(nom_es, True), ""])
        spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
        gris_rows.append(r)

        d = am.get(zid, {})
        filas.append([p("WND", True), p(d.get("vto_en", "")), p("VTO", True), p(d.get("vto_es", ""))])
        filas.append([p("SEA", True), p(d.get("mar_en", "")), p("MAR", True), p(d.get("mar_es", ""))])

    r = len(filas)
    filas.append([p("COASTAL WATERS:", True), "", p("AGUAS COSTERAS:", True), ""])
    spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
    gris_rows.append(r)

    bloques_cos = [
        ("MENORCA COASTAL WATERS:", "AGUAS COSTERAS DE MENORCA:", [
            ("8040731", "N COAST", "COSTA N"),
            ("8040732", "S COAST", "COSTA S"),
            ("8040740", "MENORCA CHANNEL", "CANAL DE MENORCA"),
        ]),
        ("MALLORCA COASTAL WATERS:", "AGUAS COSTERAS DE MALLORCA:", [
            ("8040711", "NW COAST (FROM DRAGONERA TO FORMENTOR):", "COSTA NW (DE DRAGONERA A FORMENTOR):"),
            ("8040712", "NE COAST (FROM FORMENTOR TO CAPDEPERA):", "COSTA NE (DE FORMENTOR A CAPDEPERA):"),
            ("8040713", "E COAST (FROM CAPDEPERA TO SALINAS):", "COSTA E (DE CAPDEPERA A SALINAS):"),
            ("8040714", "S COAST (FROM SALINAS TO DRAGONERA):", "COSTA S (DE SALINAS A DRAGONERA):"),
            ("8040760", "CABRERA COASTAL WATERS", "AGUAS COSTERAS DE CABRERA"),
            ("8040720", "MALLORCA CHANNEL", "CANAL DE MALLORCA"),
            ("8040770", "IBIZA COASTAL WATERS", "AGUAS COSTERAS DE IBIZA"),
            ("8040780", "FORMENTERA COASTAL WATERS", "AGUAS COSTERAS DE FORMENTERA"),
        ])
    ]

    for cab_en, cab_es, lista in bloques_cos:
        r = len(filas)
        filas.append([p(cab_en, True), "", p(cab_es, True), ""])
        spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
        gris_rows.append(r)

        prev_sig = None
        for sid, nom_en, nom_es in lista:
            r = len(filas)
            filas.append([p(nom_en, True), "", p(nom_es, True), ""])
            spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
            gris_rows.append(r)

            d = cos.get(sid, {})
            sig = (d.get("vto_es", ""), d.get("mar_es", ""))
            if prev_sig is not None and sig == prev_sig and sig != ("", ""):
                filas.append([p("WND", True), p("ID"), p("VTO", True), p("ID")])
                filas.append([p("SEA", True), p("ID"), p("MAR", True), p("ID")])
            else:
                filas.append([p("WND", True), p(d.get("vto_en", "")), p("VTO", True), p(d.get("vto_es", ""))])
                filas.append([p("SEA", True), p(d.get("mar_en", "")), p("MAR", True), p(d.get("mar_es", ""))])
            prev_sig = sig

    r = len(filas)
    filas.append([
        p(f"NEXT WEATHER BULLETIN WILL BE BROADCAST {prox_en}. THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE. END OF WEATHER INFORMATION.", True),
        "",
        p(f"EL PRÓXIMO BOLETÍN SE EMITIRÁ {prox_es}. AQUÍ SALVAMENTO MARÍTIMO PALMA. FIN DE LA INFORMACIÓN METEOROLÓGICA.", True),
        ""
    ])
    spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]

    col_widths = [32, 247.5, 32, 247.5]
    tabla = Table(filas, colWidths=col_widths)

    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ] + spans

    for gr in gris_rows:
        txt_celda = re.sub(r"<[^>]+>", "", str(getattr(filas[gr][0], "text", ""))).upper()
        if gr == 0 or "GALE WARNING" in txt_celda:
            estilo.append(("BACKGROUND", (0, gr), (-1, gr), colors.HexColor("#F4B084")))
        elif any(k in txt_celda for k in ("HORAS UTC", "CANAL 16", "CANAL 10", "HIGH SEA AREAS", "COASTAL WATERS:")):
            estilo.append(("BACKGROUND", (0, gr), (-1, gr), colors.HexColor("#FCE4D6")))
        else:
            estilo.append(("BACKGROUND", (0, gr), (-1, gr), colors.HexColor("#EDEDED")))
        if gr + 2 < len(filas):
            estilo.append(("NOSPLIT", (0, gr), (-1, gr + 2)))
    if True:
        estilo.append(("BACKGROUND", (0, 7), (-1, 7), colors.HexColor("#FFF2CC")))

    tabla.setStyle(TableStyle(estilo))
    doc.build([tabla])
    return pdf_path

def set_cell_shading(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    tcPr.append(shd)

def set_cell_margins(cell, top=40, bottom=40, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def write_cell(cell, text, bold=False, size=7.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)
    set_cell_margins(cell)

def crear_docx(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos):
    docx_path = f"BOLETIN_METEO_{f_str}_{m_num}.docx"
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(0.8)
        sec.bottom_margin = Cm(0.8)
        sec.left_margin = Cm(0.8)
        sec.right_margin = Cm(0.8)

    filas_data = [
        ("HEADER", "CCS PALMA", f"{f_str} – {m_num}", 9.0),
        ("GRAY", "HORAS UTC DE EMISIÓN", "07:35 – 10:35 – 15:35 – 20:35", 7.5),
        ("GRAY", "CANAL 16", "CANAL 16", 7.5),
        ("NORMAL",
         "X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER INFORMATION IN FOLLOWING CHANNELS:\nVESSELS IN MALLORCA & MENORCA AREA CHANGE TO CH10, ONE-ZERO.\nVESSELS IN IBIZA & FORMENTERA AREA CHANGE TO CH11, ONE-ONE.",
         "X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA EN LOS SIGUIENTES CANALES:\nBUQUES EN LAS ZONAS DE MALLORCA Y MENORCA CANAL 10, UNO-CERO.\nBUQUES EN LAS ZONAS DE IBIZA Y FORMENTERA CANAL 11, UNO-UNO.",
         7.5),
        ("GRAY", "CANAL 10 + 11", "CANAL 10 + 11", 7.5),
        ("NORMAL",
         "X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR BALEARIC WATERS PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS.",
         "X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE BALEARES FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS",
         7.5),
    ]

    if True:
        filas_data.append(("GRAY", "GALE WARNING:", "AVISO DE TEMPORAL:", 7.5))
        txt_av_en = "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE (WARNINGS: NIL)."
        txt_av_es = "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL)."
        filas_data.append(("NORMAL", txt_av_en, txt_av_es, 7.5))

    filas_data.append(("GRAY", "HIGH SEA AREAS:", "ZONAS DE ALTA MAR:", 7.5))
    for zid, nom_en, nom_es in [("9204", "CABRERA HSA", "AM CABRERA:"), ("9205", "BALEARES HSA", "AM BALEARES:"), ("9206", "MENORCA HSA", "AM MENORCA:")]:
        filas_data.append(("GRAY", nom_en, nom_es, 7.5))
        d = am.get(zid, {})
        filas_data.append(("SPLIT", ("WND", d.get("vto_en", "")), ("VTO", d.get("vto_es", "")), 7.5))
        filas_data.append(("SPLIT", ("SEA", d.get("mar_en", "")), ("MAR", d.get("mar_es", "")), 7.5))

    filas_data.append(("GRAY", "COASTAL WATERS:", "AGUAS COSTERAS:", 7.5))
    bloques_cos = [
        ("MENORCA COASTAL WATERS:", "AGUAS COSTERAS DE MENORCA:", [
            ("8040731", "N COAST", "COSTA N"),
            ("8040732", "S COAST", "COSTA S"),
            ("8040740", "MENORCA CHANNEL", "CANAL DE MENORCA"),
        ]),
        ("MALLORCA COASTAL WATERS:", "AGUAS COSTERAS DE MALLORCA:", [
            ("8040711", "NW COAST (FROM DRAGONERA TO FORMENTOR):", "COSTA NW (DE DRAGONERA A FORMENTOR):"),
            ("8040712", "NE COAST (FROM FORMENTOR TO CAPDEPERA):", "COSTA NE (DE FORMENTOR A CAPDEPERA):"),
            ("8040713", "E COAST (FROM CAPDEPERA TO SALINAS):", "COSTA E (DE CAPDEPERA A SALINAS):"),
            ("8040714", "S COAST (FROM SALINAS TO DRAGONERA):", "COSTA S (DE SALINAS A DRAGONERA):"),
            ("8040760", "CABRERA COASTAL WATERS", "AGUAS COSTERAS DE CABRERA"),
            ("8040720", "MALLORCA CHANNEL", "CANAL DE MALLORCA"),
            ("8040770", "IBIZA COASTAL WATERS", "AGUAS COSTERAS DE IBIZA"),
            ("8040780", "FORMENTERA COASTAL WATERS", "AGUAS COSTERAS DE FORMENTERA"),
        ])
    ]

    for cab_en, cab_es, lista in bloques_cos:
        filas_data.append(("GRAY", cab_en, cab_es, 7.5))
        prev_sig = None
        for sid, nom_en, nom_es in lista:
            filas_data.append(("GRAY", nom_en, nom_es, 7.5))
            d = cos.get(sid, {})
            sig = (d.get("vto_es", ""), d.get("mar_es", ""))
            if prev_sig is not None and sig == prev_sig and sig != ("", ""):
                filas_data.append(("SPLIT", ("WND", "ID"), ("VTO", "ID"), 7.5))
                filas_data.append(("SPLIT", ("SEA", "ID"), ("MAR", "ID"), 7.5))
            else:
                filas_data.append(("SPLIT", ("WND", d.get("vto_en", "")), ("VTO", d.get("vto_es", "")), 7.5))
                filas_data.append(("SPLIT", ("SEA", d.get("mar_en", "")), ("MAR", d.get("mar_es", "")), 7.5))
            prev_sig = sig

    filas_data.append((
        "BOLD",
        f"NEXT WEATHER BULLETIN WILL BE BROADCAST {prox_en}. THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE. END OF WEATHER INFORMATION.",
        f"EL PRÓXIMO BOLETÍN SE EMITIRÁ {prox_es}. AQUÍ SALVAMENTO MARÍTIMO PALMA. FIN DE LA INFORMACIÓN METEOROLÓGICA.",
        7.5
    ))

    tbl = doc.add_table(rows=len(filas_data), cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    widths = [Cm(1.1), Cm(8.6), Cm(1.1), Cm(8.6)]

    for r_idx, (tipo, left_val, right_val, sz) in enumerate(filas_data):
        row = tbl.rows[r_idx]
        for c_idx, w in enumerate(widths):
            row.cells[c_idx].width = w

        if tipo == "SPLIT":
            write_cell(row.cells[0], left_val[0], bold=True, size=sz)
            write_cell(row.cells[1], left_val[1], bold=False, size=sz)
            write_cell(row.cells[2], right_val[0], bold=True, size=sz)
            write_cell(row.cells[3], right_val[1], bold=False, size=sz)
        else:
            c_left = row.cells[0].merge(row.cells[1])
            c_right = row.cells[2].merge(row.cells[3])
            is_bold = tipo in ("HEADER", "GRAY", "BOLD")
            write_cell(c_left, left_val, bold=is_bold, size=sz)
            write_cell(c_right, right_val, bold=is_bold, size=sz)
            if tipo == "HEADER" or "GALE WARNING" in left_val:
                set_cell_shading(c_left, "F4B084"); set_cell_shading(c_right, "F4B084")
            elif tipo == "GRAY" and any(k in left_val for k in ("HORAS UTC", "CANAL 16", "CANAL 10", "HIGH SEA AREAS", "COASTAL WATERS:")):
                set_cell_shading(c_left, "FCE4D6"); set_cell_shading(c_right, "FCE4D6")
            elif tipo == "GRAY":
                set_cell_shading(c_left, "EDEDED"); set_cell_shading(c_right, "EDEDED")
            elif "HSA:" in left_val:
                set_cell_shading(c_left, "FFF2CC"); set_cell_shading(c_right, "FFF2CC")

    doc.save(docx_path)
    return docx_path

async def tts_seg(texto, voz, rate="+0%"):
    tmp_mp3 = f"tmp_{abs(hash(texto + voz))}.mp3"
    comm = edge_tts.Communicate(texto, voz, rate=rate)
    await comm.save(tmp_mp3)
    tmp_wav = tmp_mp3 + ".wav"
    subprocess.run(["ffmpeg", "-y", "-i", tmp_mp3, tmp_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seg = AudioSegment.from_wav(tmp_wav)
    if os.path.exists(tmp_wav): os.remove(tmp_wav)
    if os.path.exists(tmp_mp3):
        os.remove(tmp_mp3)
    return seg

def exportar_wav(seg, nombre_wav):
    seg = seg.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    seg.export(nombre_wav, format="wav")

async def crear_audios(prox_en, prox_es, av_meta, am, cos):
    s1 = await tts_seg("All stations, all stations, all stations. This is Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre. Weather information in following channels: vessels in Majorca and Menorca area change to channel 10, one, zero. Vessels in Ibiza and Formenterra area change to channel 11, one, one.", "en-GB-LibbyNeural", "-4%")
    s2 = await tts_seg("Llamada general, llamada general, llamada general. Aquí Salvamento Marítimo Palma, Salvamento Marítimo Palma, Salvamento Marítimo Palma. Boletín de previsión meteorológica en los siguientes canales: buques en las zonas de Mallorca y Menorca canal 10, uno, cero. Buques en las zonas de Ibiza y Formentera canal 11, uno, uno.", "es-ES-AlvaroNeural", "+0%")
    exportar_wav(s1 + AudioSegment.silent(duration=1500) + s2, "01_CH16_ANUNCIO.wav")

    zen = {"9204":"Cabraira High Sea Area","9205":"Balearic High Sea Area","9206":"Menorca High Sea Area"}
    pen = ["All stations, all stations, all stations. This is Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre. Weather forecast for Balearic waters provided by the Spanish Meteorological Agency and valid for the next 24 hours."]
    if not av_meta:
        pen.append("No gale warnings in force.")
    for av in av_meta:
        if av.get("no_disponible"):
            pen.append("Gale warning information is not available at this time. Check with the Spanish Meteorological Agency.")
            continue
        tr = exp_en(re.sub(r"\b(\d+(?:\s+(?:TO|OR|&)\s+\d+)?)\s+WINDS\b", r"force \1 winds", av["txt_en"]))
        tr = re.sub(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lambda m: m.group(1).capitalize(), tr)
        tr = re.sub(r"\b(north|south|east|west|northeast|northwest|southeast|southwest|north-northeast|north-northwest|east-northeast|east-southeast|south-southeast|south-southwest|west-southwest|west-northwest)\b", lambda m: m.group(1).capitalize(), tr)
        tr = tr.replace(" utc", " u-t-c")
        pen.append(f"Gale warning in progress for {zen[av['zid']]}: {tr}." if av["en_curso"] else f"Gale warning for {zen[av['zid']]}: {tr}.")
    pen.append("High sea areas:")
    for zid, nom in [("9204","Cabraira High Sea Area:"),("9205","Balearic High Sea Area:"),("9206","Menorca High Sea Area:")]:
        d = am.get(zid,{}); pen.append(f"{nom} {exp_en(d.get('vto_en',''))}, {exp_en(d.get('mar_en','')).lower()}.")
    pen.append("Coastal waters:")
    uv, um = "", ""
    for cab, lst in [("Menorca coastal waters:",[("8040731","North coast:"),("8040732","South coast:"),("8040740","Menorca channel:")]),("Majorca coastal waters:",[("8040711","Northwest coast, from Dragonaira to Formentor:"),("8040712","Northeast coast, from Formentor to Capdepaira:"),("8040713","East coast, from Capdepaira to Saleenas:"),("8040714","South coast, from Saleenas to Dragonaira:"),("8040760","Cabraira coastal waters:"),("8040720","Majorca channel:"),("8040770","Ibiza coastal waters:"),("8040780","Formenterra coastal waters:")])]:
        pen.append(cab)
        for sid, nom in lst:
            d = cos.get(sid,{})
            if d.get("vto_en") != "ID": uv, um = exp_en(d.get("vto_en","")), exp_en(d.get("mar_en","")).lower()
            pen.append(f"{nom} {uv}, {um}.")
    p_en = re.sub(r'(\d{2}):(\d{2})\s*HOURS\s*UTC', lambda m: f"{int(m.group(1))} hours {int(m.group(2))} minutes UTC", prox_en.lower())
    pen.append(f"Next weather bulletin will be broadcast {p_en}. This is Palma Maritime Rescue Coordination Centre. End of weather information.")
    exportar_wav(await tts_seg("\n".join(pen), "en-GB-LibbyNeural", "-4%"), "02_CH10_11_ENGLISH.wav")

    zes = {"9204":"el altamar de Cabrera","9205":"el altamar de Baleares","9206":"el altamar de Menorca"}
    pes = ["Llamada general, llamada general, llamada general. Aquí Salvamento Marítimo Palma, Salvamento Marítimo Palma, Salvamento Marítimo Palma. Boletín de previsión meteorológica para la zona de Baleares facilitado por la Aemet, y válido para las próximas 24 horas."]
    if not av_meta:
        pes.append("No hay avisos de temporal en vigor.")
    for av in av_meta:
        if av.get("no_disponible"):
            pes.append("La información de avisos de temporal no está disponible en este momento. Consulte con la Aemet.")
            continue
        tr = exp_es(re.sub(r"\b(\d+(?:\s+[AOUY]\s+\d+)?)\s+(EN CURSO|HASTA|DESDE)\b", r"fuerza \1 \2", av["txt_es"])).lower().replace(" utc", " u-t-c")
        tr = re.sub(r"\b(?:se\s+)?esperan\s+vientos\b", "se esperan vientos", tr)
        pes.append(f"Aviso de temporal en curso para {zes[av['zid']]}: {tr}." if av["en_curso"] else f"Aviso de temporal para {zes[av['zid']]}: {tr}.")
    pes.append("Zonas de altamar:")
    for zid, nom in [("9204","Altamar de Cabrera:"),("9205","Altamar de Baleares:"),("9206","Altamar de Menorca:")]:
        d = am.get(zid,{}); pes.append(f"{nom} {exp_es(d.get('vto_es',''))}, {exp_es(d.get('mar_es','')).lower()}.")
    pes.append("Aguas costeras:")
    todas_es = ["8040731","8040732","8040740","8040711","8040712","8040713","8040714","8040760","8040720","8040770","8040780"]
    if len({(cos.get(k,{}).get("vto_es",""), cos.get(k,{}).get("mar_es","")) for k in todas_es}) == 1:
        d0 = cos.get("8040731", {})
        pes.append(f"Todas las aguas costeras de Baleares: {exp_es(d0.get('vto_es',''))}, {exp_es(d0.get('mar_es','')).lower()}.")
    else:
        for cab, lst in [("Aguas costeras de Menorca:",[("8040731","Costa norte"),("8040732","Costa sur"),("8040740","Canal de Menorca")]),("Aguas costeras de Mallorca:",[("8040711","Costa noroeste, de Dragonera a Formentor"),("8040712","Costa nordeste, de Formentor a Capdepera"),("8040713","Costa este, de Capdepera a Salinas"),("8040714","Costa sur, de Salinas a Dragonera"),("8040760","Aguas costeras de Cabrera"),("8040720","Canal de Mallorca"),("8040770","Aguas costeras de Ibiza"),("8040780","Aguas costeras de Formentera")])]:
            pes.append(cab)
            pes.extend(agrupar_zonas_audio(lst, cos, "es"))
    p_es = re.sub(r'(\d{2}):(\d{2})\s*HORAS\s*UTC', lambda m: f"{int(m.group(1))} horas {int(m.group(2))} minutos u-t-c", prox_es).lower()
    pes.append(f"El próximo boletín se emitirá {p_es}. Aquí Salvamento Marítimo Palma. Fin de la información meteorológica.")
    exportar_wav(await tts_seg("\n".join(pes), "es-ES-AlvaroNeural", "+0%"), "03_CH10_11_ESPANOL.wav")

    return ["01_CH16_ANUNCIO.wav", "02_CH10_11_ENGLISH.wav", "03_CH10_11_ESPANOL.wav"]

async def main_async():
    solo_local = "--local" in sys.argv

    f_str, m_num, cab_utc, prox_en, prox_es = determinar_turno()
    av_en, av_es, av_meta, am, cos = obtener_datos(f_str, cab_utc)
    pdf_path = crear_pdf(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos)
    docx_path = crear_docx(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos)
    wav_files = [] if "--solo-doc" in sys.argv else await crear_audios(prox_en, prox_es, av_meta, am, cos)

    if solo_local:
        print(f"MODO LOCAL COMPLETADO: generados {pdf_path}, {docx_path} y {wav_files} en {os.getcwd()}")
        return

    origen = os.environ["EMAIL_ORIGEN"].strip()
    clave = os.environ["EMAIL_PASS"].strip()
    destinos = [d.strip() for d in os.environ["EMAIL_DESTINO"].split(",") if d.strip()]

    msg = EmailMessage()
    msg["Subject"] = f"CCS PALMA - Boletín Meteo (PDF + Word + Audios) {f_str} ({m_num})"
    msg["From"] = origen
    msg["To"] = ", ".join(destinos)
    msg.set_content(f"Adjunto boletín meteorológico en PDF, archivo editable Word (.docx) y los 3 audios listos para emitir de CCS Palma ({f_str} - {m_num}).\n\nPróxima emisión: {prox_es}.")

    if any(av.get("no_disponible") for av in av_meta):
        msg.replace_header("Subject", "⚠️ AVISOS NO DISPONIBLES - " + msg["Subject"])
        msg.set_content("⚠️ No se han podido descargar los avisos de temporal de AEMET. Consúltalos en aemet.es antes de emitir.\n\n" + msg.get_content())

    with open(pdf_path, "rb") as f:
        msg.add_attachment(f.read(), maintype="application", subtype="pdf", filename=pdf_path)
    with open(docx_path, "rb") as f:
        msg.add_attachment(f.read(), maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document", filename=docx_path)
    for wav in wav_files:
        with open(wav, "rb") as f:
            msg.add_attachment(f.read(), maintype="audio", subtype="wav", filename=wav)

    servidor = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(servidor, 465) as smtp:
        smtp.login(origen, clave)
        smtp.send_message(msg)
    print(f"Enviado {pdf_path} + {docx_path} + audios WAV a {destinos}")

if __name__ == "__main__":
    asyncio.run(main_async())
