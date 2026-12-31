"""Del caso contado con palabras a los campos. python -m unittest tests.test_deriva_hipotesis"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from deriva.geo import leer_posicion
from deriva.hipotesis import buscar_lugar, leer
from deriva.unidades import distancia

AHORA = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)      # 21:00 local


def campos(t):
    return leer(t, AHORA)["campos"]


class Posicion(unittest.TestCase):
    def test_escrita(self):
        for t in ("MOB en 39 10.0 N 002 20.0 E", "en 39º10,0'N 2º20'E a las 18", "en 39 10 norte 2 20 este", "persona, 39.16667, 2.33333, hace 1 hora"):
            self.assertLess(distancia([leer_posicion(campos(t)["posicion"]), (39 + 1 / 6, 2 + 1 / 3)]), 0.1, t)

    def test_desde_un_sitio(self):
        cabo = buscar_lugar("cabo de Formentor")[1:]
        for t, mn in (("3 mn al norte del cabo Formentor", 3), ("a 3 millas del cabo Formentor al norte.", 3), ("5,556 km al norte del cabo Formentor", 3), ("a una milla al norte del cabo Formentor", 1)):
            p = leer_posicion(campos(t)["posicion"])
            self.assertAlmostEqual(distancia([cabo, p]), mn, delta=0.1, msg=t)
            self.assertGreater(p[0], cabo[0], t)
        self.assertEqual(campos("3 mn al norte de Formentor")["navegacion"], "visual")

    def test_si_duda_pregunta(self):
        for t, dice in (("5 millas al sur de cabo Blanco", "varios sitios"), ("5 millas al sur de Menorca", "muy grande"), ("frente a Andratx", "distancia y rumbo"),
                        ("3 millas al sur de Punta Inventada", "no conozco"), ("39 10 N 2 20 E y luego 39 20 N 2 30 E", "más de una"), ("cayó al agua", "Posición")):
            d = leer(t, AHORA)
            self.assertNotIn("posicion", d["campos"], t)
            self.assertIn(dice, " ".join(d["falta"]), t)


class Hora(unittest.TestCase):
    def test_local_y_utc(self):
        for t, sale in (("a las 17:30", "2026-12-31T16:30"), ("a las 17:30 UTC", "2026-12-31T17:30"), ("visto 17:30z", "2026-12-31T17:30"), ("a las 5 de la tarde", "2026-12-31T16:00"),
                        ("hace 2 horas", "2026-12-31T18:00"), ("hace hora y media", "2026-12-31T18:30"), ("hace 20 minutos", "2026-12-31T19:40"), ("a las 23:00", "2026-12-30T22:00"),
                        ("ayer a las 10", "2026-12-30T09:00"), ("30/12 a las 21:00", "2026-12-30T20:00"), ("el 2 de julio a las 12", "2026-07-02T10:00"),
                        ("visto a las 12:00, avisan a las 14:00", "2026-12-31T11:00")):
            self.assertEqual(campos(t).get("hora"), sale, t)

    def test_margen(self):
        c = campos("cayó ayer entre las 22 y las 23:30")
        self.assertEqual((c["hora"], c["hora_hasta"]), ("2026-12-30T21:00", "2026-12-30T22:30"))
        c = campos("entre las 23 y la 1")
        self.assertEqual((c["hora"], c["hora_hasta"]), ("2026-12-30T22:00", "2026-12-31T00:00"))

    def test_sin_adivinar(self):
        for t in ("a las 12:00 y a las 14:00", "31/12 a las 23:30", "30/02 a las 12", "cayó al agua"):
            self.assertNotIn("hora", campos(t), t)


class Objeto(unittest.TestCase):
    def test_objetos(self):
        for t, sale in (("hombre al agua con chaleco", ["persona con chaleco, consciente"]), ("persona al agua sin chaleco", ["persona"]), ("MOB, no se sabe si llevaba chaleco", ["persona", "persona con chaleco, consciente"]),
                        ("tripulante cayó de un velero", ["persona"]), ("velero con dos personas a la deriva", ["velero"]), ("patera con 15 personas", ["patera"]), ("zodiac volcada", ["lancha volcada"]),
                        ("no es una patera, es un kayak", ["kayak"]), ("buceador", ["persona con neopreno"]), ("algo flota", None)):
            self.assertEqual(campos(t).get("objetos"), sale, t)

    def test_sentido(self):
        self.assertTrue(campos("aparece un kayak, ¿de dónde vino?")["hacia_atras"])
        self.assertFalse(campos("kayak a la deriva")["hacia_atras"])


if __name__ == "__main__":
    unittest.main()
