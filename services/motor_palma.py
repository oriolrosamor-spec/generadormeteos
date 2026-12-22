import os
import re
import sys
import time
import asyncio
import smtplib
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from email.message import EmailMessage

#
# import AudioSegment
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
    "altamar": "https://www.aemet.es/xml/maritima/FQNT42MM.xml",
    "costera": "https://www.aemet.es/xml/maritima/FQCA42MM.xml",
    "costera_web": "https://www.aemet.es/es/eltiempo/prediccion/maritima?p=bal"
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
    ahora = datetime.now(ZONA_PALMA)
    f_str = ahora.strftime("%y%m%d")
    hm = ahora.hour * 60 + ahora.minute

    if hm < 9 * 60 + 45:
        m_num = "METEO1"
        cab_utc = "07:35"
        prox_en = "TODAY AT 10:35 HOURS UTC"
        prox_es = "HOY A LAS 10:35 HORAS UTC"
    elif hm < 14 * 60 + 45:
        m_num = "METEO2"
        cab_utc = "10:35"
        prox_en = "TODAY AT 15:35 HOURS UTC"
        prox_es = "HOY A LAS 15:35 HORAS UTC"
    elif hm < 19 * 60 + 45:
        m_num = "METEO3"
        cab_utc = "15:35"
        prox_en = "TODAY AT 20:35 HOURS UTC"
        prox_es = "HOY A LAS 20:35 HORAS UTC"
    else:
        m_num = "METEO4"
        cab_utc = "20:35"
        prox_en = "TOMORROW AT 07:35 HOURS UTC"
        prox_es = "MAÑANA A LAS 07:35 HORAS UTC"

    return f_str, m_num, cab_utc, prox_en, prox_es

def traducir_en(txt):
    if not txt:
        return ""
    t = limpiar_texto(txt).upper()
    if t == "ID" or t == "ÍDEM":
        return "ID"

    # Fechas y días
    t = re.sub(r"\bMAÑANA\s+(LUNES|MARTES|MI[EÉ]RCOLES|JUEVES|VIERNES|S[AÁ]BADO|DOMINGO)\s+D[IÍ]A\s+(\d{1,2})\b",
               lambda m: f"TOMORROW, {DIAS_EN[DIAS_ES.index(m.group(1).replace('E','É').replace('A','Á') if m.group(1) in ['MIERCOLES','SABADO'] else m.group(1))]} THE {ordinal_en(int(m.group(2)))}", t)
    for d_es, d_en in zip(DIAS_ES, DIAS_EN):
        d_sin = d_es.replace("É", "E").replace("Á", "A")
        t = re.sub(rf"\bEL\s+(?:{d_es}|{d_sin})\s+D[IÍ]A\s+(\d{{1,2}})\b", lambda m, de=d_en: f"{de} THE {ordinal_en(int(m.group(1)))}", t)
        t = re.sub(rf"\b(?:{d_es}|{d_sin})\s+D[IÍ]A\s+(\d{{1,2}})\b", lambda m, de=d_en: f"{de} THE {ordinal_en(int(m.group(1)))}", t)
        t = re.sub(rf"\b(?:{d_es}|{d_sin})\b", d_en, t)

    # Momentos del día y conectores temporales
    t = re.sub(r"\bPOR\s+(?:AL|LA)\s+TARDE\b", "IN THE AFTERNOON", t)
    t = re.sub(r"\bPOR\s+LA\s+NOCHE\b", "IN THE EVENING", t)
    t = re.sub(r"\bPOR\s+LA\s+MAÑANA\b", "IN THE MORNING", t)
    t = re.sub(r"\bDURANTE\s+LA\s+NOCHE\b", "OVERNIGHT", t)
    t = re.sub(r"\bDESPU[EÉ]S\s+DE\s+MEDIANOCHE\b", "AFTER MIDNIGHT", t)
    t = re.sub(r"\bDESPU[EÉ]S\s+DEL?\s+ANOCHECER\b", "AFTER DUSK", t)
    t = re.sub(r"\bAL\s+ANOCHECER\b", "AT DUSK", t)
    t = re.sub(r"\bANOCHECER\b", "DUSK", t)
    t = re.sub(r"\bA\s+MEDIANOCHE\b", "AT MIDNIGHT", t)
    t = re.sub(r"\bMEDIANOCHE\b", "MIDNIGHT", t)
    t = re.sub(r"\bAL\s+MEDIOD[IÍ]A\b", "AT MIDDAY", t)
    t = re.sub(r"\bA\s+MEDIOD[IÍ]A\b", "AT MIDDAY", t)
    t = re.sub(r"\bMEDIOD[IÍ]A\b", "MIDDAY", t)
    t = re.sub(r"\bA\s+PARTIR\s+DE\s+LA\s+MADRUGADA\b", "FROM EARLY MORNING", t)
    t = re.sub(r"\bDE\s+MADRUGADA\b", "IN THE EARLY MORNING", t)
    t = re.sub(r"\bMADRUGADA\b", "EARLY MORNING", t)
    t = re.sub(r"\bA\s+LAS\s+(\d{2}):(\d{2})\s+HORAS\s+UTC\b", r"AT \1:\2 HOURS UTC", t)
    t = re.sub(r"\bA\s+LAS\s+(\d{2})\s+HORAS\s+UTC\b", r"AT \1:00 HOURS UTC", t)
    t = re.sub(r"\bHORAS\s+UTC\b", "HOURS UTC", t)
    t = re.sub(r"\bAL\s+MENOS\b", "AT LEAST", t)
    t = re.sub(r"\bHASTA\b", "UNTIL", t)
    t = re.sub(r"\bDESDE\b", "FROM", t)
    t = re.sub(r"\bENTRE\b", "BETWEEN", t)
    t = re.sub(r"\bMAÑANA\b", "TOMORROW", t)
    t = re.sub(r"\bHOY\b", "TODAY", t)

    # Avisos y zonas
    t = re.sub(r"\bSE\s+ESPERAN\s+VIENTOS\s+DEL?\s+([A-Z\-]+)\s+(\d+(?:\s*[OY]\s*\d+)?)\b", r"\1 \2 WINDS EXPECTED", t)
    t = re.sub(r"\bVIENTOS\s+DEL?\s+([A-Z\-]+)\s+(\d+(?:\s*[OY]\s*\d+)?)\s+EN\s+CURSO\b", r"\1 \2 WINDS IN PROGRESS", t)
    t = re.sub(r"\bEN\s+CURSO\b", "IN PROGRESS", t)
    t = re.sub(r"\bEN\s+EL\s+EXTREMO\s+([NSEW]{1,2})\b", r"IN EXTREME \1", t)
    t = re.sub(r"\bNORDESTE\s+DE\s+MENORCA\b", "NE MENORCA", t)
    t = re.sub(r"\bNOROESTE\s+DE\s+MENORCA\b", "NW MENORCA", t)
    t = re.sub(r"\bSURESTE\s+DE\s+MENORCA\b", "SE MENORCA", t)
    t = re.sub(r"\bSUROESTE\s+DE\s+MENORCA\b", "SW MENORCA", t)
    t = re.sub(r"\bEN\s+EL\s+RESTO\b", "ELSEWHERE", t)
    t = re.sub(r"\bRESTO\b", "ELSEWHERE", t)
    t = re.sub(r"\bEXCEPTO\b", "EXCEPT", t)
    t = re.sub(r"\bEN\s+EL\s+([NSEW]{1,2})\b", r"IN THE \1", t)
    t = re.sub(r"\bEN\s+([NSEW]{1,2})\b", r"IN \1", t)

    # Viento
    t = re.sub(r"\bCOMPONENTE\s+([NSEW]{1,2})\b", r"\1'LY", t)
    t = re.sub(r"\bVARIABLE\b", "VRB", t)
    t = re.sub(r"\bTEMPORALMENTE\b", "TEMPORARILY", t)
    t = re.sub(r"\bLOCALMENTE\b", "LOCALLY", t)
    t = re.sub(r"\bARRECIANDO\s+A\b", "INCREASING TO", t)
    t = re.sub(r"\bAMAINANDO\s+A\b", "DECREASING TO", t)
    t = re.sub(r"\bROLANDO\s+TEMPORALMENTE\s+A\b", "VEERING TEMPORARILY TO", t)
    t = re.sub(r"\bROLANDO\s+A\b", "VEERING TO", t)
    t = re.sub(r"\bRACHAS\b", "GUSTS", t)

    # Estado de la mar
    t = re.sub(r"\bCON\s+MAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+)\s+DE\s+([\d\-]+)\s*M\.?", r"WITH SWELL OF \2 M", t)
    t = re.sub(r"\bMAR\s+DE\s+FONDO\s+DEL?\s+([A-Z\-]+)\s+DE\s+([\d\-]+)\s*M\.?", r"SWELL FROM \1 \2 M.", t)
    t = re.sub(r"\bCON\s+[AÁ]REAS\s+DE\b", "WITH AREAS OF", t)
    t = re.sub(r"\bAUMENTANDO\s+A\b", "INCREASING TO", t)
    t = re.sub(r"\bDISMINUYENDO\s+A\b", "DECREASING TO", t)
    t = re.sub(r"\bMAREJADILLA\s+O\s+MAREJADA\b", "SMOOTH OR SLIGHT", t)
    t = re.sub(r"\bMAREJADILLA\s+A\s+MAREJADA\b", "SMOOTH TO SLIGHT", t)
    t = re.sub(r"\bMAREJADA\s+A\s+FUERTE\s+MAREJADA\b", "SLIGHT TO MODERATE", t)
    t = re.sub(r"\bMAREJADA\s+A\s+GRUESA\b", "SLIGHT TO ROUGH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\s+A\s+MUY\s+GRUESA\b", "MODERATE TO VERY ROUGH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\s+A\s+GRUESA\b", "MODERATE TO ROUGH", t)
    t = re.sub(r"\bMAREJADILLA\b", "SMOOTH", t)
    t = re.sub(r"\bFUERTE\s+MAREJADA\b", "MODERATE", t)
    t = re.sub(r"\bMUY\s+GRUESA\b", "VERY ROUGH", t)
    t = re.sub(r"\bMAREJADA\b", "SLIGHT", t)
    t = re.sub(r"\bGRUESA\b", "ROUGH", t)

    # Conjunciones
    t = re.sub(r"\s+Y\s+", " & ", t)
    t = re.sub(r"\s+O\s+", " OR ", t)
    return limpiar_texto(t)

def preparar_es_audio(txt):
    t = limpiar_texto(txt)
    t = re.sub(r"\b(?:SE\s+)?ESPERAN\s+VIENTOS\b", "se esperan vientos", t, flags=re.IGNORECASE)
    return t

def exp_en(txt):
    rumbos = {
        "NNE": "North-Northeast", "NNW": "North-Northwest",
        "ENE": "East-Northeast", "ESE": "East-Southeast",
        "SSE": "South-Southeast", "SSW": "South-Southwest",
        "WSW": "West-Southwest", "WNW": "West-Northwest",
        "NE": "Northeast", "NW": "Northwest", "SE": "Southeast", "SW": "Southwest",
        "N": "North", "S": "South", "E": "East", "W": "West",
        "VRB": "variable"
    }
    t = re.sub(r"\b([NSEW]{1,3})'LY\b", lambda m: f"{rumbos.get(m.group(1), m.group(1))}erly", txt)
    t = re.sub(r"\b([NSEW]{1,3})-([NSEW]{1,3})\b", lambda m: f"{rumbos.get(m.group(1), m.group(1))} to {rumbos.get(m.group(2), m.group(2))}", t)
    t = re.sub(r"\b(NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W|VRB)\b", lambda m: rumbos.get(m.group(1), m.group(1)), t)
    t = re.sub(r"\b(\d+)-(\d+)\s*M\b", r"\1 to \2 meters", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)\s*M\b", r"\1 meter", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)-(\d+)\b", r"\1 to \2", t)
    t = t.replace("&", "and")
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
    t = re.sub(r"\b(\d+)-(\d+)\s*M\b", r"\1 a \2 metros", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)\s*M\b", r"\1 metro", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)-(\d+)\b", r"\1 a \2", t)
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

def obtener_datos():
    root_am = parsear_xml(descargar_bytes(URLS_AEMET["altamar"]))

    av_en, av_es, av_meta = [], [], []
    am = {}
    cos = {}

    zonas_am = [("9204", "CABRERA HSA", "AM CABRERA"), ("9205", "BALEARES HSA", "AM BALEARES"), ("9206", "MENORCA HSA", "AM MENORCA")]
    for zid, nom_en, nom_es in zonas_am:
        zona_el = None
        for z in root_am.findall(".//zona"):
            if z.get("id") == zid:
                zona_el = z
                break
        if zona_el is None:
            continue

        aviso_el = zona_el.find(".//aviso")
        if aviso_el is not None and limpiar_texto(aviso_el.text):
            txt_es = limpiar_texto(aviso_el.text).upper()
            txt_en = traducir_en(txt_es)
            en_curso = "EN CURSO" in txt_es
            av_en.append(f"{nom_en}: {txt_en}")
            av_es.append(f"{nom_es}: {txt_es}")
            av_meta.append({
                "zid": zid,
                "txt_en": txt_en,
                "txt_es": txt_es,
                "en_curso": en_curso
            })

        vto_el = zona_el.find(".//viento")
        mar_el = zona_el.find(".//mar")
        vto_es = limpiar_texto(vto_el.text).upper() if vto_el is not None else ""
        mar_es = limpiar_texto(mar_el.text).upper() if mar_el is not None else ""
        am[zid] = {
            "vto_es": vto_es,
            "vto_en": traducir_en(vto_es),
            "mar_es": mar_es,
            "mar_en": traducir_en(mar_es)
        }

    try:
        root_cos = parsear_xml(descargar_bytes(URLS_AEMET["costera"], intentos=2))
        subzonas = ["8040731", "8040732", "8040740", "8040711", "8040712", "8040713", "8040714", "8040760", "8040720", "8040770", "8040780"]
        for sid in subzonas:
            sub_el = None
            for s in root_cos.findall(".//subzona"):
                if s.get("id") == sid:
                    sub_el = s
                    break
            if sub_el is None:
                continue
            vto_el = sub_el.find(".//viento")
            mar_el = sub_el.find(".//mar")
            vto_es = limpiar_texto(vto_el.text).upper() if vto_el is not None else ""
            mar_es = limpiar_texto(mar_el.text).upper() if mar_el is not None else ""
            cos[sid] = {
                "vto_es": vto_es,
                "vto_en": traducir_en(vto_es),
                "mar_es": mar_es,
                "mar_en": traducir_en(mar_es)
            }
    except Exception as e:
        print(f"XML costera no disponible ({e}), usando respaldo web AEMET...")
        cos = obtener_costera_web()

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

    if av_en or av_es:
        r = len(filas)
        filas.append([p("GALE WARNING:", True), "", p("AVISO DE TEMPORAL:", True), ""])
        spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
        gris_rows.append(r)

        r = len(filas)
        txt_av_en = "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE."
        txt_av_es = "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR."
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

        for sid, nom_en, nom_es in lista:
            r = len(filas)
            filas.append([p(nom_en, True), "", p(nom_es, True), ""])
            spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]
            gris_rows.append(r)

            d = cos.get(sid, {})
            filas.append([p("WND", True), p(d.get("vto_en", "")), p("VTO", True), p(d.get("vto_es", ""))])
            filas.append([p("SEA", True), p(d.get("mar_en", "")), p("MAR", True), p(d.get("mar_es", ""))])

    r = len(filas)
    filas.append([
        p(f"NEXT WEATHER BULLETIN WILL BE BROADCAST {prox_en}. THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE. END OF WEATHER INFORMATION.", True),
        "",
        p(f"EL PRÓXIMO BOLETÍN SE EMITIRÁ {prox_es}. AQUÍ SALVAMENTO MARÍTIMO PALMA. FIN DE LA INFORMACIÓN METEOROLÓGICA.", True),
        ""
    ])
    spans += [("SPAN", (0, r), (1, r)), ("SPAN", (2, r), (3, r))]

    col_widths = [32, 247.5, 32, 247.5]
    tabla = Table(filas, colWidths=col_widths, repeatRows=1)

    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ] + spans

    for gr in gris_rows:
        estilo.append(("BACKGROUND", (0, gr), (-1, gr), colors.Color(0.90, 0.90, 0.90)))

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

    if av_en or av_es:
        filas_data.append(("GRAY", "GALE WARNING:", "AVISO DE TEMPORAL:", 7.5))
        txt_av_en = "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE."
        txt_av_es = "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR."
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
        for sid, nom_en, nom_es in lista:
            filas_data.append(("GRAY", nom_en, nom_es, 7.5))
            d = cos.get(sid, {})
            filas_data.append(("SPLIT", ("WND", d.get("vto_en", "")), ("VTO", d.get("vto_es", "")), 7.5))
            filas_data.append(("SPLIT", ("SEA", d.get("mar_en", "")), ("MAR", d.get("mar_es", "")), 7.5))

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
            if tipo in ("HEADER", "GRAY"):
                set_cell_shading(c_left, "E6E6E6")
                set_cell_shading(c_right, "E6E6E6")

    doc.save(docx_path)
    return docx_path

async def tts_seg(texto, voz, rate="+0%"):
    tmp_mp3 = f"tmp_{abs(hash(texto + voz))}.mp3"
    comm = edge_tts.Communicate(texto, voz, rate=rate)
    await comm.save(tmp_mp3)
    seg = AudioSegment.from_mp3(tmp_mp3)
    if os.path.exists(tmp_mp3):
        os.remove(tmp_mp3)
    return seg

def exportar_wav(seg, nombre_wav):
    seg = seg.set_frame_rate(44100).set_channels(1).set_sample_width(2)
    seg.export(nombre_wav, format="wav")

async def crear_audios(prox_en, prox_es, av_meta, am, cos):
    s1 = await tts_seg("All stations, all stations, all stations. This is Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre. Weather information in following channels: vessels in Majorca and Menorca area change to channel 10, one, zero. Vessels in Ibiza and Formenterra area change to channel 11, one, one.", "en-GB-LibbyNeural", "-4%")
    s2 = await tts_seg("Llamada general, llamada general, llamada general. Aquí Salvamento Marítimo Palma, Salvamento Marítimo Palma, Salvamento Marítimo Palma. Boletín de previsión meteorológica en los siguientes canales: buques en las zonas de Mallorca y Menorca canal 10, uno, cero. Buques en las zonas de Ibiza y Formentera canal 11, uno, uno.", "es-ES-AlvaroNeural", "+0%")
    exportar_wav(s1 + AudioSegment.silent(duration=1500) + s2, "01_CH16_ANUNCIO.wav")

    zen = {"9204":"Cabraira High Sea Area","9205":"Balearic High Sea Area","9206":"Menorca High Sea Area"}
    pen = ["All stations, all stations, all stations. This is Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre, Palma Maritime Rescue Coordination Centre. Weather forecast for Balearic waters provided by the Spanish Meteorological Agency and valid for the next 24 hours."]
    for av in av_meta:
        tr = exp_en(re.sub(r"\b(\d+(?:\s+(?:OR|&)\s+\d+)?)\s+WINDS\b", r"force \1 winds", av["txt_en"])).lower()
        tr = re.sub(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lambda m: m.group(1).capitalize(), tr)
        tr = re.sub(r"\b(north|south|east|west|northeast|northwest|southeast|southwest|north-northeast|north-northwest|east-northeast|east-southeast|south-southeast|south-southwest|west-southwest|west-northwest)\b", lambda m: m.group(1).capitalize(), tr)
        tr = tr.replace(" utc", " UTC")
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
    p_en = re.sub(r'(\d{2}):00\s*HOURS\s*UTC', lambda m: f"{int(m.group(1)):02d} hours UTC", prox_en)
    p_en = re.sub(r'(\d{2}):(\d{2})\s*HOURS\s*UTC', lambda m: f"{int(m.group(1)):02d} hours {m.group(2)} UTC", p_en).lower().replace(" utc", " UTC")
    pen.append(f"Next weather bulletin will be broadcast {p_en}. This is Palma Maritime Rescue Coordination Centre. End of weather information.")
    exportar_wav(await tts_seg("\n".join(pen), "en-GB-LibbyNeural", "-4%"), "02_CH10_11_ENGLISH.wav")

    zes = {"9204":"el altamar de Cabrera","9205":"el altamar de Baleares","9206":"el altamar de Menorca"}
    pes = ["Llamada general, llamada general, llamada general. Aquí Salvamento Marítimo Palma, Salvamento Marítimo Palma, Salvamento Marítimo Palma. Boletín de previsión meteorológica para la zona de Baleares facilitado por la Aemet, y válido para las próximas 24 horas."]
    for av in av_meta:
        tr = exp_es(re.sub(r"\b(\d+(?:\s+[OUY]\s+\d+)?)\s+(EN CURSO|HASTA|DESDE)\b", r"fuerza \1 \2", av["txt_es"])).lower().replace(" utc", " UTC")
        tr = re.sub(r"\b(?:se\s+)?esperan\s+vientos\b", "se esperan vientos", tr)
        pes.append(f"Aviso de temporal en curso para {zes[av['zid']]}: {tr}." if av["en_curso"] else f"Aviso de temporal para {zes[av['zid']]}: {tr}.")
    pes.append("Zonas de altamar:")
    for zid, nom in [("9204","Altamar de Cabrera:"),("9205","Altamar de Baleares:"),("9206","Altamar de Menorca:")]:
        d = am.get(zid,{}); pes.append(f"{nom} {exp_es(d.get('vto_es',''))}, {exp_es(d.get('mar_es','')).lower()}.")
    pes.append("Aguas costeras:")
    uv, um = "", ""
    for cab, lst in [("Aguas costeras de Menorca:",[("8040731","Costa norte:"),("8040732","Costa sur:"),("8040740","Canal de Menorca:")]),("Aguas costeras de Mallorca:",[("8040711","Costa noroeste, de Dragonera a Formentor:"),("8040712","Costa noreste, de Formentor a Capdepera:"),("8040713","Costa este, de Capdepera a Salinas:"),("8040714","Costa sur, de Salinas a Dragonera:"),("8040760","Aguas costeras de Cabrera:"),("8040720","Canal de Mallorca:"),("8040770","Aguas costeras de Ibiza:"),("8040780","Aguas costeras de Formentera:")])]:
        pes.append(cab)
        for sid, nom in lst:
            d = cos.get(sid,{})
            if d.get("vto_es") != "ID": uv, um = exp_es(d.get("vto_es","")), exp_es(d.get("mar_es","")).lower()
            pes.append(f"{nom} {uv}, {um}.")
    p_es = re.sub(r'(\d{2}):00\s*HORAS\s*UTC', lambda m: f"{int(m.group(1)):02d} horas UTC", prox_es)
    p_es = re.sub(r'(\d{2}):(\d{2})\s*HORAS\s*UTC', lambda m: f"{int(m.group(1)):02d} horas {m.group(2)} UTC", p_es).lower().replace(" utc", " UTC")
    pes.append(f"El próximo boletín se emitirá {p_es}. Aquí Salvamento Marítimo Palma. Fin de la información meteorológica.")
    exportar_wav(await tts_seg("\n".join(pes), "es-ES-AlvaroNeural", "+0%"), "03_CH10_11_ESPANOL.wav")

    return ["01_CH16_ANUNCIO.wav", "02_CH10_11_ENGLISH.wav", "03_CH10_11_ESPANOL.wav"]

async def main_async():
    solo_local = "--local" in sys.argv

    f_str, m_num, cab_utc, prox_en, prox_es = determinar_turno()
    av_en, av_es, av_meta, am, cos = obtener_datos()
    pdf_path = crear_pdf(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos)
    docx_path = crear_docx(f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, am, cos)
    wav_files = await crear_audios(prox_en, prox_es, av_meta, am, cos)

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
