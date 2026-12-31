"""La configuración de los CCS: python -m unittest discover tests

data/zonas_sasemar.py es la fuente y data/ccs_config.json lo que lee la app (build_ccs.py lo
regenera desde ella). Si Gijón solo llevara «formato» en el JSON, un build_ccs.py devolvería la
hoja genérica, sin logo, sin avisar.
"""
import json
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from data.zonas_sasemar import ZONAS_CCS
from services.formato_gijon import LOGO


class ConfiguracionDeLosCcs(unittest.TestCase):
    def test_el_json_es_lo_que_genera_build_ccs(self):
        with open(AQUI.parent / "data" / "ccs_config.json", encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(ZONAS_CCS, ensure_ascii=False)))

    def test_gijon_lleva_su_formato_en_la_fuente(self):
        self.assertEqual(ZONAS_CCS["CCS_GIJON"].get("formato"), "gijon")

    def test_solo_gijon_usa_la_hoja_de_gijon(self):
        self.assertEqual([k for k, v in ZONAS_CCS.items() if v.get("formato") == "gijon"], ["CCS_GIJON"])

    def test_el_logo_esta_y_es_un_png(self):
        self.assertTrue(LOGO.is_file(), LOGO)
        self.assertEqual(LOGO.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
