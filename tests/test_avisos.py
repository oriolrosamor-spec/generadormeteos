"""python -m unittest discover tests"""
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document

from data.zonas_sasemar import ZONAS_CCS
from services import aemet_engine, extractor_ccs, motor_palma
from services.boletin_nacional import avisos_no_disponibles, construir_boletin, generar_docx_oficial_bytes, generar_pdf_oficial_bytes

AVISO = '<root id="WOMQ40"><zona id="1" nombre="Estrecho"><texto>W 8 desde 270600 UTC hasta 280800 UTC.</texto></zona></root>'


class Avisos(unittest.TestCase):
    def boletin(self, cid, respuestas):
        """respuestas: principio del nombre del XML -> contenido, o None si la descarga falla."""
        def descargar(url, intentos=3):
            nombre = url.rsplit("/", 1)[-1]
            r = next((v for k, v in respuestas.items() if nombre.startswith(k)), "<root/>")
            if r is None:
                raise OSError("caída")
            return r.encode("iso-8859-15")
        extractor_ccs.fetch_parsed_xml.clear()
        self.addCleanup(extractor_ccs.fetch_parsed_xml.clear)
        info = ZONAS_CCS[cid]
        with mock.patch.object(motor_palma, "descargar_bytes", descargar), mock.patch.object(extractor_ccs, "descargar_bytes", descargar):
            return construir_boletin(cid, info, info["horarios_utc_invierno"], info["tarifas"][0])

    def avisos(self, b):
        return next(f[1:3] for f in b[0] if f[0] == "WARN_BODY")

    def test_descarga_fallida_en_todos_los_ccs(self):
        for cid in ZONAS_CCS:
            for respuesta in (None, "<html><body>Error</body></html>", ""):
                with self.subTest(cid=cid, respuesta=respuesta):
                    b = self.boletin(cid, {"WO": respuesta})
                    self.assertTrue(avisos_no_disponibles(b))
                    self.assertEqual(self.avisos(b), (motor_palma.AVISOS_CAIDOS_EN, motor_palma.AVISOS_CAIDOS_ES))
        doc = Document(io.BytesIO(generar_docx_oficial_bytes(cid, b)[0]))
        texto = "\n".join(c.text for f in doc.tables[0].rows for c in f.cells)
        self.assertIn(motor_palma.AVISOS_CAIDOS_ES, texto)
        self.assertNotIn("NIL", texto)
        self.assertTrue(generar_pdf_oficial_bytes(cid, b)[0].startswith(b"%PDF"))

    def test_sin_avisos_de_verdad(self):
        for cid in ZONAS_CCS:
            with self.subTest(cid=cid):
                b = self.boletin(cid, {"WO": '<root id="WO"/>'})
                self.assertFalse(avisos_no_disponibles(b))
                self.assertIn("NIL", self.avisos(b)[1])

    def test_si_falla_uno_de_dos_se_conserva_el_otro(self):
        b = self.boletin("CCS_TARIFA", {"WONT": None, "WOMQ": AVISO})
        self.assertTrue(avisos_no_disponibles(b))
        self.assertIn("ESTRECHO: W 8", self.avisos(b)[1])

    def test_mapa(self):
        textos = {"mal": [("ERROR", "x")], "calma": [("A", "No hay avisos")], "aviso": [("A", "NW 7 a 8")]}
        with mock.patch.object(aemet_engine, "fetch_xml_texts", textos.get):
            self.assertIsNone(aemet_engine.check_active_warnings(["mal", "calma"]))
            self.assertIs(aemet_engine.check_active_warnings(["calma"]), False)
            self.assertIs(aemet_engine.check_active_warnings(["mal", "aviso"]), True)


if __name__ == "__main__":
    unittest.main()
