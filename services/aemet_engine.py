import re
import requests
import xml.etree.ElementTree as ET
import streamlit as st

BASE_URL = "https://www.aemet.es/xml/maritima/"

@st.cache_data(ttl=300, show_spinner=False)
def fetch_xml_texts(filename: str) -> list[tuple[str, str]]:
    url = f"{BASE_URL}{filename}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "iso-8859-15"
        root = ET.fromstring(r.text)
        bloques = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            if tag in ("zona", "apartado", "prediccion", "aviso"):
                nombre = elem.attrib.get("nombre") or elem.attrib.get("titulo") or tag.upper()
                texto = " ".join(" ".join(elem.itertext()).split())
                if len(texto) > 15:
                    bloques.append((nombre, texto))
        if not bloques:
            texto_completo = " ".join(" ".join(root.itertext()).split())
            bloques.append((filename, texto_completo))
        return bloques
    except Exception as e:
        return [("ERROR", f"No se pudo descargar {filename}: {e}")]

def translate_meteo_es_to_en(text: str) -> str:
    t = text.strip()
    rules = [
        (r"\bNo se esperan condiciones de aviso en ninguna zona\b", "NO WARNING CONDITIONS EXPECTED IN ANY AREA"),
        (r"\bSe esperan condiciones de aviso en:\b", "WARNING CONDITIONS EXPECTED IN:"),
        (r"\bNo hay avisos?\b", "NO WARNINGS"),
        (r"\bMar de fondo del\b", "SWELL FROM THE"),
        (r"\by del (N|NE|E|SE|S|SW|W|NW) aumentando\b", r"& \1 SWELL INCREASING"),
        (r"\baumentando a del (N|NE|E|SE|S|SW|W|NW)\b", r"INCREASING TO \1 SWELL"),
        (r"\bmar combinado del\b", "COMBINED SEA FROM THE"),
        (r"\bMitad oeste:\b", "WESTERN HALF:"),
        (r"\bMitad este:\b", "EASTERN HALF:"),
        (r"\bFuerte marejada\b", "MODERATE"),
        (r"\bMuy gruesa\b", "VERY ROUGH"),
        (r"\bGruesa\b", "ROUGH"),
        (r"\bMarejadilla\b", "SMOOTH"),
        (r"\bMarejada\b", "SLIGHT"),
        (r"\bRizada\b", "RIPPLED"),
        (r"\barreciando a\b", "INCREASING TO"),
        (r"\bamainando a\b", "DECREASING TO"),
        (r"\bdisminuyendo a\b", "DECREASING TO"),
        (r"\bdisminuyendo\b", "DECREASING"),
        (r"\baumentando a\b", "INCREASING TO"),
        (r"\brolando a\b", "VEERING TO"),
        (r"\btendiendo a\b", "BECOMING"),
        (r"\bVariable\b", "VRB"),
        (r"\bComponente (N|NE|E|SE|S|SW|W|NW)\b", r"\1'LY"),
        (r"\bAguaceros y tormentas\b", "SHOWERS & THUNDERSTORMS"),
        (r"\bAguaceros\b", "SHOWERS"),
        (r"\bLluvias?\b", "RAIN"),
        (r"\bmar adentro\b", "OFFSHORE"),
        (r"\bal principio\b", "AT FIRST"),
        (r"\bal final\b", "LATER"),
        (r"\bdesde la madrugada\b", "FROM EARLY MORNING"),
        (r"\ba partir de la madrugada\b", "FROM EARLY MORNING"),
        (r"\bdesde la noche\b", "FROM THE NIGHT"),
        (r"\bdesde la tarde\b", "FROM THE AFTERNOON"),
        (r"\bpor la tarde\b", "IN THE AFTERNOON"),
        (r"\bpor la noche\b", "IN THE NIGHT"),
        (r"\blocalmente\b", "LOCALLY"),
        (r"\bsin descartar ocasionalmente\b", "WITH OCCASIONAL"),
        (r"\bsin descartar\b", "WITH POSSIBLE"),
        (r"\bocasionalmente\b", "OCCASIONALLY"),
        (r"\ben torno a\b", "AROUND"),
        (r"\b(\d+)\s+a\s+(\d+)\b", r"\1 TO \2"),
        (r"\b(\d+)\s+[ou]\s+(\d+)\b", r"\1 OR \2"),
        (r"\by\b", "&"),
    ]
    for pattern, repl in rules:
        t = re.sub(pattern, repl, t, flags=re.IGNORECASE)
    return t.upper()

ALL_AEMET_XMLS = [
    "FQXX40MM.xml", "FQXX41MM.xml", "FQXX42MM.xml", "FQXX43MM.xml",
    "FQXX44MM.xml", "FQXX45MM.xml", "FQXX46MM.xml", "FQXX47MM.xml",
    "FQNT42MM.xml", "FQMQ42MM.xml", "WONT40MM.xml", "WOMQ40MM.xml"
]

def preload_all_aemet_xmls() -> tuple[int, int, list[str]]:
    ok_count = 0
    failed = []
    for xml_name in ALL_AEMET_XMLS:
        res = fetch_xml_texts(xml_name)
        if res and res[0][0] != "ERROR":
            ok_count += 1
        else:
            failed.append(xml_name)
    return ok_count, len(ALL_AEMET_XMLS), failed

def check_active_warnings(xml_files: list[str]) -> bool | None:
    """True: aviso activo. False: ninguno. None: no se sabe, porque falló alguna descarga."""
    fallo = False
    for xml_name in xml_files:
        bloques = fetch_xml_texts(xml_name)
        if bloques[0][0] == "ERROR":
            fallo = True
            continue
        for _, txt in bloques:
            t_low = txt.lower()
            if "no hay aviso" in t_low or "no se esperan condiciones de aviso" in t_low:
                continue
            if any(k in t_low for k in ("fuerza 7", "fuerza 8", "7 a 8", "7 u 8", "se esperan condiciones de aviso en", "vientos del", "oleaje de")):
                return True
    return None if fallo else False
