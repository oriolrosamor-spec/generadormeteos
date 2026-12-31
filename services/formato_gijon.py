"""Hoja de Gijón: el formato del papel del CCS Gijón.

Un bloque en inglés y otro en español, uno detrás de otro. Cada predicción va en campos
rotulados (WIND / WEATHER / VISIBILITY / SEA STATE / SWELL FROM, y VIENTO / ESTADO DEL
TIEMPO / VISIBILIDAD / ESTADO DE LA MAR / MAR TENDIDA DEL), con los rangos con guion
(«5-6»), las alturas en MTS, sin comas ni punto final, como en la hoja de papel.

El texto de AEMET llega como un párrafo por zona: aquí se reparte en los cinco campos."""
import html
import io
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import Cm, Pt

from services.motor_palma import AVISOS_CAIDOS_ES, limpiar_texto
from services.traductor import traducir_en

# La hoja de papel no lleva comas ni punto final. Poner a False para conservarlos.
SIN_PUNTUACION = True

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


def partir_campos(texto) -> tuple[dict, list[str]]:
    """Reparte el texto de AEMET de una zona en los cinco campos de la hoja.

    Devuelve ({campo: texto en español}, frases que no se supo colocar). Las frases sin
    clasificar van a ESTADO DEL TIEMPO, y se devuelven para que se revisen."""
    campos = {k: [] for k, _, _ in CAMPOS}
    sin_clasificar = []
    t = limpiar_texto(texto).upper()
    frases = [limpiar_texto(f) for f in t.split(".") if limpiar_texto(f)]
    for i, f in enumerate(frases):
        if i == 0:
            campos["viento"].append(f)
        elif "MAR DE FONDO" in f:
            campos["mar_tendida"].append(f)
        elif m := _CON_VIS.match(f):
            if m.group(1):
                campos["tiempo"].append(m.group(1))
            campos["visibilidad"].append(m.group(2))
        elif m := re.match(r"^VISIBILIDAD\s+(.*)$", f):
            campos["visibilidad"].append(m.group(1))
        elif _VIS.match(f):
            campos["visibilidad"].append(f)
        elif _MAR.search(f):
            campos["mar"].append(f)
        elif _TIEMPO.search(f):
            campos["tiempo"].append(f)
        elif _VIENTO.match(f):
            campos["viento"].append(f)
        else:
            campos["tiempo"].append(f)
            sin_clasificar.append(f)
    return {k: " ".join(v) for k, v in campos.items()}, sin_clasificar


def _estilo(txt: str, ingles: bool = False) -> str:
    """Estilo de la hoja de papel: «5 A 6» y «5 OR 6» pasan a «5-6», «2 M» a «2 MTS»."""
    t = txt
    if ingles:
        t = re.sub(r"\b(\d+)\s+(?:TO|OR)\s+(\d+)\b", r"\1-\2", t)
    else:
        t = re.sub(r"\b(\d+)\s+(?:A|O|U)\s+(\d+)\b", r"\1-\2", t)
        t = re.sub(r"\bCOMPONENTE\b", "COMP.", t)
        t = re.sub(r"\bFUERTE\s+MAREJADA\b", "F. MAREJADA", t)
    t = re.sub(r"\b(\d+(?:-\d+)?)\s+M\b", r"\1 MTS", t)
    if SIN_PUNTUACION:
        t = re.sub(r"\s*,\s*", " ", t).strip().rstrip(".").strip()
    return re.sub(r"\s{2,}", " ", t)


def _corto(nombre: str) -> str:
    """«COSTA DE ASTURIAS» y «AGUAS COSTERAS DE ASTURIAS» -> «ASTURIAS»."""
    return re.sub(r"^(?:AGUAS\s+COSTERAS\s+DE\s+|COSTA\s+DE\s+)", "", nombre.strip().upper())


def _campos_zona(raw: str) -> tuple[dict, list[str]]:
    """({campo: (es_hoja, en_hoja, es_revisable, en_revisable)}, frases sin clasificar)."""
    es_campos, sin_clasificar = partir_campos(raw)
    salida = {}
    for clave, _, _ in CAMPOS:
        es = es_campos[clave]
        if not es:
            salida[clave] = ("", "", "", "")
            continue
        en_rev = en = traducir_en(es)  # en_rev: la traducción tal cual, para que la revise el revisor
        if clave == "visibilidad":
            en = re.sub(r"\s*\bVISIBILITY\b", "", en).strip()
        es_hoja = es
        if clave == "mar_tendida":
            en = re.sub(rf"^({_DIR}(?:\s*&\s*{_DIR})?)\s+SWELL(?:\s+OF)?\s+", r"\1 ", en)
            es_hoja = re.sub(r"^MAR\s+DE\s+FONDO\s+(?:DEL|DE\s+LA|DE)\s+", "", es)
            es_hoja = re.sub(rf"^({_DIR}(?:\s+Y\s+{_DIR})?)\s+DE\s+", r"\1 ", es_hoja)
        salida[clave] = (_estilo(es_hoja), _estilo(en, ingles=True), es, en_rev)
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


def construir_hoja_gijon(ccs_info, horarios_activos, tarifa, f_str, m_num, cab_utc, prox_en, prox_es,
                         av_en, av_es, zonas_am, am, bloques_cos, cos):
    """Filas de la hoja de Gijón, en el orden del papel. Mismo contrato que construir_boletin."""
    ciudad = ccs_info["nombre"].upper().replace("CCS ", "").strip()
    canal = re.sub(r"\D", "", ccs_info["vhf"]) or "10"
    fecha = f"{f_str[4:6]}/{f_str[2:4]}/20{f_str[0:2]}"
    val_costa = ccs_info.get("validez_costeros_utc")
    val_am = ccs_info.get("validez_altamar_utc")
    en_val = lambda h: f" VALID UNTIL TOMORROW AT {h} HOURS UTC" if h else ""
    es_val = lambda h: f" VÁLIDA HASTA LAS {h} HORAS UTC DE MAÑANA" if h else ""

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

    t_am = lambda n: (f"WEATHER FORECAST FOR {n}{en_val(val_am)}", f"PREDICCIÓN METEOROLÓGICA PARA EL {n}{es_val(val_am)}")
    t_cos = lambda n: (f"WEATHER FORECAST FOR {n} COASTAL WATERS{en_val(val_costa)}", f"PREDICCIÓN PARA AGUAS COSTERAS DE {n}{es_val(val_costa)}")
    nd_am = ("HIGH SEA FORECAST NOT AVAILABLE – CHECK WITH AEMET.", "PREDICCIÓN DE ALTA MAR NO DISPONIBLE – CONSULTAR AEMET.")
    nd_cos = ("COASTAL WATERS FORECAST NOT AVAILABLE – CHECK WITH AEMET.", "PREDICCIÓN COSTERA NO DISPONIBLE – CONSULTAR AEMET.")

    filas = [("G_CAB", {"fecha": fecha, "ciudad": ciudad}, llamada, 0), ("G_REGLA", "", "", 0)]
    # --- Inglés ---
    filas += [
        ("G_LINEA", f"ALL SHIPS THIS IS MRCC {ciudad} FOR WEATHER INFORMATION BROADCAST", "", 0),
        ("G_VACIA", "", "", 0),
        ("G_TIT", "GALE WARNING:", "", 0),
        ("G_AVISO", "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE (WARNINGS: NIL).", "", 0),
        ("G_VACIA", "", "", 0),
    ]
    for n in nombres_costa:
        filas += [("G_TIT", f"SPECIAL WARNING FOR {n} COASTAL WATERS:", "", 0), ("G_VACIA", "", "", 0), ("G_VACIA", "", "", 0)]
    if quiere_am:
        filas += bloque(0, secciones_am, t_am, nd_am, nombres_am)
    filas += bloque(0, secciones_cos, t_cos, nd_cos, nombres_costa)
    filas += [("G_LINEA", cierre_en, "", 0), ("G_REGLA", "", "", 0)]
    # --- Español ---
    filas += [
        ("G_LINEA", f"LLAMADA GENERAL / AQUÍ SALVAMENTO MARÍTIMO {ciudad} / BOLETÍN DE INFORMACIÓN METEOROLÓGICA.", "", 0),
        ("G_VACIA", "", "", 0),
        ("G_TIT", "AVISO DE TEMPORAL:", "", 0),
        ("G_AVISO", "", "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL).", 0),
        ("G_VACIA", "", "", 0),
    ]
    for n in nombres_costa:
        filas += [("G_TIT", f"FENÓMENOS ADVERSOS PARA LAS AGUAS COSTERAS DE {n}:", "", 0), ("G_VACIA", "", "", 0), ("G_VACIA", "", "", 0)]
    if quiere_am:
        filas += bloque(1, secciones_am, t_am, nd_am, nombres_am)
    filas += bloque(1, secciones_cos, t_cos, nd_cos, nombres_costa)
    filas += [
        ("G_TIT", "TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS", "", 0),
        ("G_VACIA", "", "", 0),
        ("G_VACIA", "", "", 0),
        ("G_LINEA", cierre_es, "", 0),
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
    for frase in sin_clasificar:
        filas.append(("G_PAR", frase, "", 0))
    return filas, f_str, m_num


# ---------------------------------------------------------------- Impresión

def _lineas(filas):
    """Las filas que se imprimen (sin los pares de revisión)."""
    return [f for f in filas if f[0] != "G_PAR"]


def generar_pdf_gijon_bytes(filas_data, f_str, m_num) -> tuple[bytes, str]:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=30, bottomMargin=30)
    base = getSampleStyleSheet()["Normal"]
    st = ParagraphStyle("g", parent=base, fontName="Helvetica", fontSize=9.5, leading=12.5, alignment=TA_LEFT)
    st_tit = ParagraphStyle("gt", parent=st, fontName="Helvetica-Bold")
    st_cab = ParagraphStyle("gc", parent=st, fontSize=8.2, leading=10.4)
    st_peq = ParagraphStyle("gp", parent=st, fontSize=6.6, leading=8.2, textColor=colors.HexColor("#555555"))
    st_nota = ParagraphStyle("gn", parent=st, fontName="Helvetica-Bold", backColor=colors.yellow, borderPadding=2)
    esc = lambda s: html.escape(s).replace("\n", "<br/>")

    elementos = []
    for tipo, a, b, _ in _lineas(filas_data):
        if tipo == "G_CAB":
            izq = Paragraph(f"FECHA: {a['fecha']}", st)
            centro = Paragraph(esc(b), st_cab)
            der = [Paragraph(f"C.R.C.S. {esc(a['ciudad'])}", st_peq),
                   Paragraph("Sociedad de Salvamento y Seguridad Marítima", st_peq),
                   Spacer(1, 4), Paragraph(f"<b>{a['fecha']}</b>", st), Spacer(1, 6), Paragraph("SALIDA Nº", st_peq)]
            t = Table([[izq, centro, der]], colWidths=[100, 290, 133])
            t.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 0.8, colors.black), ("BOX", (1, 0), (1, 0), 0.8, colors.black),
                                   ("BOX", (2, 0), (2, 0), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            elementos += [t, Spacer(1, 14)]
        elif tipo == "G_REGLA":
            elementos += [Spacer(1, 4), HRFlowable(width="100%", thickness=0.6, color=colors.black), Spacer(1, 6)]
        elif tipo == "G_VACIA":
            elementos.append(Spacer(1, 7))
        elif tipo == "G_TIT":
            elementos.append(Paragraph(f"<u>{esc(a)}</u>", st_tit))
        elif tipo == "G_AVISO":
            elementos.append(Paragraph(esc(a or b), st_tit))
        elif tipo == "G_CAMPO":
            elementos.append(Paragraph(f"{esc(a)} {esc(b)}".rstrip(), st))
        elif tipo == "G_NOTA":
            elementos.append(Paragraph(esc(a), st_nota))
        else:
            elementos.append(Paragraph(esc(a), st))
    doc.build(elementos)
    return buffer.getvalue(), f"BOLETIN_CCS_GIJON_{f_str}_{m_num}.pdf"


def _parrafo(doc, texto="", negrita=False, subrayado=False, tam=10.0, amarillo=False, despues=0):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(despues)
    p.paragraph_format.line_spacing = 1.0
    if texto:
        r = p.add_run(texto)
        r.font.name = "Arial"
        r.font.size = Pt(tam)
        r.bold = negrita
        r.underline = subrayado
        if amarillo:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return p


def _celda(celda, lineas, tam=8.5, negrita=False):
    celda.text = ""
    p = celda.paragraphs[0]
    for i, linea in enumerate(lineas):
        if i:
            p = celda.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(linea)
        r.font.name = "Arial"
        r.font.size = Pt(tam)
        r.bold = negrita


def generar_docx_gijon_bytes(filas_data, f_str, m_num) -> tuple[bytes, str]:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = sec.bottom_margin = Cm(1.1)
        sec.left_margin = sec.right_margin = Cm(1.4)
    for tipo, a, b, _ in _lineas(filas_data):
        if tipo == "G_CAB":
            t = doc.add_table(rows=1, cols=3)
            t.style = "Table Grid"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            t.autofit = False  # sin esto Word y LibreOffice reparten tres columnas iguales
            for col, c, w in zip(t.columns, t.rows[0].cells, (Cm(3.3), Cm(10.4), Cm(4.4))):
                col.width = w
                c.width = w
            _celda(t.rows[0].cells[0], [f"FECHA: {a['fecha']}"], tam=10)
            _celda(t.rows[0].cells[1], b.split("\n"))
            _celda(t.rows[0].cells[2], [f"C.R.C.S. {a['ciudad']}", "Sociedad de Salvamento y Seguridad Marítima",
                                        a["fecha"], "", "SALIDA Nº"], tam=7.5)
            _parrafo(doc, despues=6)
        elif tipo == "G_REGLA":
            _parrafo(doc, "_" * 128, tam=6.5, despues=4)
        elif tipo == "G_VACIA":
            _parrafo(doc, tam=4, despues=1)
        elif tipo == "G_TIT":
            _parrafo(doc, a, negrita=True, subrayado=True)
        elif tipo == "G_AVISO":
            _parrafo(doc, a or b, negrita=True)
        elif tipo == "G_CAMPO":
            _parrafo(doc, f"{a} {b}".rstrip())
        elif tipo == "G_NOTA":
            _parrafo(doc, a, negrita=True, amarillo=True)
        else:
            _parrafo(doc, a)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue(), f"BOLETIN_CCS_GIJON_{f_str}_{m_num}.docx"
