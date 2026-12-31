"""Hoja de Gijón: el formato del papel del CCS Gijón.

Un bloque en inglés y otro en español, uno detrás de otro. Cada predicción va en campos
rotulados (WIND / WEATHER / VISIBILITY / SEA STATE / SWELL FROM, y VIENTO / ESTADO DEL
TIEMPO / VISIBILIDAD / ESTADO DE LA MAR / MAR TENDIDA DEL), con los rangos con guion
(«5-6»), las alturas en MTS, sin comas ni punto final, como en la hoja de papel.

El texto de AEMET llega como un párrafo por zona: aquí se reparte en los cinco campos.

El aspecto (rejilla, bandas de color, tipografía) es el del boletín de Palma; el logo es
assets/logo_sm.png. Si falta el logo, la hoja se genera igual sin él."""
from __future__ import annotations

import html
import io
import re
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Table, TableStyle
from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from services.avisos_costeros import NIVEL_EN, NO_DISPONIBLE_EN, NO_DISPONIBLE_ES
from services.motor_palma import AVISOS_CAIDOS_ES, limpiar_texto
from services.traductor import traducir_en

# La hoja de papel no lleva comas ni punto final. Poner a False para conservarlos.
SIN_PUNTUACION = True

# Colores y tipografía del boletín de Palma (los mismos de motor_palma.py y boletin_nacional.py).
COLOR_CABECERA = "F4B084"     # naranja: cabeceras
COLOR_SUBCABECERA = "FCE4D6"  # naranja claro: títulos de predicción
COLOR_GRIS = "EDEDED"         # gris: frase de entrada de cada idioma
COLOR_AVISO = "FFF2CC"        # amarillo: avisos, huecos por rellenar y nota
FUENTE_PDF, FUENTE_PDF_NEGRITA = "Helvetica", "Helvetica-Bold"
FUENTE_DOCX = "Calibri"
LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo_sm.png"

# Marca (cuarto elemento de la fila) que usan los generadores para elegir el color.
T_PRED, T_AVISO = 0, 1               # G_TIT: título de predicción / título de aviso
L_NORMAL, L_INTRO, L_CIERRE = 0, 1, 2  # G_LINEA: texto normal / frase de entrada / frase de cierre

CAMPOS = [
    ("viento", "WIND:", "VIENTO:"),
    ("tiempo", "WEATHER:", "ESTADO DEL TIEMPO:"),
    ("visibilidad", "VISIBILITY:", "VISIBILIDAD:"),
    ("mar", "SEA STATE:", "ESTADO DE LA MAR:"),
    ("mar_tendida", "SWELL FROM:", "MAR TENDIDA DEL:"),
]

_DIR = r"[NSEW]{1,3}"
_MAR = re.compile(r"\b(?:RIZADA|MAREJADILLA|MAREJADA|FUERTE\s+MAREJADA|MUY\s+GRUESA|GRUESA|ARBOLADA|MONTAÑOSA|ENORME)S?\b")
_TIEMPO = re.compile(r"\b(?:AGUACEROS?|CHUBASCOS?|LLUVIAS?|LLOVIZNAS?|TORMENTAS?|NIEBLAS?|BRUMAS?|NEVADAS?|NIEVE|GRANIZO)\b")
_CALIDAD = r"(?:MUY\s+)?(?:BUENA|REGULAR|MALA)"
_VIS = re.compile(rf"^(?:(?:OCASIONALMENTE|LOCALMENTE|TEMPORALMENTE|A\s+BANCOS)\s+)?{_CALIDAD}\b")
_CON_VIS = re.compile(rf"^(.*?)[,\s]+CON\s+({_CALIDAD}(?:\s+(?:O|A|Y)\s+{_CALIDAD})*)$")
_VIENTO = re.compile(
    rf"^(?:COMPONENTE|VARIABLE|{_DIR}\b|ARRECIANDO|AMAINANDO|ROLANDO|TENDIENDO|A\s+{_DIR}\b|RACHAS"
    rf"|(?:LOCALMENTE|TEMPORALMENTE|OCASIONALMENTE)\s+(?:{_DIR}\b|\d))"
)


_ETIQUETA = re.compile(r"^([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ ]{2,40}?):\s*(.+)$")
AMBAS = "AMBAS ZONAS"
_PUNTOS = {"NOROESTE": "NW", "NORESTE": "NE", "SUROESTE": "SW", "SURESTE": "SE",
           "NORTE": "N", "SUR": "S", "ESTE": "E", "OESTE": "W"}


def _segmentos(texto) -> tuple[dict, list[str]]:
    """({campo: [(subzona o None, frase)]}, frases que no se supo colocar).

    AEMET parte a veces el texto de una zona en subzonas («Oeste de Lastres: …. Este de
    Lastres: …. Ambas zonas: …»). La subzona vale hasta la siguiente y cada frase va a su campo."""
    campos = {k: [] for k, _, _ in CAMPOS}
    sin_clasificar = []
    t = limpiar_texto(texto).upper()
    frases = [limpiar_texto(f) for f in t.split(".") if limpiar_texto(f)]
    etiqueta = None
    for i, f in enumerate(frases):
        if m := _ETIQUETA.match(f):
            etiqueta, f = m.group(1).strip(), m.group(2).strip()
        poner = lambda campo, txt: campos[campo].append((etiqueta, txt))
        if i == 0:
            poner("viento", f)
        elif "MAR DE FONDO" in f:
            poner("mar_tendida", f)
        elif m := _CON_VIS.match(f):
            if m.group(1):
                poner("tiempo", m.group(1))
            poner("visibilidad", m.group(2))
        elif m := re.match(r"^VISIBILIDAD\s+(.*)$", f):
            poner("visibilidad", m.group(1))
        elif _VIS.match(f):
            poner("visibilidad", f)
        elif _MAR.search(f):
            poner("mar", f)
        elif _TIEMPO.search(f):
            poner("tiempo", f)
        elif _VIENTO.match(f):
            poner("viento", f)
        else:
            poner("tiempo", f)
            sin_clasificar.append(f)
    return campos, sin_clasificar


def _grupos(entradas) -> list[tuple]:
    """[(subzona, [frases])]: las frases seguidas de una misma subzona van juntas."""
    grupos = []
    for etq, frase in entradas:
        if grupos and grupos[-1][0] == etq:
            grupos[-1][1].append(frase)
        else:
            grupos.append((etq, [frase]))
    return grupos


def _con_subzona(etq, grupos) -> bool:
    """«Ambas zonas» solo se rotula si el campo también habla de subzonas concretas."""
    return etq is not None and (etq != AMBAS or any(g[0] not in (None, AMBAS) for g in grupos))


def _subzona_en(etq: str) -> str:
    """«OESTE DE LASTRES» -> «W OF LASTRES»."""
    if etq == AMBAS:
        return "BOTH AREAS"
    if m := re.match(r"^(NOROESTE|NORESTE|SUROESTE|SURESTE|NORTE|SUR|ESTE|OESTE)\s+(?:DE|DEL)\s+(.+)$", etq):
        return f"{_PUNTOS[m.group(1)]} OF {m.group(2)}"
    if m := re.match(r"^CENTRO\s+(?:DE|DEL)\s+(.+)$", etq):
        return f"CENTRE OF {m.group(1)}"
    return traducir_en(etq)


def partir_campos(texto) -> tuple[dict, list[str]]:
    """Reparte el texto de AEMET de una zona en los cinco campos de la hoja.

    Devuelve ({campo: texto en español}, frases que no se supo colocar). Las frases sin
    clasificar van a ESTADO DEL TIEMPO, y se devuelven para que se revisen. Si el texto trae
    subzonas, cada campo las conserva delante de su frase («OESTE DE LASTRES: …»)."""
    campos, sin_clasificar = _segmentos(texto)
    salida = {}
    for clave, entradas in campos.items():
        grupos = _grupos(entradas)
        salida[clave] = " ".join(
            (f"{etq}: " if _con_subzona(etq, grupos) else "") + " ".join(frases) for etq, frases in grupos)
    return salida, sin_clasificar


def _estilo(txt: str, ingles: bool = False, sin_puntuacion: bool = SIN_PUNTUACION) -> str:
    """Estilo de la hoja de papel: «5 A 6» y «5 OR 6» pasan a «5-6», «2 M» a «2 MTS».

    sin_puntuacion=False conserva comas y puntos: los avisos son frases seguidas y sin ellos se leen mal."""
    t = txt
    if ingles:
        t = re.sub(r"\b(\d+)\s+(?:TO|OR)\s+(\d+)\b", r"\1-\2", t)
    else:
        t = re.sub(r"\b(\d+)\s+(?:A|O|U)\s+(\d+)\b", r"\1-\2", t)
        t = re.sub(r"\bCOMPONENTE\b", "COMP.", t)
        t = re.sub(r"\bFUERTE\s+MAREJADA\b", "F. MAREJADA", t)
    t = re.sub(r"\b(\d+(?:-\d+)?)\s+M\b", r"\1 MTS", t)
    if sin_puntuacion:
        t = re.sub(r"\s*,\s*", " ", t).strip().rstrip(".").strip()
    return re.sub(r"\s{2,}", " ", t)


def _corto(nombre: str) -> str:
    """«COSTA DE ASTURIAS» y «AGUAS COSTERAS DE ASTURIAS» -> «ASTURIAS»."""
    return re.sub(r"^(?:AGUAS\s+COSTERAS\s+DE\s+|COSTA\s+DE\s+)", "", nombre.strip().upper())


def _campos_zona(raw: str) -> tuple[dict, list[str]]:
    """({campo: (es_hoja, en_hoja, es_revisable, en_revisable)}, frases sin clasificar)."""
    segmentos, sin_clasificar = _segmentos(raw)
    salida = {}
    for clave, _, _ in CAMPOS:
        grupos = _grupos(segmentos[clave])
        if not grupos:
            salida[clave] = ("", "", "", "")
            continue
        es_hoja, en_hoja, es_rev, en_rev = [], [], [], []
        for etq, frases in grupos:
            es = " ".join(frases)
            en_rev_g = en = traducir_en(es)  # en_rev: la traducción tal cual, para el revisor
            if clave == "visibilidad":
                en = re.sub(r"\s*\bVISIBILITY\b", "", en).strip()
            es_h = es
            if clave == "mar_tendida":
                en = re.sub(rf"^({_DIR}(?:\s*&\s*{_DIR})?)\s+SWELL(?:\s+OF)?\s+", r"\1 ", en)
                es_h = re.sub(r"^MAR\s+DE\s+FONDO\s+(?:DEL|DE\s+LA|DE)\s+", "", es)
                es_h = re.sub(rf"^({_DIR}(?:\s+Y\s+{_DIR})?)\s+DE\s+", r"\1 ", es_h)
            rotulo = _con_subzona(etq, grupos)
            es_hoja.append((f"{etq}: " if rotulo else "") + _estilo(es_h))
            en_hoja.append((f"{_subzona_en(etq)}: " if rotulo else "") + _estilo(en, ingles=True))
            es_rev.append(es)
            en_rev.append(en_rev_g)
        # una subzona por línea en la hoja; para el revisor, todo seguido
        salida[clave] = ("\n".join(es_hoja), "\n".join(en_hoja), " ".join(es_rev), " ".join(en_rev))
    return salida, sin_clasificar


def _gap_horas(cab_utc: str, horarios: list[str]) -> int | None:
    orden = sorted(horarios)
    if cab_utc not in orden or len(orden) < 2:
        return None
    sig = orden[(orden.index(cab_utc) + 1) % len(orden)]
    (h1, m1), (h2, m2) = (map(int, cab_utc.split(":")), map(int, sig.split(":")))
    minutos = ((h2 * 60 + m2) - (h1 * 60 + m1)) % 1440
    return minutos // 60 if minutos % 60 == 0 else None


_HORAS = {6: ("SIX", "SEIS"), 8: ("EIGHT", "OCHO"), 12: ("TWELVE", "DOCE")}


def _validez(hora, fin=None, ahora=None):
    """Texto de validez de una predicción: (inglés, español), o ("", "") si no hay hora.

    hora: "HH:MM" UTC. fin: datetime con el fin exacto de la predicción (de AEMET); con él se
    dice «hoy», «mañana» o la fecha según el día de ahora. Sin fin se da por «mañana»."""
    if not hora:
        return "", ""
    dia_en, dia_es = _dia_rel(fin, ahora) if fin is not None else ("TOMORROW", "DE MAÑANA")
    return f" VALID UNTIL {dia_en} AT {hora} HOURS UTC", f" VÁLIDA HASTA LAS {hora} HORAS UTC {dia_es}"


def _dia_rel(fecha, ahora=None):
    """«hoy», «mañana» o la fecha, según el día de ahora: (inglés, español)."""
    dias = (fecha.date() - (ahora or datetime.now(timezone.utc)).date()).days
    if dias == 0:
        return "TODAY", "DE HOY"
    if dias == 1:
        return "TOMORROW", "DE MAÑANA"
    return f"{fecha:%d/%m}", f"DEL {fecha:%d/%m}"


def _filas_especiales(especiales, ahora):
    """Filas de los avisos especiales de costeras: (filas inglés, filas español, pares a revisar).

    especiales: {"avisos": [...], "errores": [...]} de avisos_costeros.avisos_especiales, o None
    (sin consultar: la caja queda en blanco para escribirla a mano). Una zona que no se pudo
    leer lleva su propia línea de «no disponible»: una caja en blanco parecería «sin avisos»."""
    en, es, pares = [], [], []
    if not especiales:
        return en, es, pares
    for a in especiales["avisos"]:
        nivel_es = a["nivel"] or "SIN NIVEL"
        nivel_en = NIVEL_EN.get(nivel_es, nivel_es)
        hasta_en, hasta_es = (t.strip() for t in _validez(f"{a['fin']:%H:%M}", a["fin"], ahora))
        if a["inicio"] > ahora:  # todavía no ha empezado: se da también el comienzo
            d_en, d_es = _dia_rel(a["inicio"], ahora)
            hasta_en = f"VALID FROM {d_en} AT {a['inicio']:%H:%M} HOURS UTC UNTIL" + hasta_en.removeprefix("VALID UNTIL")
            hasta_es = f"VÁLIDO DESDE LAS {a['inicio']:%H:%M} HORAS UTC {d_es} HASTA" + hasta_es.removeprefix("VÁLIDA HASTA")
        else:
            hasta_es = hasta_es.replace("VÁLIDA", "VÁLIDO", 1)
        texto_es = a["texto"].upper()
        texto_en = traducir_en(texto_es)
        en.append(("G_AVISO", f"{nivel_en} WARNING FOR {a['zona_en']} {hasta_en}: {_estilo(texto_en, ingles=True, sin_puntuacion=False)}", "", 0))
        es.append(("G_AVISO", "", f"AVISO {nivel_es} PARA EL {a['zona_es']} {hasta_es}: {_estilo(texto_es, sin_puntuacion=False)}", 0))
        pares.append(("G_PAR", texto_es, texto_en, 0))
    for z in especiales["errores"]:
        en.append(("G_AVISO", f"{NO_DISPONIBLE_EN} FOR {z['en']} – CHECK WITH AEMET.", "", 0))
        es.append(("G_AVISO", "", f"{NO_DISPONIBLE_ES} PARA {z['es']} – CONSULTAR AEMET.", 0))
        pares.append(("G_DIAG", f"{z['es']}: {z.get('motivo', 'sin detalle')}", "", 0))  # solo para la pantalla
    return en, es, pares


def _tendencia_zona(texto, filtros, nombres_costa) -> str:
    """Tendencia de los avisos (<tendencia><texto> de AEMET) reducida a las zonas del CCS.

    AEMET la da para varias zonas a la vez («Se esperan condiciones de aviso en: Aguas costeras
    de Asturias, … de Bizkaia, …»); aquí solo cuentan las que casan con filtros (Asturias)."""
    if not texto:
        return ""
    t = limpiar_texto(texto).upper().rstrip(".").strip()
    m = re.match(r"^SE ESPERAN CONDICIONES DE AVISO EN:\s*(.+)$", t)
    if not m:
        return _estilo(t)  # otra fórmula de AEMET («NO SE ESPERAN … EN NINGUNA ZONA»): tal cual
    zonas = [z.strip() for z in re.split(r",|\sY\s", m.group(1)) if z.strip()]
    propias = [z for z in zonas if any(f.upper() in z for f in filtros)]
    if propias:
        return "SE ESPERAN CONDICIONES DE AVISO EN: " + " Y ".join(propias)
    zona = f"AGUAS COSTERAS DE {nombres_costa[0]}" if nombres_costa else "LA ZONA"
    return f"NO SE ESPERAN CONDICIONES DE AVISO EN {zona}"


def construir_hoja_gijon(ccs_info, horarios_activos, tarifa, f_str, m_num, cab_utc, prox_en, prox_es,
                         av_en, av_es, zonas_am, am, bloques_cos, cos, fin_altamar=None, ahora_utc=None,
                         fin_costeros=None, tendencia_costeros=None, avisos_especiales=None):
    """Filas de la hoja de Gijón, en el orden del papel. Mismo contrato que construir_boletin.

    fin_altamar, fin_costeros: datetime (UTC) con el fin de la predicción según el XML de AEMET.
    Alta mar: se usa la hora del XML; si falta, validez_altamar_utc. Costeras: si la configuración
    trae validez_costeros_utc (la hoja de Gijón dice 19:00 UTC), esa es la hora y del XML solo se
    toma el día (hoy/mañana); sin ella, la hora del XML. Sin nada de eso, el título va sin hora. tendencia_costeros: texto de <tendencia> del XML costero (se reduce a
    las zonas del CCS); sin él, queda la caja en blanco para escribirla a mano.
    avisos_especiales: {"avisos", "errores"} de avisos_costeros (Meteoalerta); rellena las cajas
    del aviso especial de costeras. Sin él, o sin avisos vigentes, quedan en blanco."""
    ciudad = ccs_info["nombre"].upper().replace("CCS ", "").strip()
    canal = re.sub(r"\D", "", ccs_info["vhf"]) or "10"
    fecha = f"{f_str[4:6]}/{f_str[2:4]}/20{f_str[0:2]}"
    hora_cos = ccs_info.get("validez_costeros_utc")                    # hora fija de la hoja de papel (p. ej. 19:00 UTC)
    if hora_cos and fin_costeros:                                      # el día sale del XML; la hora, de la hoja
        fin_costeros = fin_costeros.replace(hour=int(hora_cos[:2]), minute=int(hora_cos[3:5]))
    v_cos = _validez(fin_costeros.strftime("%H:%M") if fin_costeros else hora_cos, fin_costeros, ahora_utc)
    v_am = _validez(fin_altamar.strftime("%H:%M") if fin_altamar else ccs_info.get("validez_altamar_utc"),
                    fin_altamar, ahora_utc)

    gap = _gap_horas(cab_utc, horarios_activos)
    if gap in _HORAS:
        cierre_en = f"NEXT WEATHER BULLETIN WILL BE IN {_HORAS[gap][0]} HOURS / THIS IS MRCC {ciudad} / OUT"
        cierre_es = f"EL PRÓXIMO BOLETÍN SE EMITIRÁ EN {_HORAS[gap][1]} HORAS / AQUÍ SALVAMENTO MARÍTIMO {ciudad} / FIN DE LA INFORMACIÓN"
    else:
        cierre_en = f"NEXT WEATHER BULLETIN WILL BE BROADCAST {prox_en} / THIS IS MRCC {ciudad} / OUT"
        cierre_es = f"EL PRÓXIMO BOLETÍN SE EMITIRÁ {prox_es} / AQUÍ SALVAMENTO MARÍTIMO {ciudad} / FIN DE LA INFORMACIÓN"

    llamada = "\n".join([
        "ALL SHIPS ALL SHIPS ALL SHIPS",
        f"THIS IS MRCC {ciudad} - MRCC {ciudad} - MRCC {ciudad}",
        f"FOR WEATHER INFORMATION BROADCAST SWITCH TO CHANNEL {canal}",
        "LLAMADA GENERAL LLAMADA GENERAL LLAMADA GENERAL",
        f"AQUÍ S. MARÍTIMO {ciudad} - S. MARÍTIMO {ciudad} - S. MARÍTIMO {ciudad}",
        f"BOLETÍN DE INFORMACIÓN METEOROLÓGICA EN CANAL {canal}",
    ])

    # Zonas con texto: (nombre, validez, campos)
    sin_clasificar = []
    secciones_am = []
    for zid, _, nom_es in zonas_am:
        campos, dudosas = _campos_zona(am[zid]["raw"])
        sin_clasificar += dudosas
        secciones_am.append((nom_es.removeprefix("AM ").removesuffix(":"), campos))
    secciones_cos = []
    for _, _, lista in bloques_cos:
        for sid, _, nom_es in lista:
            campos, dudosas = _campos_zona(cos[sid]["raw"])
            sin_clasificar += dudosas
            secciones_cos.append((_corto(nom_es), campos))
    nombres_costa = [n for n, _ in secciones_cos] or [_corto(f) for f in ccs_info.get("filtro_ac", [])[:1]]
    nombres_am = [n for n, _ in secciones_am] or [f.upper() for f in ccs_info.get("filtro_am", [])[:1]]
    quiere_am = "Tarifa 2" in tarifa
    ahora = (ahora_utc or datetime.now(timezone.utc)).replace(tzinfo=None)
    esp_en, esp_es, esp_pares = _filas_especiales(avisos_especiales, ahora)
    hueco = [("G_VACIA", "", "", 0), ("G_VACIA", "", "", 0)]  # el papel deja sitio para escribir

    def bloque(idioma, secciones, titulo, no_disp, nombres_sin_datos):
        """Filas de las predicciones de un idioma. idioma: 0 inglés, 1 español.
        Sin datos, el aviso de «no disponible» lleva su propio título para que no parezca
        parte del bloque anterior (avisos especiales)."""
        filas = []
        if not secciones:
            for n in nombres_sin_datos:
                filas += [("G_TIT", titulo(n)[idioma], "", 0), ("G_LINEA", no_disp[idioma], "", 0), ("G_VACIA", "", "", 0)]
            return filas
        for nombre, campos in secciones:
            filas.append(("G_TIT", titulo(nombre)[idioma], "", 0))
            for clave, rot_en, rot_es in CAMPOS:
                es_hoja, en_hoja, _, _ = campos[clave]
                filas.append(("G_CAMPO", (rot_en, rot_es)[idioma], (en_hoja, es_hoja)[idioma], 0))
            filas.append(("G_VACIA", "", "", 0))
        return filas

    t_am = lambda n: (f"WEATHER FORECAST FOR {n}{v_am[0]}", f"PREDICCIÓN METEOROLÓGICA PARA EL {n}{v_am[1]}")
    t_cos = lambda n: (f"WEATHER FORECAST FOR {n} COASTAL WATERS{v_cos[0]}", f"PREDICCIÓN PARA AGUAS COSTERAS DE {n}{v_cos[1]}")
    nd_am = ("HIGH SEA FORECAST NOT AVAILABLE – CHECK WITH AEMET.", "PREDICCIÓN DE ALTA MAR NO DISPONIBLE – CONSULTAR AEMET.")
    nd_cos = ("COASTAL WATERS FORECAST NOT AVAILABLE – CHECK WITH AEMET.", "PREDICCIÓN COSTERA NO DISPONIBLE – CONSULTAR AEMET.")

    filas = [("G_CAB", {"fecha": fecha, "ciudad": ciudad}, llamada, 0), ("G_REGLA", "", "", 0)]
    # --- Inglés ---
    filas += [
        ("G_LINEA", f"ALL SHIPS THIS IS MRCC {ciudad} FOR WEATHER INFORMATION BROADCAST", "", L_INTRO),
        ("G_VACIA", "", "", 0),
        ("G_TIT", "GALE WARNING:", "", T_AVISO),
        ("G_AVISO", "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE (WARNINGS: NIL).", "", 0),
        ("G_VACIA", "", "", 0),
    ]
    for n in nombres_costa:
        filas += [("G_TIT", f"SPECIAL WARNING FOR {n} COASTAL WATERS:", "", T_AVISO), *(esp_en or hueco)]
    if quiere_am:
        filas += bloque(0, secciones_am, t_am, nd_am, nombres_am)
    filas += bloque(0, secciones_cos, t_cos, nd_cos, nombres_costa)
    filas += [("G_LINEA", cierre_en, "", L_CIERRE), ("G_REGLA", "", "", 0)]
    # --- Español ---
    filas += [
        ("G_LINEA", f"LLAMADA GENERAL / AQUÍ SALVAMENTO MARÍTIMO {ciudad} / BOLETÍN DE INFORMACIÓN METEOROLÓGICA.", "", L_INTRO),
        ("G_VACIA", "", "", 0),
        ("G_TIT", "AVISO DE TEMPORAL:", "", T_AVISO),
        ("G_AVISO", "", "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL).", 0),
        ("G_VACIA", "", "", 0),
    ]
    for n in nombres_costa:
        filas += [("G_TIT", f"FENÓMENOS ADVERSOS PARA LAS AGUAS COSTERAS DE {n}:", "", T_AVISO), *(esp_es or hueco)]
    if quiere_am:
        filas += bloque(1, secciones_am, t_am, nd_am, nombres_am)
    filas += bloque(1, secciones_cos, t_cos, nd_cos, nombres_costa)
    tendencia = _tendencia_zona(tendencia_costeros, ccs_info.get("filtro_ac", []), nombres_costa)
    filas += [
        ("G_TIT", "TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS", "", T_AVISO),
        *([("G_LINEA", tendencia, "", L_CIERRE), ("G_VACIA", "", "", 0)] if tendencia
          else [("G_VACIA", "", "", 0), ("G_VACIA", "", "", 0)]),
        ("G_LINEA", cierre_es, "", L_CIERRE),
        ("G_VACIA", "", "", 0),
        ("G_NOTA", f"(NOTA: La emisión VHF de la información meteorológica será a: {' y '.join(h + ' UTC' for h in sorted(horarios_activos))})", "", 0),
    ]
    # --- Pares (español, inglés) para revisar la traducción; no se imprimen ---
    for _, campos in secciones_am + secciones_cos:
        for clave, _, _ in CAMPOS:
            _, _, es_rev, en_rev = campos[clave]
            if es_rev:
                filas.append(("G_PAR", es_rev, en_rev, 0))
    for e, i in zip(av_es, av_en):
        if e != AVISOS_CAIDOS_ES:
            filas.append(("G_PAR", e.split(": ", 1)[-1], i.split(": ", 1)[-1], 0))
    filas += esp_pares
    for frase in sin_clasificar:
        filas.append(("G_PAR", frase, "", 0))
    return filas, f_str, m_num


# ---------------------------------------------------------------- Impresión

def _lineas(filas):
    """Las filas que se imprimen (sin los pares de revisión)."""
    return [f for f in filas if f[0] not in ("G_PAR", "G_DIAG")]


def _filas_palma(filas_data):
    """Traduce las filas de la hoja de Gijón a filas con el aspecto del boletín de Palma.

    Devuelve tuplas de cuatro tipos, que comparten el PDF y el Word:
      ("cab", {"fecha", "ciudad"})           cabecera naranja de tres celdas
      ("span", texto, fondo, negrita)        fila de ancho completo (fondo = hex o None)
      ("campo", rótulo, valor)               rótulo en negrita y valor
      ("hueco",)                             caja amarilla en blanco para rellenar a mano
    El contenido y el orden son los de Gijón; las líneas separadoras y los espacios
    en blanco no se imprimen: las bandas de color separan los bloques.
    """
    filas = _lineas(filas_data)
    salida = []
    for i, (tipo, a, b, marca) in enumerate(filas):
        if tipo == "G_CAB":
            salida += [("cab", a), ("span", b, None, False)]
        elif tipo == "G_TIT":
            salida.append(("span", a, COLOR_CABECERA if marca == T_AVISO else COLOR_SUBCABECERA, True))
            vacias = 0
            for sig in filas[i + 1:]:
                if sig[0] != "G_VACIA":
                    break
                vacias += 1
            if vacias >= 2:  # el papel deja sitio para escribir: aquí, una caja amarilla
                salida.append(("hueco",))
        elif tipo == "G_AVISO":
            salida.append(("span", a or b, COLOR_AVISO, False))
        elif tipo == "G_CAMPO":
            salida.append(("campo", a, b))
        elif tipo == "G_NOTA":
            salida.append(("span", a, COLOR_AVISO, True))
        elif tipo == "G_LINEA":
            if marca == L_INTRO:
                salida.append(("span", a, COLOR_GRIS, True))
            else:
                salida.append(("span", a, None, marca == L_CIERRE))
    return salida


# La hoja cabe en un A4 con la letra normal; si lleva más texto (avisos especiales, subzonas) se
# reduce la letra por pasos hasta que quepa. Escala 1.0 = tipografía de Palma.
ESCALAS = (1.0, 0.94, 0.88, 0.82, 0.76)


def generar_pdf_gijon_bytes(filas_data, f_str, m_num) -> tuple[bytes, str]:
    for esc in ESCALAS:
        pdf, paginas = _pdf_gijon(filas_data, esc)
        if paginas == 1:
            break
    return pdf, f"BOLETIN_CCS_GIJON_{f_str}_{m_num}.pdf"


def _pdf_gijon(filas_data, k) -> tuple[bytes, int]:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=18, bottomMargin=18)
    base = getSampleStyleSheet()["Normal"]
    st_norm = ParagraphStyle("g_norm", parent=base, fontName=FUENTE_PDF, fontSize=8.3 * k, leading=10.2 * k, textColor=colors.black)
    st_bold = ParagraphStyle("g_bold", parent=st_norm, fontName=FUENTE_PDF_NEGRITA)
    st_head = ParagraphStyle("g_head", parent=st_bold, fontSize=9.2 * k, leading=11.4 * k)
    st_head_c = ParagraphStyle("g_head_c", parent=st_head, alignment=TA_CENTER)
    esc = lambda t: html.escape(t).replace("\n", "<br/>")
    hexc = lambda h: colors.HexColor("#" + h)

    filas_pdf, alturas = [], []
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5 * k),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 * k),
    ]
    for r, fila in enumerate(_filas_palma(filas_data)):
        alturas.append(None)
        if fila[0] == "cab":
            c = fila[1]
            logo = Image(str(LOGO), width=34, height=34, mask="auto") if LOGO.exists() else ""
            filas_pdf.append([
                logo,
                Paragraph(f"CCS {esc(c['ciudad'])}<br/>SOCIEDAD DE SALVAMENTO Y SEGURIDAD MARÍTIMA", st_head_c),
                Paragraph(f"FECHA: {c['fecha']}<br/>SALIDA Nº", st_head),
            ])
            estilo += [("BACKGROUND", (0, r), (-1, r), hexc(COLOR_CABECERA)), ("ALIGN", (0, r), (0, r), "CENTER")]
        elif fila[0] == "span":
            _, texto, fondo, negrita = fila
            filas_pdf.append([Paragraph(esc(texto), st_head if fondo == COLOR_CABECERA else (st_bold if negrita else st_norm)), "", ""])
            estilo.append(("SPAN", (0, r), (-1, r)))
            if fondo:
                estilo.append(("BACKGROUND", (0, r), (-1, r), hexc(fondo)))
        elif fila[0] == "campo":
            filas_pdf.append([Paragraph(esc(fila[1]), st_bold), Paragraph(esc(fila[2]), st_norm), ""])
            estilo.append(("SPAN", (1, r), (2, r)))
        else:  # hueco
            filas_pdf.append(["", "", ""])
            alturas[-1] = 20 * k
            estilo += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), hexc(COLOR_AVISO))]
    tabla = Table(filas_pdf, colWidths=[112, 274, 153], rowHeights=alturas)
    tabla.setStyle(TableStyle(estilo))
    doc.build([tabla])
    return buffer.getvalue(), doc.page


def _escala_docx(filas) -> float:
    """Mayor escala de letra con la que la hoja cabe en un A4 en Word.

    Word no dice cuántas páginas saldrán, así que se estima: las líneas de cada fila según el
    ancho de su columna (Helvetica x 0,9 se parece a Calibri) y su altura de línea. Calibrado
    con LibreOffice sobre la hoja con avisos especiales; se deja un margen por si Word
    reparte el texto algo distinto."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    util = 29.7 * 28.35 - 2 * 0.6 * 28.35 - 6   # alto útil de la página en puntos, con margen
    anchos = {"span": 18.2 * 28.35 - 10, "campo0": 3.4 * 28.35 - 10, "campo1": 14.8 * 28.35 - 10}

    def lineas(texto, ancho, tam, negrita=False):
        fuente = "Helvetica-Bold" if negrita else "Helvetica"
        return sum(max(1, -(-int(stringWidth(l, fuente, tam) * 0.9) // int(ancho))) for l in texto.split("\n"))

    for esc in ESCALAS:
        total = 0.0
        for fila in filas:
            if fila[0] == "cab":
                total += 40
            elif fila[0] == "span":
                tam = (9.5 if fila[2] == COLOR_CABECERA else 8.5) * esc
                total += lineas(fila[1], anchos["span"], tam, fila[3]) * tam * 1.28 + 2.6
            elif fila[0] == "campo":
                tam = 8.5 * esc
                n = max(lineas(fila[1], anchos["campo0"], tam, True), lineas(fila[2], anchos["campo1"], tam))
                total += n * tam * 1.28 + 2.6
            else:
                total += 19.8
        if total <= util:
            return esc
    return ESCALAS[-1]


def _docx_celda(celda, texto="", negrita=False, tam=8.5, fondo=None, centrado=False, logo=False, esc=1.0):
    """Celda de la tabla con la tipografía de Palma (Calibri), márgenes y color de fondo."""
    celda.text = ""
    p = celda.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    if centrado or logo:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if logo:
        if LOGO.exists():
            p.add_run().add_picture(str(LOGO), width=Cm(1.25))
    elif texto:
        r = p.add_run(texto)
        r.font.name = FUENTE_DOCX
        r.font.size = Pt(round(tam * esc * 2) / 2)  # Word solo admite medios puntos
        r.bold = negrita
        r.font.color.rgb = RGBColor(0, 0, 0)
    tcPr = celda._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for lado, val in (("top", round(20 * esc)), ("bottom", round(20 * esc)), ("left", 100), ("right", 100)):
        nodo = OxmlElement(f"w:{lado}")
        nodo.set(qn("w:w"), str(val))
        nodo.set(qn("w:type"), "dxa")
        mar.append(nodo)
    tcPr.append(mar)
    if fondo:
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fondo)
        tcPr.append(shd)
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    tcPr.append(va)


def generar_docx_gijon_bytes(filas_data, f_str, m_num) -> tuple[bytes, str]:
    doc = Document()
    for sec in doc.sections:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)  # A4 (la plantilla trae Letter)
        sec.top_margin = sec.bottom_margin = Cm(0.6)
        sec.left_margin = sec.right_margin = Cm(1.4)
    filas = _filas_palma(filas_data)
    esc = _escala_docx(filas)
    tabla = doc.add_table(rows=len(filas), cols=3)
    tabla.style = "Table Grid"
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla.autofit = False  # sin esto Word y LibreOffice reparten tres columnas iguales
    anchos = (Cm(3.4), Cm(9.4), Cm(5.4))
    for col, w in zip(tabla.columns, anchos):
        col.width = w
    for r, fila in enumerate(filas):
        row = tabla.rows[r]
        for c, w in zip(row.cells, anchos):
            c.width = w
        if fila[0] == "cab":
            c = fila[1]
            _docx_celda(row.cells[0], fondo=COLOR_CABECERA, logo=True)
            _docx_celda(row.cells[1], f"CCS {c['ciudad']}\nSOCIEDAD DE SALVAMENTO Y SEGURIDAD MARÍTIMA",
                        negrita=True, tam=10, fondo=COLOR_CABECERA, centrado=True, esc=esc)
            _docx_celda(row.cells[2], f"FECHA: {c['fecha']}\nSALIDA Nº", negrita=True, tam=10, fondo=COLOR_CABECERA, esc=esc)
        elif fila[0] == "span":
            _, texto, fondo, negrita = fila
            _docx_celda(row.cells[0].merge(row.cells[2]), texto, negrita=negrita,
                        tam=9.5 if fondo == COLOR_CABECERA else 8.5, fondo=fondo, esc=esc)
        elif fila[0] == "campo":
            _docx_celda(row.cells[0], fila[1], negrita=True, esc=esc)
            _docx_celda(row.cells[1].merge(row.cells[2]), fila[2], esc=esc)
        else:  # hueco
            _docx_celda(row.cells[0].merge(row.cells[2]), fondo=COLOR_AVISO)
            row.height = Cm(0.7)
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue(), f"BOLETIN_CCS_GIJON_{f_str}_{m_num}.docx"
