"""Pantalla del motor de deriva. python -m unittest tests.test_deriva_web"""
import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from unittest import mock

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
        with mock.patch("deriva.oleaje.bajar", lambda *_: None):
            r = self.web.post("/api/desplegar", json=plan)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["ola"], {"fuente": None, "faltan": True})
        con_ola = self.web.post("/api/desplegar", json={**plan, "ola_m": 2}).json()
        self.assertLess(con_ola["pos"], r.json()["pos"])
        self.assertEqual([(u["ola"], u["factores"][0]) for u in con_ola["unidades"]], [(2, 0.25)] * 2)
        self.assertEqual(self.web.post("/api/desplegar", json={**plan, "ola_m": -1}).status_code, 422)
        self.assertTrue(0 < r.json()["pos"] < r.json()["poc"] <= 1)
        self.assertIn("SRU Track Vertices", r.json()["srutxt"])
        self.assertEqual(len(self.web.post("/api/llegadas", json={"zona": plan["zona"], "unidades": flota}).json()), 11)
        r = self.web.post("/api/desplegar", json={**plan, "objetos": ["lancha"], "ola_m": 0})
        self.assertEqual(r.status_code, 422)
        self.assertIn("ancho de barrido", r.json()["error"])

    def test_accion(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        zona = [[39.18, 2.38], [39.16, 2.43], [39.10, 2.40], [39.12, 2.35]]
        u = {"nombre": "Helimer", "tipo": "helicoptero", "altura_m": 150, "horas": horas, "puntos": zona, "vertices": zona, "busqueda_kt": 60, "separacion": 0.1, "barrido": 0.1,
             "cobertura": 1, "area": 9, "poc": 0.5, "pod": 0.8, "pos": 0.4}
        p = {"caso": "Prueba", "objetos": ["persona"], "lkp": [39.17, 2.33], "inicio": CASO["hora"], "aviso": CASO["hora"], "instante": "2026-12-30T11:00Z",
             "zona": {"nombre": "Prioritaria", "vertices": zona, "largo": 4, "ancho": 3, "eje": 113, "area": 12}, "unidades": [u], "poc": 0.5, "pos": 0.4}
        for cambio in ({}, {"solo": "Helimer"}, {"hasta": [39.3, 2.4], "ultima": "2026-12-30T09:00Z", "simulacion": False, "campos": {"canal": "x" * 300}}):
            r = self.web.post("/api/accion", json={**p, **cambio})
            self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"), cambio)
        for cambio, texto in (({"solo": "Otra"}, "Otra"), ({"objetos": ["submarino"]}, "submarino"), ({"unidades": []}, "unidades"), ({"campos": {"nada": "x"}}, "campos"),
                              ({"unidades": [{**u, "horas": {**horas, "fin": None}}]}, "horas")):
            r = self.web.post("/api/accion", json={**p, **cambio})
            self.assertEqual(r.status_code, 422, cambio)
            self.assertIn(texto, r.json()["error"])

    def test_informes(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        s = {"caso": "Prueba", "despliegue": "1", "unidad": "Helimer", "zona": "Prioritaria", "objetos": ["persona"], "plan": horas, "real": horas, "hecho": 0.8,
             "busqueda_kt": 90, "barrido_mn": 0.1, "area_mn2": 15, "cobertura": 1, "poc": 0.5, "pod": 0.79, "ideal": True}
        with mock.patch("deriva.web.informes._ahora", lambda: datetime(2026, 12, 31, 12)):
            c = self.web.post("/api/cierres", json={"salidas": [s]}).json()
            self.assertEqual([(x["tipo"], x["nombre"], x["cerrada"]) for x in c], [("dia", "Día completo", True), ("guardia", "Mañana", True)])
            for ventana in (None, c[0]["clave"], c[1]["clave"]):
                r = self.web.post("/api/informe", json={"salidas": [s], "ventana": ventana})
                self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
            self.assertEqual(self.web.post("/api/informe", json={"salidas": [s], "ventana": "otra"}).status_code, 422)
            r = self.web.post("/api/informe", json={"salidas": [{**s, "real": {**horas, "regreso": "2026-12-30T08:00Z"}}]})
            self.assertIn("orden", r.json()["error"])

    def test_reporte(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        zona = [[39.18, 2.38], [39.16, 2.43], [39.10, 2.40], [39.12, 2.35]]
        contexto = {"tipo": "helicoptero", "lkp": [39.17, 2.33], "inicio": CASO["hora"], "aviso": CASO["hora"], "instante": "2026-12-30T11:00Z", "ola": 1.2,
                    "zona": {"nombre": "Prioritaria", "vertices": zona, "largo": 4, "ancho": 3, "eje": 113, "area": 12}, "tiempo": [{"hora": "2026-12-30T10:00Z", "viento_desde": 270, "viento_kt": 15}]}
        s = {"caso": "Prueba", "despliegue": "1", "unidad": "Helimer", "zona": "Prioritaria", "objetos": ["persona"], "plan": horas, "real": horas, "hecho": 0.8,
             "busqueda_kt": 90, "barrido_mn": 0.1, "area_mn2": 15, "cobertura": 1, "poc": 0.5, "pod": 0.79, "ideal": True, "vertices": zona, "puntos": zona, "contexto": contexto}
        with mock.patch("deriva.web.reportes._ahora", lambda: datetime(2026, 12, 31, 12)):
            r = self.web.post("/api/reporte", json={"salidas": [s]})
            self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
            t = self.web.post("/api/reporte", json={"salidas": [s], "formato": "texto", "numero": 3, "estado": "suspendido"}).json()["texto"]
            self.assertIn("N.º 3 · FINAL", t)
            self.assertIn("80 % de su zona", t)
            for cambio, texto in (({"salidas": [{**s, "contexto": None}]}, "registrarla"), ({"salidas": [s, {**s, "caso": "Otro"}]}, "un solo caso"), ({"salidas": [s], "estado": "x"}, "Estado")):
                r = self.web.post("/api/reporte", json=cambio)
                self.assertEqual(r.status_code, 422)
                self.assertIn(texto, r.json()["error"])
            # Lo registrado para el caso no estorba a los informes de guardia.
            self.assertEqual(self.web.post("/api/informe", json={"salidas": [s]}).status_code, 200)

    def test_caso_completo(self):
        r = self.web.post("/api/calcular", json={**CASO, "ajustes": {"particulas": 500, "horizontes_h": [6, 24]}})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual([h["etiqueta"] for h in d["horizontes"]], ["+6 h", "+24 h"])
        self.assertEqual(d["horizontes"][0]["instante"], "2026-12-30T14:00:00Z")
        self.assertEqual(len(d["horizontes"][0]["flechas"]), 49)
        self.assertAlmostEqual(d["horizontes"][0]["flechas"][0][2], 270)
        campo, pista = d["campo"], d["pista"]
        self.assertEqual((campo["tiempos"][0], campo["tiempos"][-1]), ("2026-12-30T08:00:00Z", "2026-12-31T08:00:00Z"))
        self.assertEqual({len(v) for v in campo["valores"]}, {len(campo["lats"]) * len(campo["lons"])})
        self.assertIn([20.0, 0.0, 0.3, 0.0], campo["valores"][0])
        # Viento del oeste y corriente al este: la nube se va hacia el este y se abre.
        self.assertEqual(pista[0][0], "2026-12-30T08:00:00Z")
        self.assertGreater(pista[-1][2], pista[0][2] + 0.1)
        self.assertGreater(pista[-1][3], pista[0][3])
        for h in d["horizontes"]:
            self.assertEqual([z["capa"] for z in h["zonas"]], ["prioritaria", "amplia", "iamsar"])
            raiz = ET.fromstring(h["gpx"])
            ns = {"g": "http://www.topografix.com/GPX/1/1"}
            self.assertEqual(len(raiz.findall("g:rte", ns)), 3)
            self.assertEqual(len(raiz.find("g:rte", ns).findall("g:rtept", ns)), 5)


if __name__ == "__main__":
    unittest.main()
