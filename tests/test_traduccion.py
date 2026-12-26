"""python -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from services import motor_palma
from services.traductor import problemas, traducir_en


class Traduccion(unittest.TestCase):
    def test_frases_conocidas(self):
        frases = [f for n in ("baseline_espana.json", "frases_dificiles.json")
                  for f in json.loads((AQUI / n).read_text(encoding="utf-8"))]
        malas = {f: p for f in frases if (p := problemas(f, traducir_en(f)))}
        self.assertEqual(malas, {})

    def test_palma_usa_el_autocorrector(self):
        self.assertIs(motor_palma.traducir_en, traducir_en)

    def test_aviso_no_parte_la_fuerza(self):
        for es, en in (("SE ESPERAN VIENTOS DEL N Y NW 7 A 9 DESDE HOY", "N & NW 7 TO 9 WINDS EXPECTED FROM"),
                       ("SE ESPERAN VIENTOS DEL NW 7 A 9 DESDE HOY", "NW 7 TO 9 WINDS EXPECTED FROM"),
                       ("SE ESPERAN VIENTOS DEL N Y NW 7 U 8 DESDE HOY", "N & NW 7 OR 8 WINDS EXPECTED FROM"),
                       ("VIENTOS DEL N Y NW 7 A 9 EN CURSO HASTA HOY", "N & NW 7 TO 9 WINDS IN PROGRESS")):
            self.assertIn(en, traducir_en(es))


if __name__ == "__main__":
    unittest.main()
