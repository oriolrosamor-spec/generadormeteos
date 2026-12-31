"""python -m unittest discover tests"""
import io
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document

from data.zonas_sasemar import ZONAS_CCS
from services import avisos_mapa, extractor_ccs, motor_palma
from services.boletin_nacional import avisos_no_disponibles, construir_boletin, generar_docx_oficial_bytes, generar_pdf_oficial_bytes

AVISO = '<root id="WOMQ40"><zona id="1" nombre="Estrecho"><texto>W 8 desde 270600 UTC hasta 280800 UTC.</texto></zona></root>'


def _costero(**zonas):
    return "<root><aviso><texto>@</texto></aviso>" + "".join(
        f'<zona nombre="Aguas costeras de {z}">' + "".join(f'<subzona nombre="{s}"/>' for s in subs) + "</zona>"
        for z, subs in zonas.items()) + "</root>"


COSTERO = {f"FQXX{n}": _costero() for n in range(40, 48)}
COSTERO["FQXX42"] = _costero(Huelva=[], Cádiz=["Del Guadalquivir al Cabo Roche", "Área Trafalgar", "Área Tarifa", "Área de Algeciras-Ceuta"])
COSTERO["FQXX45"] = _costero(Girona=[], Barcelona=[], Tarragona=[])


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
        extractor_ccs.fetch_bytes.clear()
        self.addCleanup(extractor_ccs.fetch_parsed_xml.clear)
        self.addCleanup(extractor_ccs.fetch_bytes.clear)
        info = ZONAS_CCS[cid]
        with mock.patch.object(motor_palma, "descargar_bytes", descargar), mock.patch.object(extractor_ccs, "descargar_bytes", descargar):
            return construir_boletin(cid, info, info["horarios_utc_invierno"], info["tarifas"][0])

    def avisos(self, b):
        """(inglés, español) del aviso de temporal. La hoja de Gijón los lleva en dos filas G_AVISO
        (el primero de cada idioma; los avisos especiales de costeras vienen después)."""
        fila = next((f for f in b[0] if f[0] == "WARN_BODY"), None)
        if fila:
            return fila[1:3]
        return (next(f[1] for f in b[0] if f[0] == "G_AVISO" and f[1]),
                next(f[2] for f in b[0] if f[0] == "G_AVISO" and f[2]))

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

    def mapa(self, xmls):
        """Los XML que no se indican no traen avisos."""
        def fetch(nombre):
            x = xmls.get(nombre[:6], COSTERO.get(nombre[:6], "").replace("@", "No hay avisos") or '<root id="WO"/>')
            if x is None:
                raise OSError("caída")
            return ET.fromstring(x)
        avisos_mapa.avisos_por_ccs.clear()
        self.addCleanup(avisos_mapa.avisos_por_ccs.clear)
        with mock.patch.object(avisos_mapa, "fetch_parsed_xml", fetch):
            return avisos_mapa.avisos_por_ccs(ZONAS_CCS)

    def rojos(self, xmls):
        return {k[4:] for k, (avisos, _) in self.mapa(xmls).items() if avisos}

    def test_mapa_alta_mar_por_zona(self):
        def wo(zona, texto):
            return f'<root id="WO"><zona id="1" nombre="{zona}"><texto>{texto}</texto></zona></root>'
        self.assertEqual(self.rojos({}), set())
        self.assertEqual(self.rojos({"WOMQ40": wo("León", "NW 9 desde 270000 UTC")}), {"BARCELONA"})
        self.assertEqual(self.rojos({"WONT40": wo("Cantábrico", "NE 8 desde 270000 UTC")}),
                         {"BILBAO", "SANTANDER", "GIJON", "CORUNA", "FINISTERRE"})
        self.assertEqual(self.rojos({"WONT40": wo("Azores", "NE 8 desde 270000 UTC")}), set())

    def test_mapa_costero_por_zona(self):
        def rojos(xml, texto):
            return self.rojos({xml: COSTERO[xml].replace("@", texto)})
        self.assertEqual(rojos("FQXX45", "En aguas costeras del norte de Girona, N 7 hasta la madrugada."), {"BARCELONA"})
        self.assertEqual(rojos("FQXX45", "En el sur de Tarragona, NW 7."), {"TARRAGONA"})
        self.assertEqual(rojos("FQXX42", "En aguas costeras de Cádiz, E 8."), {"CADIZ", "TARIFA", "ALGECIRAS"})
        self.assertLessEqual({"TARIFA", "ALGECIRAS"}, rojos("FQXX42", "En el Estrecho, E 8."))
        self.assertEqual(rojos("FQXX42", "En aguas costeras de Huelva, SW 7."), {"HUELVA"})
        for dudoso in ("NW 7 en toda la zona", "NW 7 mar adentro", "NW 7 al sur de Barcelona", "Girona y resto, N 7",
                       "Desde Girona hasta Tarragona, N 7"):
            self.assertEqual(rojos("FQXX45", dudoso), {"BARCELONA", "TARRAGONA"}, dudoso)

    def test_mapa_sin_datos_no_es_sin_avisos(self):
        m = self.mapa({"FQXX45": None})
        self.assertEqual(m["CCS_BARCELONA"], ([], False))
        self.assertEqual(m["CCS_BILBAO"], ([], True))
        self.assertFalse(any(completo for _, completo in self.mapa({"WONT40": None, "WOMQ40": None}).values()))


if __name__ == "__main__":
    unittest.main()
