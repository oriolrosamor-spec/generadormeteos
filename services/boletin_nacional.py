import io
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit as st
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from services.motor_palma import (
    traducir_en,
    partir_vto_mar,
    normalizar_estilo_omm_es,
    expandir_fechas_aviso,
    descargar_bytes,
    parsear_xml,
    limpiar_texto,
    DIAS_ES,
    DIAS_EN,
    ordinal_en,
)

BASE_URL = "https://aemet.es"

@st.cache_data(ttl=300, show_spinner=False)
def fetch_parsed_xml(filename: str):
    raw = descargar_bytes(f"{BASE_URL}{filename}", intentos=2)
    return parsear_xml(raw)

def calcular_turno_ccs(horarios_utc: list[str]):
    ahora_utc = datetime.now(ZoneInfo("UTC"))
    f_str = ahora_utc.strftime("%y%m%d")
    hm_now = ahora_utc.hour * 60 + ahora_utc.minute

    horarios_ord = sorted(horarios_utc)
    idx_actual = 0
    for i, h_str in enumerate(horarios_ord):
        hh, mm = map(int, h_str.split(":"))
        if hm_now <= hh * 60 + mm + 20:
            idx_actual = i
            break
    else:
        idx_actual = 0

    m_num = f"METEO{idx_actual + 1}"
    cab_utc = horarios_ord[idx_actual]

    idx_sig = (idx_actual + 1) % len(horarios_ord)
    hora_sig = horarios_ord[idx_sig]
    es_manana = idx_sig == 0 and idx_actual == len(horarios_ord) - 1

    if es_manana:
        prox_es = f"MAÑANA A LAS {hora_sig} HORAS UTC"
        prox_en = f"TOMORROW AT {hora_sig} HOURS UTC"
    else:
        prox_es = f"HOY A LAS {hora_sig} HORAS UTC"
        prox_en = f"TODAY AT {hora_sig} HOURS UTC"

    return f_str, m_num, cab_utc, prox_en, prox_es

def extraer_boletin_ccs(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str):
    f_str, m_num, cab_utc, prox_en, prox_es = calcular_turno_ccs(horarios_activos)
    ahora_utc = datetime.now(ZoneInfo("UTC"))

    # Caso especial CCS PALMA: usa su estructura exacta de zonas y subzonas
    if ccs_id == "CCS_PALMA":
        from services.motor_palma import obtener_datos
        av_en, av_es, _, am, cos = obtener_datos(f_str, cab_utc)
        zonas_am = [("9204", "CABRERA HSA", "AM CABRERA:"), ("9205", "BALEARES HSA", "AM BALEARES:"), ("9206", "MENORCA HSA", "AM MENORCA:")]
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
        return f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos

    # Resto de los 19 CCS: extracción automática de sus XML asignados
    av_en, av_es, zonas_am, am, bloques_cos, cos = [], [], [], {}, [], {}

    # 1. Avisos de Alta Mar
    for xml_av in ccs_info.get("xml_avisos", []):
        try:
            root_av = fetch_parsed_xml(xml_av)
            for az in root_av.findall(".//zona"):
                txt_node = az.find(".//texto")
                if txt_node is not None and limpiar_texto(txt_node.text):
                    nom_z = limpiar_texto(az.get("nombre") or az.get("id") or "AREA").upper()
                    raw_av = limpiar_texto(txt_node.text).upper()
                    te = expandir_fechas_aviso(raw_av, ahora_utc)
                    tn = traducir_en(te)
                    av_en.append(f"{traducir_en(nom_z)}: {tn}")
                    av_es.append(f"{nom_z}: {te}")
        except Exception:
            pass

    # 2. Alta Mar (si aplica Tarifa 2)
    if "Tarifa 2" in tarifa:
        for xml_am in ccs_info.get("xml_altamar", []):
            try:
                root_am = fetch_parsed_xml(xml_am)
                for z in root_am.findall(".//zona"):
                    zid = z.get("id") or z.get("nombre")
                    nom_es = limpiar_texto(z.get("nombre") or zid).upper()
                    txt_node = z.find(".//texto")
                    if txt_node is not None and limpiar_texto(txt_node.text):
                        v, m = partir_vto_mar(txt_node.text)
                        v_o, m_o = normalizar_estilo_omm_es(v), normalizar_estilo_omm_es(m)
                        am[zid] = {"vto_es": v_o, "vto_en": traducir_en(v), "mar_es": m_o, "mar_en": traducir_en(m)}
                        zonas_am.append((zid, f"{traducir_en(nom_es)} HSA", f"AM {nom_es}:"))
            except Exception:
                pass

    # 3. Aguas Costeras
    for xml_cos in ccs_info.get("xml_costeros", []):
        try:
            root_cos = fetch_parsed_xml(xml_cos)
            lista_sub = []
            for s in root_cos.findall(".//subzona"):
                sid = s.get("id") or s.get("nombre")
                nom_es = limpiar_texto(s.get("nombre") or sid).upper()
                txt_node = s.find(".//texto")
                if txt_node is not None and limpiar_texto(txt_node.text):
                    v, m = partir_vto_mar(txt_node.text)
                    v_o, m_o = normalizar_estilo_omm_es(v), normalizar_estilo_omm_es(m)
                    cos[sid] = {"vto_es": v_o, "vto_en": traducir_en(v), "mar_es": m_o, "mar_en": traducir_en(m)}
                    lista_sub.append((sid, traducir_en(nom_es), nom_es))
            if lista_sub:
                titulo_xml = xml_cos.replace(".xml", "")
                bloques_cos.append((f"COASTAL AREAS ({titulo_xml}):", f"ZONAS COSTERAS ({titulo_xml}):", lista_sub))
        except Exception:
            pass

    return f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos

def _construir_filas_comunes(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str):
    f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos = extraer_boletin_ccs(
        ccs_id, ccs_info, horarios_activos, tarifa
    )
    nom_ccs = ccs_info["nombre"].upper()
    ciudad_en = nom_ccs.replace("CCS ", "").strip()
    vhf_txt = ccs_info["vhf"].upper()
    horarios_str = " – ".join(horarios_activos)

    if ccs_id == "CCS_PALMA":
        ch16_en = "X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER INFORMATION IN FOLLOWING CHANNELS:\nVESSELS IN MALLORCA & MENORCA AREA CHANGE TO CH10, ONE-ZERO.\nVESSELS IN IBIZA & FORMENTERA AREA CHANGE TO CH11, ONE-ONE."
        ch16_es = "X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA EN LOS SIGUIENTES CANALES:\nBUQUES EN LAS ZONAS DE MALLORCA Y MENORCA CANAL 10, UNO-CERO.\nBUQUES EN LAS ZONAS DE IBIZA Y FORMENTERA CANAL 11, UNO-UNO."
        canal_trabajo = "CANAL 10 + 11"
        intro_en = "X3 ALL STATIONS\nX3 THIS IS PALMA MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR BALEARIC WATERS PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS."
        intro_es = "X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO PALMA\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE BALEARES FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS"
    else:
        canal_trabajo = vhf_txt.replace("CH. 16 - ", "CANAL ").replace("CH. ", "CANAL ")
        ch16_en = f"X3 ALL STATIONS\nX3 THIS IS {ciudad_en} MARITIME RESCUE COORDINATION CENTRE\nWEATHER INFORMATION IN WORKING CHANNEL ({vhf_txt})."
        ch16_es = f"X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO {ciudad_en}\nBOLETÍN DE PREVISIÓN METEOROLÓGICA EN CANAL DE TRABAJO ({vhf_txt})."
        intro_en = f"X3 ALL STATIONS\nX3 THIS IS {ciudad_en} MARITIME RESCUE COORDINATION CENTRE\nWEATHER FORECAST FOR {ciudad_en} AREA PROVIDED BY THE SPANISH METEOROLOGICAL AGENCY AND VALID FOR THE NEXT 24 HRS."
        intro_es = f"X3 LLAMADA GENERAL\nX3 AQUÍ SALVAMENTO MARÍTIMO {ciudad_en}\nBOLETÍN DE PREVISIÓN METEOROLÓGICA PARA LA ZONA DE {ciudad_en} FACILITADO POR LA AEMET Y VÁLIDO PARA LAS PRÓXIMAS 24 HORAS."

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

def generar_pdf_oficial_bytes(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str) -> tuple[bytes, str]:
    filas_data, f_str, m_num = _construir_filas_comunes(ccs_id, ccs_info, horarios_activos, tarifa)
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

def generar_docx_oficial_bytes(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str) -> tuple[bytes, str]:
    filas_data, f_str, m_num = _construir_filas_comunes(ccs_id, ccs_info, horarios_activos, tarifa)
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
