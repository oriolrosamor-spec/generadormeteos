"""python -m unittest discover tests"""
import io
import sys
import unittest
import zipfile
from pathlib import Path

from docx import Document

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from services import boletin_nacional
from services.formato_gijon import (COLOR_AVISO, COLOR_CABECERA, COLOR_GRIS, COLOR_SUBCABECERA,
                                    _filas_palma, construir_hoja_gijon, partir_campos)
from services.motor_palma import AVISOS_CAIDOS_EN, AVISOS_CAIDOS_ES

# Predicción costera de Asturias del 30/12/2026 (hoja de papel de Gijón), reconstruida
# como la serviría AEMET: un párrafo con las frases en el orden viento, tiempo, visibilidad,
# mar y mar de fondo.
ASTURIAS = (
    "COMPONENTE W 5 O 6, ARRECIANDO PRONTO A 6 O 7, LOCALMENTE 8 MAR ADENTRO, AMAINANDO A W 5 O 6 POR LA TARDE. "
    "AGUACEROS. OCASIONALMENTE REGULAR. FUERTE MAREJADA O GRUESA, AUMENTANDO A MUY GRUESA MAR ADENTRO. "
    "MAR DE FONDO DEL NW DE 2 A 3 M, AUMENTANDO A 3 A 4 M DE MADRUGADA Y A 5 A 6 M POR LA MAÑANA."
)
# Texto inventado, solo para probar la sección de alta mar.
CANTABRICO = "NW 6 O 7, ARRECIANDO A 7 U 8 POR LA NOCHE. CHUBASCOS. REGULAR O BUENA. GRUESA O MUY GRUESA."

INFO = {"nombre": "CCS Gijón", "vhf": "Ch. 10", "formato": "gijon", "validez_costeros_utc": "19:00",
        "filtro_ac": ["ASTURIAS"], "filtro_am": ["CANTABRICO", "CANTÁBRICO"]}
TARIFA_2 = "Tarifa 2 (Avisos + Alta Mar + Costero)"
TARIFA_1 = "Tarifa 1 (Avisos + Costero)"


def hoja(tarifa=TARIFA_2, alta_mar=False, av_en=(), av_es=()):
    zonas_am, am = ([("9001", "CANTÁBRICO HSA", "AM CANTÁBRICO:")], {"9001": {"raw": CANTABRICO}}) if alta_mar else ([], {})
    bloques = [("", "", [("8001", "ASTURIAS", "ASTURIAS")])]
    return construir_hoja_gijon(INFO, ["09:00", "21:00"], tarifa, "261230", "METEO1", "09:00",
                                "TODAY AT 21:00 HOURS UTC", "HOY A LAS 21:00 HORAS UTC",
                                list(av_en), list(av_es), zonas_am, am, bloques, {"8001": {"raw": ASTURIAS}})


def lineas(filas, tipos=("G_TIT", "G_CAMPO", "G_LINEA", "G_NOTA", "G_AVISO")):
    return [f"{a} {b}".strip() if t == "G_CAMPO" else (a or b) for t, a, b, _ in filas[0] if t in tipos]


class PartirCampos(unittest.TestCase):
    def test_reparte_en_los_cinco_campos(self):
        campos, dudosas = partir_campos(ASTURIAS)
        self.assertEqual(dudosas, [])
        self.assertEqual(campos["viento"], "COMPONENTE W 5 O 6, ARRECIANDO PRONTO A 6 O 7, LOCALMENTE 8 MAR ADENTRO, AMAINANDO A W 5 O 6 POR LA TARDE")
        self.assertEqual(campos["tiempo"], "AGUACEROS")
        self.assertEqual(campos["visibilidad"], "OCASIONALMENTE REGULAR")
        self.assertEqual(campos["mar"], "FUERTE MAREJADA O GRUESA, AUMENTANDO A MUY GRUESA MAR ADENTRO")
        self.assertTrue(campos["mar_tendida"].startswith("MAR DE FONDO DEL NW"))

    def test_visibilidad_pegada_al_tiempo(self):
        campos, _ = partir_campos("W 3 A 4. AGUACEROS CON REGULAR O MALA. MAREJADA.")
        self.assertEqual((campos["tiempo"], campos["visibilidad"], campos["mar"]), ("AGUACEROS", "REGULAR O MALA", "MAREJADA"))

    def test_visibilidad_con_nombre(self):
        campos, _ = partir_campos("W 3 A 4. VISIBILIDAD REGULAR. MAREJADILLA.")
        self.assertEqual(campos["visibilidad"], "REGULAR")

    def test_viento_en_dos_frases(self):
        campos, _ = partir_campos("NW 5 O 6. LOCALMENTE 7 AL FINAL. MAREJADA.")
        self.assertEqual(campos["viento"], "NW 5 O 6 LOCALMENTE 7 AL FINAL")

    def test_frase_desconocida_se_devuelve(self):
        campos, dudosas = partir_campos("W 3 A 4. SITUACION RARA. MAREJADA.")
        self.assertEqual(dudosas, ["SITUACION RARA"])
        self.assertIn("SITUACION RARA", campos["tiempo"])


class HojaGijon(unittest.TestCase):
    def test_estilo_del_papel_en_espanol(self):
        textos = lineas(hoja())
        self.assertIn("VIENTO: COMP. W 5-6 ARRECIANDO PRONTO A 6-7 LOCALMENTE 8 MAR ADENTRO AMAINANDO A W 5-6 POR LA TARDE", textos)
        self.assertIn("ESTADO DEL TIEMPO: AGUACEROS", textos)
        self.assertIn("VISIBILIDAD: OCASIONALMENTE REGULAR", textos)
        self.assertIn("ESTADO DE LA MAR: F. MAREJADA O GRUESA AUMENTANDO A MUY GRUESA MAR ADENTRO", textos)
        self.assertIn("MAR TENDIDA DEL: NW 2-3 MTS AUMENTANDO A 3-4 MTS DE MADRUGADA Y A 5-6 MTS POR LA MAÑANA", textos)

    def test_estilo_del_papel_en_ingles(self):
        textos = lineas(hoja())
        self.assertIn("WIND: W'LY 5-6 INCREASING SOON TO 6-7 LOCALLY 8 OFFSHORE DECREASING TO W 5-6 IN THE AFTERNOON", textos)
        self.assertIn("WEATHER: SHOWERS", textos)
        self.assertIn("VISIBILITY: OCCASIONALLY MODERATE", textos)
        self.assertIn("SEA STATE: MODERATE OR ROUGH INCREASING TO VERY ROUGH OFFSHORE", textos)
        self.assertIn("SWELL FROM: NW 2-3 MTS INCREASING TO 3-4 MTS IN THE EARLY MORNING & TO 5-6 MTS IN THE MORNING", textos)

    def test_cabeceras_y_cierre(self):
        textos = lineas(hoja())
        for esperado in ("WEATHER FORECAST FOR ASTURIAS COASTAL WATERS VALID UNTIL TOMORROW AT 19:00 HOURS UTC",
                         "PREDICCIÓN PARA AGUAS COSTERAS DE ASTURIAS VÁLIDA HASTA LAS 19:00 HORAS UTC DE MAÑANA",
                         "SPECIAL WARNING FOR ASTURIAS COASTAL WATERS:",
                         "FENÓMENOS ADVERSOS PARA LAS AGUAS COSTERAS DE ASTURIAS:",
                         "TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS",
                         "NEXT WEATHER BULLETIN WILL BE IN TWELVE HOURS / THIS IS MRCC GIJÓN / OUT",
                         "EL PRÓXIMO BOLETÍN SE EMITIRÁ EN DOCE HORAS / AQUÍ SALVAMENTO MARÍTIMO GIJÓN / FIN DE LA INFORMACIÓN",
                         "(NOTA: La emisión VHF de la información meteorológica será a: 09:00 UTC y 21:00 UTC)"):
            self.assertIn(esperado, textos)

    def test_el_bloque_ingles_va_antes_que_el_espanol(self):
        textos = lineas(hoja())
        self.assertLess(textos.index("GALE WARNING:"), textos.index("AVISO DE TEMPORAL:"))
        self.assertLess(textos.index("WIND: W'LY 5-6 INCREASING SOON TO 6-7 LOCALLY 8 OFFSHORE DECREASING TO W 5-6 IN THE AFTERNOON"),
                        textos.index("AVISO DE TEMPORAL:"))

    def test_sin_datos_de_alta_mar_no_deja_campos_en_blanco(self):
        textos = lineas(hoja())
        i = textos.index("WEATHER FORECAST FOR CANTABRICO")  # el aviso lleva su propio título
        self.assertEqual(textos[i + 1], "HIGH SEA FORECAST NOT AVAILABLE – CHECK WITH AEMET.")
        j = textos.index("PREDICCIÓN METEOROLÓGICA PARA EL CANTABRICO")
        self.assertEqual(textos[j + 1], "PREDICCIÓN DE ALTA MAR NO DISPONIBLE – CONSULTAR AEMET.")

    def test_tarifa_1_no_lleva_alta_mar(self):
        textos = lineas(hoja(tarifa=TARIFA_1, alta_mar=True))
        self.assertFalse([t for t in textos if "CANTÁBRICO" in t or "ALTA MAR" in t or "HIGH SEA" in t])

    def test_alta_mar_con_datos_sin_validez_sin_inventarla(self):
        textos = lineas(hoja(alta_mar=True))
        self.assertIn("WEATHER FORECAST FOR CANTÁBRICO", textos)
        self.assertIn("PREDICCIÓN METEOROLÓGICA PARA EL CANTÁBRICO", textos)
        i = textos.index("WEATHER FORECAST FOR CANTÁBRICO")
        self.assertTrue(textos[i + 1].startswith("WIND: NW 6-7 INCREASING TO 7-8"), textos[i + 1])
        self.assertEqual(textos[i + 2:i + 4], ["WEATHER: SHOWERS", "VISIBILITY: MODERATE OR GOOD"])
        self.assertTrue(textos[i + 4].startswith("SEA STATE: ROUGH OR VERY ROUGH"), textos[i + 4])
        self.assertEqual(textos[i + 5], "SWELL FROM:")

    def test_avisos_y_sin_avisos(self):
        textos = lineas(hoja())
        self.assertIn("NO GALE WARNINGS IN FORCE (WARNINGS: NIL).", textos)
        self.assertIn("NO HAY AVISOS DE TEMPORAL EN VIGOR (AVISOS: NIL).", textos)
        textos = lineas(hoja(av_en=["CANTÁBRICO: NW 7 TO 9 WINDS EXPECTED"], av_es=["CANTÁBRICO: SE ESPERAN VIENTOS DEL NW 7 A 9"]))
        self.assertIn("CANTÁBRICO: NW 7 TO 9 WINDS EXPECTED", textos)
        self.assertIn("CANTÁBRICO: SE ESPERAN VIENTOS DEL NW 7 A 9", textos)


def lineas_docx(doc):
    """Una línea por fila de la tabla (las celdas combinadas cuentan una sola vez)."""
    return [" ".join(dict.fromkeys(c.text for c in fila.cells if c.text)) for fila in doc.tables[0].rows]


class Documentos(unittest.TestCase):
    def test_docx_y_pdf(self):
        boletin = hoja()
        docx_bytes, nombre_docx = boletin_nacional.generar_docx_oficial_bytes("CCS_GIJON", boletin)
        pdf_bytes, nombre_pdf = boletin_nacional.generar_pdf_oficial_bytes("CCS_GIJON", boletin)
        self.assertEqual(nombre_docx, "BOLETIN_CCS_GIJON_261230_METEO1.docx")
        self.assertEqual(nombre_pdf, "BOLETIN_CCS_GIJON_261230_METEO1.pdf")
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        lin = lineas_docx(Document(io.BytesIO(docx_bytes)))
        self.assertIn("ESTADO DEL TIEMPO: AGUACEROS", lin)
        self.assertTrue(any(l.startswith("WIND: W'LY 5-6") for l in lin))
        self.assertTrue(any("FECHA: 30/12/2026" in l for l in lin))
        self.assertTrue(any("SWITCH TO CHANNEL 10" in l for l in lin))

    def test_colores_y_tipografia_de_palma(self):
        docx_bytes, _ = boletin_nacional.generar_docx_oficial_bytes("CCS_GIJON", hoja())
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
            medios = [n for n in z.namelist() if n.startswith("word/media/")]
        for color in (COLOR_CABECERA, COLOR_SUBCABECERA, COLOR_GRIS, COLOR_AVISO):
            self.assertIn(f'w:fill="{color}"', xml)
        self.assertIn('w:ascii="Calibri"', xml)
        self.assertTrue(medios, "falta el logo en el Word")

    def test_filas_con_aspecto_palma(self):
        filas = _filas_palma(hoja()[0])
        fondos = {f[1]: f[2] for f in filas if f[0] == "span"}
        self.assertEqual(fondos["GALE WARNING:"], COLOR_CABECERA)
        self.assertEqual(fondos["NO GALE WARNINGS IN FORCE (WARNINGS: NIL)."], COLOR_AVISO)
        self.assertEqual(fondos["WEATHER FORECAST FOR ASTURIAS COASTAL WATERS VALID UNTIL TOMORROW AT 19:00 HOURS UTC"], COLOR_SUBCABECERA)
        self.assertEqual(fondos["ALL SHIPS THIS IS MRCC GIJÓN FOR WEATHER INFORMATION BROADCAST"], COLOR_GRIS)
        # los avisos especiales y la tendencia llevan una caja amarilla para rellenar
        self.assertEqual(sum(1 for f in filas if f[0] == "hueco"), 3)
        # el orden de Gijón se mantiene: inglés antes que español
        textos = [f[1] for f in filas if f[0] == "span"]
        self.assertLess(textos.index("GALE WARNING:"), textos.index("AVISO DE TEMPORAL:"))

    def test_sin_logo_no_falla(self):
        import services.formato_gijon as fg
        original = fg.LOGO
        try:
            fg.LOGO = Path("/no/existe/logo.png")
            self.assertTrue(fg.generar_pdf_gijon_bytes(*hoja())[0].startswith(b"%PDF"))
            self.assertTrue(fg.generar_docx_gijon_bytes(*hoja())[0].startswith(b"PK"))
        finally:
            fg.LOGO = original

    def test_avisos_caidos(self):
        self.assertFalse(boletin_nacional.avisos_no_disponibles(hoja()))
        self.assertTrue(boletin_nacional.avisos_no_disponibles(hoja(av_en=[AVISOS_CAIDOS_EN], av_es=[AVISOS_CAIDOS_ES])))

    def test_revision_de_traducciones(self):
        self.assertEqual(boletin_nacional.revisar_traducciones(hoja()), [])

    def test_revision_senala_frases_sin_colocar(self):
        filas, f, m = hoja()
        filas = filas + [("G_PAR", "SITUACION RARA", "", 0)]
        dudas = boletin_nacional.revisar_traducciones((filas, f, m))
        self.assertEqual([d[0] for d in dudas], ["SITUACION RARA"])


if __name__ == "__main__":
    unittest.main()
