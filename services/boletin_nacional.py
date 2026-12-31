import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from services.avisos_costeros import NO_DISPONIBLE_EN, NO_DISPONIBLE_ES
from services.extractor_ccs import avisos_especiales_ccs, extraer_boletin_ccs, fin_prediccion, tendencia_costera
from services.formato_gijon import construir_hoja_gijon, generar_docx_gijon_bytes, generar_pdf_gijon_bytes
from services.motor_palma import AVISOS_CAIDOS_ES
from services.traductor import problemas

def _es_hoja_gijon(filas_data) -> bool:
    return bool(filas_data) and filas_data[0][0] == "G_CAB"

def construir_boletin(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str):
    f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos = extraer_boletin_ccs(
        ccs_id, ccs_info, horarios_activos, tarifa
    )
    if ccs_info.get("formato") == "gijon":
        # La validez de alta mar viene en el propio XML de AEMET (<prediccion><fin>).
        fin_am = next((f for f in map(fin_prediccion, ccs_info.get("xml_altamar", [])) if f), None) if "Tarifa 2" in tarifa else None
        # En las costeras AEMET da las horas en hora oficial peninsular: se pasan a UTC.
        fin_cos = next((f for f in (fin_prediccion(x, "Europe/Madrid") for x in ccs_info.get("xml_costeros", [])) if f), None)
        tendencia = tendencia_costera(ccs_info.get("xml_costeros", []))
        return construir_hoja_gijon(ccs_info, horarios_activos, tarifa, f_str, m_num, cab_utc, prox_en, prox_es,
                                    av_en, av_es, zonas_am, am, bloques_cos, cos, fin_altamar=fin_am,
                                    fin_costeros=fin_cos, tendencia_costeros=tendencia,
                                    avisos_especiales=avisos_especiales_ccs(ccs_info))
    nom_ccs = ccs_info["nombre"].upper()
    ciudad_en = nom_ccs.replace("CCS ", "").strip()
    vhf_txt = ccs_info["vhf"].upper()
    horarios_str = " – ".join(horarios_activos)

    if ccs_id == "CCS_PALMA":
        ch16_en = "SECURITÉ X 3\nX3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER INFORMATION IN FOLLOWING CHANNELS:\nVESSELS IN MALLORCA & MENORCA AREA CHANGE TO CH10, ONE-ZERO.\nVESSELS IN IBIZA & FORMENTERA AREA CHANGE TO CH11, ONE-ONE."
        ch16_es = "SECURITÉ X 3\nX3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA EN LOS SIGUIENTES CANALES:\nBUQUES EN LAS ZONAS DE MALLORCA Y MENORCA CANAL 10, UNO-CERO.\nBUQUES EN LAS ZONAS DE IBIZA Y FORMENTERA CANAL 11, UNO-UNO."
        canal_trabajo = "CANAL 10 + 11"
        intro_en = "SECURITÉ X 3\nX3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR BALEARIC WATERS PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS."
        intro_es = "SECURITÉ X 3\nX3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE BALEARES FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS"
    else:
        canal_trabajo = vhf_txt.replace("CH. ", "CANAL ")
        ch16_en = f"SECURITÉ X 3\nX3 ALL STATIONS\nX3 THIS IS {ciudad_en} MARITIME RESCUE COORDINATION CENTRE\nFOR WEATHER INFORMATION CHANGE TO WORKING {canal_trabajo}."
        ch16_es = f"SECURITÉ X 3\nX3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO {ciudad_en}\nPARA BOLETÍN DE PREVISIÓN METEOROLÓGICA CAMBIE A {canal_trabajo}."
        intro_en = f"SECURITÉ X 3\nX3 ALL STATIONS\nX3 THIS IS {ciudad_en} MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR {ciudad_en} AREA PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS."
        intro_es = f"SECURITÉ X 3\nX3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO {ciudad_en}\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE {ciudad_en} FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS."

    filas_data = [
        ("HEADER", nom_ccs, f"{f_str} – {m_num}", 9.0),
        ("SUBHEAD", "HORAS UTC DE EMISIÓN", horarios_str, 7.5),
        ("SUBHEAD", "CANAL 16", "CANAL 16", 7.5),
        ("NORMAL", ch16_en, ch16_es, 7.5),
        ("SUBHEAD", canal_trabajo, canal_trabajo, 7.5),
        ("NORMAL", intro_en, intro_es, 7.5),
        ("HEADER", "GALE WARNING:", "AVISO DE TEMPORAL:", 7.5),
        ("WARN_BODY", "\n".join(av_en) if av_en else "NO GALE WARNINGS IN FORCE (WARNINGS: NIL).",
         "\n".join(av_es) if av_es else "NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL).", 7.5),
    ]

    if zonas_am:
        filas_data.append(("SUBHEAD", "HIGH SEA AREAS:", "ZONAS DE ALTA MAR:", 7.5))
        for zid, nom_en, nom_es in zonas_am:
            filas_data.append(("GRAY", nom_en, nom_es, 7.5))
            d = am.get(zid, {})
            filas_data.append(("SPLIT", ("WND", d.get("vto_en", "")), ("VTO", d.get("vto_es", "")), 7.5))
            filas_data.append(("SPLIT", ("SEA", d.get("mar_en", "")), ("MAR", d.get("mar_es", "")), 7.5))

    if bloques_cos:
        filas_data.append(("SUBHEAD", "COASTAL WATERS:", "AGUAS COSTERAS:", 7.5))
        for cab_en, cab_es, lista in bloques_cos:
            if cab_en or cab_es:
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
        f"NEXT WEATHER BULLETIN WILL BE BROADCAST {prox_en}. THIS IS {ciudad_en} MARITIME RESCUE COORDINATION CENTRE. END OF WEATHER INFORMATION.",
        f"EL PRÓXIMO BOLETÍN SE EMITIRÁ {prox_es}. AQUÍ SALVAMENTO MARÍTIMO {ciudad_en}. FIN DE LA INFORMACIÓN METEOROLÓGICA.",
        7.5,
    ))
    return filas_data, f_str, m_num

def avisos_no_disponibles(boletin: tuple) -> bool:
    return any(tipo in ("WARN_BODY", "G_AVISO") and AVISOS_CAIDOS_ES in der for tipo, _, der, _ in boletin[0])

def avisos_especiales_no_disponibles(boletin: tuple) -> bool:
    """Alguna zona de la hoja de Gijón no pudo leer su aviso especial de costeras."""
    return any(tipo == "G_AVISO" and (NO_DISPONIBLE_ES in izq + der or NO_DISPONIBLE_EN in izq + der)
               for tipo, izq, der, _ in boletin[0])

def avisos_especiales_motivos(boletin: tuple) -> list[str]:
    """Por qué no se pudo leer el aviso especial de cada zona (texto técnico, solo para la pantalla)."""
    return [izq for tipo, izq, _, _ in boletin[0] if tipo == "G_DIAG"]

def revisar_traducciones(boletin: tuple) -> list[tuple[str, str, list[str]]]:
    """Textos del boletín cuya traducción no supera el revisor: (español, inglés, motivos)."""
    filas_data, _, _ = boletin
    pares = []
    for tipo, izq, der, _ in filas_data:
        if tipo == "SPLIT":
            pares.append((der[1], izq[1]))
        elif tipo == "G_PAR":
            pares.append((izq, der))
        elif tipo == "WARN_BODY" and "AVISOS: NIL" not in der:
            # Sin el nombre de la zona («AM MENORCA: »), que no es texto que revisar.
            pares.extend((e.split(": ", 1)[-1], i.split(": ", 1)[-1]) for e, i in zip(der.split("\n"), izq.split("\n")))
    dudas = {}
    for es, en in pares:
        if es in ("ID", AVISOS_CAIDOS_ES):
            continue
        if not en:
            # Frase de la hoja de Gijón que no se supo colocar en ningún campo.
            dudas[es] = (es, "(sin traducir)", ["no se supo en qué campo va: revisa dónde la ha puesto la hoja"])
        elif motivos := problemas(es, en):
            dudas[es] = (es, en, motivos)
    return list(dudas.values())

def generar_pdf_oficial_bytes(ccs_id: str, boletin: tuple) -> tuple[bytes, str]:
    filas_data, f_str, m_num = boletin
    if _es_hoja_gijon(filas_data):
        return generar_pdf_gijon_bytes(filas_data, f_str, m_num)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18)

    styles = getSampleStyleSheet()
    st_bold = ParagraphStyle("st_bold", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.3, leading=9.0, textColor=colors.black)
    st_norm = ParagraphStyle("st_norm", parent=styles["Normal"], fontName="Helvetica", fontSize=7.0, leading=8.6, textColor=colors.black)
    st_head = ParagraphStyle("st_head", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=10.5, textColor=colors.black)

    filas_pdf = []
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ]

    for r_idx, (tipo, left_val, right_val, _) in enumerate(filas_data):
        if tipo == "SPLIT":
            filas_pdf.append([
                Paragraph(left_val[0], st_bold),
                Paragraph(left_val[1].replace("\n", "<br/>"), st_norm),
                Paragraph(right_val[0], st_bold),
                Paragraph(right_val[1].replace("\n", "<br/>"), st_norm),
            ])
        else:
            st_use = st_head if tipo == "HEADER" and r_idx == 0 else (st_bold if tipo in ("HEADER", "SUBHEAD", "GRAY", "BOLD") else st_norm)
            filas_pdf.append([
                Paragraph(left_val.replace("\n", "<br/>"), st_use), "",
                Paragraph(right_val.replace("\n", "<br/>"), st_use), "",
            ])
            estilo.extend([("SPAN", (0, r_idx), (1, r_idx)), ("SPAN", (2, r_idx), (3, r_idx))])
            if tipo == "HEADER":
                estilo.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#F4B084")))
            elif tipo == "SUBHEAD":
                estilo.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#FCE4D6")))
            elif tipo == "GRAY":
                estilo.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#EDEDED")))
                if r_idx + 2 < len(filas_data):
                    estilo.append(("NOSPLIT", (0, r_idx), (-1, r_idx + 2)))
            elif tipo == "WARN_BODY":
                estilo.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#FFF2CC")))

    tabla = Table(filas_pdf, colWidths=[32, 247.5, 32, 247.5])
    tabla.setStyle(TableStyle(estilo))
    doc.build([tabla])
    return buffer.getvalue(), f"BOLETIN_{ccs_id}_{f_str}_{m_num}.pdf"

def _style_cell(cell, text, bold=False, size=7.5, fill_hex=None):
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
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", 40), ("bottom", 40), ("left", 80), ("right", 80)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)
    if fill_hex:
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill_hex)
        tcPr.append(shd)

def generar_docx_oficial_bytes(ccs_id: str, boletin: tuple) -> tuple[bytes, str]:
    filas_data, f_str, m_num = boletin
    if _es_hoja_gijon(filas_data):
        return generar_docx_gijon_bytes(filas_data, f_str, m_num)
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(0.8); sec.bottom_margin = Cm(0.8); sec.left_margin = Cm(0.8); sec.right_margin = Cm(0.8)

    tbl = doc.add_table(rows=len(filas_data), cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    widths = [Cm(1.1), Cm(8.6), Cm(1.1), Cm(8.6)]
    color_map = {"HEADER": "F4B084", "SUBHEAD": "FCE4D6", "GRAY": "EDEDED", "WARN_BODY": "FFF2CC"}

    for r_idx, (tipo, left_val, right_val, sz) in enumerate(filas_data):
        row = tbl.rows[r_idx]
        for c_idx, w in enumerate(widths):
            row.cells[c_idx].width = w
        if tipo == "SPLIT":
            _style_cell(row.cells[0], left_val[0], bold=True, size=sz)
            _style_cell(row.cells[1], left_val[1], bold=False, size=sz)
            _style_cell(row.cells[2], right_val[0], bold=True, size=sz)
            _style_cell(row.cells[3], right_val[1], bold=False, size=sz)
        else:
            c_left = row.cells[0].merge(row.cells[1])
            c_right = row.cells[2].merge(row.cells[3])
            is_bold = tipo in ("HEADER", "SUBHEAD", "GRAY", "BOLD")
            fill = color_map.get(tipo)
            _style_cell(c_left, left_val, bold=is_bold, size=sz, fill_hex=fill)
            _style_cell(c_right, right_val, bold=is_bold, size=sz, fill_hex=fill)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue(), f"BOLETIN_{ccs_id}_{f_str}_{m_num}.docx"
