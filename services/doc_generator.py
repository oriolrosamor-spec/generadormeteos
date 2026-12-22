import io
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from fpdf import FPDF

def generate_docx_bytes(ccs_name: str, tarifa: str, contenido: str) -> bytes:
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(10)

    # Cabecera Institucional SASEMAR
    p_min = doc.add_paragraph()
    p_min.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run_min = p_min.add_run("MINISTERIO DE TRANSPORTES Y MOVILIDAD SOSTENIBLE\n")
    run_min.font.size = Pt(8)
    run_min.font.color.rgb = RGBColor(100, 100, 100)

    run_sas = p_min.add_run("SALVAMENTO MARÍTIMO · SASEMAR")
    run_sas.bold = True
    run_sas.font.size = Pt(13)
    run_sas.font.color.rgb = RGBColor(255, 107, 0)  # Naranja Salvamento

    p_ccs = doc.add_paragraph()
    run_ccs = p_ccs.add_run(f"CENTRO DE COORDINACIÓN DE SALVAMENTO: {ccs_name.upper()}\n")
    run_ccs.bold = True
    run_ccs.font.size = Pt(11)
    run_ccs.font.color.rgb = RGBColor(0, 51, 102)  # Azul Marino Institucional

    run_tar = p_ccs.add_run(f"BOLETÍN METEOROLÓGICO MARÍTIMO · {tarifa.upper()}")
    run_tar.bold = True
    run_tar.font.size = Pt(9.5)

    doc.add_paragraph("_" * 72)

    for line in contenido.split("\n"):
        p = doc.add_paragraph(line)
        p.paragraph_format.space_after = Pt(2)
        if "SÉCURITÉ" in line or "[VERSIÓN" in line or "[ENGLISH" in line:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = RGBColor(0, 51, 102)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()

def generate_pdf_bytes(ccs_name: str, tarifa: str, contenido: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()

    # Banda superior Naranja Salvamento
    pdf.set_fill_color(255, 107, 0)
    pdf.rect(10, 10, 190, 3, 'F')

    pdf.set_xy(10, 15)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(0, 4, "MINISTERIO DE TRANSPORTES Y MOVILIDAD SOSTENIBLE", ln=True)

    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(255, 107, 0)
    pdf.cell(0, 7, "SALVAMENTO MARITIMO - SASEMAR", ln=True)

    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(0, 51, 102)
    pdf.cell(0, 6, f"CENTRO DE COORDINACION DE SALVAMENTO: {ccs_name.upper()}", ln=True)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(40, 40, 40)
    pdf.cell(0, 6, f"BOLETIN METEOROLOGICO MARITIMO | {tarifa.upper()}", ln=True)

    pdf.set_draw_color(0, 51, 102)
    pdf.line(10, pdf.get_y() + 1, 200, pdf.get_y() + 1)
    pdf.ln(5)

    pdf.set_font("Helvetica", size=9.5)
    pdf.set_text_color(20, 20, 20)
    safe_text = contenido.encode("latin-1", "replace").decode("latin-1")
    pdf.multi_cell(0, 5, safe_text)
    return bytes(pdf.output())
