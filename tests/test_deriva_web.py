"""Pantalla del motor de deriva. python -m unittest tests.test_deriva_web"""
import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if any(importlib.util.find_spec(m) is None for m in ("opendrift", "fastapi", "httpx")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt httpx")

from fastapi.testclient import TestClient

from deriva.geo import leer_posicion
from deriva.web.servidor import app

CASO = {"posicion": "38 30 N 5 30 E", "hora": "2026-12-30T08:00Z", "objetos": ["persona"], "viento": [270, 20],
        "corriente": [90, 0.3]}


class Posicion(unittest.TestCase):
    def test_formatos(self):
        for texto in ("39 10.0 N 002 20.0 E", "39 10 2 20", "39°10,0'N 002°20,0'E", "N 39 10 E 2 20", "N39°10' E2°20'",
                      "39 10 00 N, 2 20 00 E", "39 10.0N / 2 20.0E", "39.1666667 2.3333333", "39,1666667 2,3333333",
                      "39.1666667, 2.3333333", "39.1666667,2.3333333"):
            lat, lon = leer_posicion(texto)
            self.assertAlmostEqual(lat, 39 + 1 / 6, places=5, msg=texto)
            self.assertAlmostEqual(lon, 2 + 1 / 3, places=5, msg=texto)
        self.assertEqual(leer_posicion("36 30 N 6 30 W"), (36.5, -6.5))

    def test_lo_dudoso_se_rechaza(self):
        for texto in ("", "39", "39 10 2", "2 20 E 39 10 N", "39,5,2,6", "95 0 2 0", "39 10 N 2 20", "Palma"):
            with self.assertRaises(ValueError, msg=texto):
                leer_posicion(texto)


class Servidor(unittest.TestCase):
    def setUp(self):
        self.web = TestClient(app)

    def test_paginas(self):
        for ruta in ("/", "/app.js", "/estilo.css", "/leaflet/leaflet.js", "/api/objetos"):
            self.assertEqual(self.web.get(ruta).status_code, 200, ruta)
        self.assertEqual(self.web.get("/", headers={"host": "otro.example"}).status_code, 400)

    def test_errores_legibles(self):
        for cambio, texto in (({"posicion": "Palma"}, "Posición"), ({"objetos": ["submarino"]}, "submarino"),
                              ({"objetos": []}, "objetos"), ({"hora": "ayer"}, "hora"),
                              ({"ajustes": {"particulas": 5}}, "particulas"), ({"ajustes": {"nada": 1}}, "nada"),
                              ({"ajustes": {"particulas": "x"}}, "ajuste")):
            r = self.web.post("/api/calcular", json={**CASO, **cambio})
            self.assertEqual(r.status_code, 422, cambio)
            self.assertIn(texto, r.json()["error"])

    def test_desplegar(self):
        flota = self.web.get("/api/unidades").json()["flota"]
        self.assertEqual(len(flota), 11)
        d = self.web.post("/api/calcular", json={**CASO, "posicion": "39 10 N 2 20 E", "ajustes": {"particulas": 300, "horizontes_h": [6]}}).json()
        h = d["horizontes"][0]
        plan = {"zona": h["zonas"][0], "unidades": flota[:1] + flota[3:4], "instante": h["instante"], "aviso": CASO["hora"], "viento_kt": 20,
                "objetos": d["objetos"], "relieve": h["relieve"], "caso": d["caso"]}
        r = self.web.post("/api/desplegar", json=plan)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(0 < r.json()["pos"] < r.json()["poc"] <= 1)
        self.assertIn("SRU Track Vertices", r.json()["srutxt"])
        self.assertEqual(len(self.web.post("/api/llegadas", json={"zona": plan["zona"], "unidades": flota}).json()), 11)
        r = self.web.post("/api/desplegar", json={**plan, "objetos": ["lancha"]})
        self.assertEqual(r.status_code, 422)
        self.assertIn("ancho de barrido", r.json()["error"])

    def test_caso_completo(self):
        r = self.web.post("/api/calcular", json={**CASO, "ajustes": {"particulas": 500, "horizontes_h": [6, 24]}})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual([h["etiqueta"] for h in d["horizontes"]], ["+6 h", "+24 h"])
        self.assertEqual(d["horizontes"][0]["instante"], "2026-12-30T14:00:00Z")
        self.assertEqual(len(d["horizontes"][0]["flechas"]), 49)
        self.assertAlmostEqual(d["horizontes"][0]["flechas"][0][2], 270)
        self.assertEqual((d["ambiente"][0][0], d["ambiente"][-1][0]), ("2026-12-30T08:00:00Z", "2026-12-31T08:00:00Z"))
        for _, viento, corriente in d["ambiente"]:
            self.assertAlmostEqual(viento[0], 270)
            self.assertAlmostEqual(corriente[1], 0.3)
        for h in d["horizontes"]:
            self.assertEqual([z["capa"] for z in h["zonas"]], ["prioritaria", "amplia", "iamsar"])
            raiz = ET.fromstring(h["gpx"])
            ns = {"g": "http://www.topografix.com/GPX/1/1"}
            self.assertEqual(len(raiz.findall("g:rte", ns)), 3)
            self.assertEqual(len(raiz.find("g:rte", ns).findall("g:rtept", ns)), 5)


if __name__ == "__main__":
    unittest.main()
