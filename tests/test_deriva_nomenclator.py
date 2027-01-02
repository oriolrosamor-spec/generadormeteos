import unittest

from fastapi.testclient import TestClient

from deriva import hipotesis, nomenclator
from deriva.web.servidor import app


class Nomenclator(unittest.TestCase):
    def test_toda_la_costa(self):
        for texto, lat, lon in (("portocolom", 39.42, 3.26), ("Ciutadella", 40.0, 3.84), ("puerto de alicante", 38.33, -0.48), ("Dénia", 38.84, 0.11), ("dellys", 36.91, 3.91),
                                ("Argel", 36.73, 3.09), ("puerto de dellys", 36.91, 3.92), ("Philippeville", 36.88, 6.91), ("puerto de las palmas", 28.14, -15.42), ("playa de la concha", 43.3, -2.0)):
            self.assertTrue(any(abs(x["lat"] - lat) < .1 and abs(x["lon"] - lon) < .1 for x in nomenclator.buscar(texto, 30)), texto)

    def test_los_repetidos_dicen_de_donde(self):
        r = nomenclator.buscar("cala blanca")
        self.assertGreater(len({x["junto"] for x in r if x["nombre"] == "Cala Blanca"}), 2)
        self.assertEqual(nomenclator.buscar("a"), [])
        self.assertEqual(nomenclator.buscar("de la"), [])

    def test_lo_elegido_se_entiende_y_no_es_ambiguo(self):
        nombre, lat, lon = hipotesis.situar("Cala Blanca · 39 58.0 N 003 50.0 E")
        self.assertEqual(nombre, "Cala Blanca")
        self.assertAlmostEqual(lat, 39.9667, 3)
        self.assertEqual(hipotesis.situar("Dénia")[0], "Dénia")
        with self.assertRaisesRegex(ValueError, "varios sitios"):
            hipotesis.situar("San Juan")
        self.assertAlmostEqual(hipotesis.situar("Cabo de Gata")[1], 36.72, 1)      # hay varios, pero se piensa en el de Almería
        with self.assertRaisesRegex(ValueError, "No conozco"):
            hipotesis.situar("Villaconejos del Mar")

    def test_web(self):
        web = TestClient(app)
        self.assertEqual(web.get("/api/nomenclator", params={"texto": "portocol"}).json()[0]["tipo"], "puerto")
        d = web.get("/api/nomenclator/mapa", params={"sur": 39.3, "norte": 39.5, "oeste": 3.1, "este": 3.4, "tipos": "puerto,playa,nada"}).json()
        self.assertEqual({x["tipo"] for x in d["lugares"]}, {"puerto", "playa"})
        self.assertLess(web.get("/api/nomenclator/cerca", params={"lat": 39.42, "lon": 3.27}).json()["millas"], 1)
        self.assertIsNone(web.get("/api/nomenclator/cerca", params={"lat": 38.3, "lon": 5.5}).json())


if __name__ == "__main__":
    unittest.main()
