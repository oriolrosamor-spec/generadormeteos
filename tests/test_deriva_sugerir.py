"""Qué unidades se sugieren y las preguntas a Claude, con un programa de mentira. python -m unittest tests.test_deriva_sugerir"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from fastapi.testclient import TestClient

from deriva.areas import Relieve, Zona
from deriva.despliegue import Encargo
from deriva.sugerir import AEREAS, MAXIMO, elegir
from deriva.unidades import FLOTA
from deriva.web import claude
from deriva.web.servidor import app

T = datetime(2026, 7, 1, 6, 0)


def momento(horas, lat=39.05, lon=2.95, lado=0.4):
    y, x = np.meshgrid(np.linspace(-3, 3, 60), np.linspace(-3, 3, 60), indexing="ij")
    d = np.exp(-(x ** 2 + y ** 2) / 2)
    mn2 = (lado * 60 / 60) ** 2 * np.cos(np.radians(lat))
    r = Relieve(lat - lado / 2, lat + lado / 2, lon - lado / 2, lon + lado / 2, 0, d / d.sum() / mn2)
    return Zona(lat, lon, 12, 12, 0, 0.5), T + timedelta(hours=horas), r, 5, None, None


class Unidades(unittest.TestCase):
    def setUp(self):
        self.encargos = [Encargo(u) for u in FLOTA]

    def test_cada_una_suma(self):
        r = elegir(self.encargos, [momento(6), momento(12)], T)
        sube = [s for _, s in r["elegidas"]]
        self.assertEqual(r["horizonte"], 0)
        self.assertTrue(1 <= len(sube) <= MAXIMO)
        refuerzos = sube[r["primeras"] if isinstance(r["primeras"], int) else len(r["primeras"]):]      # delante va la primera respuesta
        self.assertEqual(refuerzos, sorted(refuerzos, reverse=True))
        self.assertAlmostEqual(sum(sube), r["pos"])
        for tipo in ("helicoptero", "avion"):
            self.assertLessEqual(sum(FLOTA[i].tipo == tipo for i, _ in r["elegidas"]), AEREAS)
        self.assertEqual(len(r["fuera"]) + len(sube), len(FLOTA))

    def test_si_no_llegan_al_primero_pasa_al_siguiente(self):
        lentas = [Encargo(u) for u in FLOTA if u.nombre == "María Zambrano"]
        r = elegir(lentas, [momento(0.1, 38.2, 1.2), momento(12, 38.2, 1.2)], T)
        self.assertEqual(r["horizonte"], 1)
        self.assertIsNone(elegir(lentas, [momento(0.1, 38.2, 1.2)], T))


class Claude(unittest.TestCase):
    H = {"titulo": "Cayó al salir", "porque": "Es lo que cuadra", "posicion": "5 millas al sur de Cabrera", "hora_utc": "2026-07-01T06:00", "hora_hasta_utc": None, "objetos": ["Persona"], "hacia_atras": False, "dudas": []}

    def preguntar(self, respuesta, texto="MOB 5 millas al sur de Cabrera", codigo=0):
        """Con un programa de mentira que contesta `respuesta` y apunta lo que recibe."""
        with tempfile.TemporaryDirectory() as d:
            falso = Path(d, "claude")
            falso.write_text(f"#!{sys.executable}\nimport json, os, sys\nopen({str(Path(d, 'visto'))!r}, 'w').write(json.dumps([sys.argv[1:], sys.stdin.read(), 'ANTHROPIC_API_KEY' in os.environ]))\n"
                             f"print({json.dumps(respuesta)!r})\nsys.exit({codigo})\n")
            falso.chmod(0o755)
            with mock.patch.object(claude, "_programa", lambda: str(falso)), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
                r = TestClient(app).post("/api/claude/hipotesis", json={"turnos": [{"de": "persona", "texto": texto}]})
            return r, json.loads(Path(d, "visto").read_text())

    def una(self, texto="MOB 5 millas al sur de Cabrera", **cambios):
        r, _ = self.preguntar({"is_error": False, "structured_output": {"hipotesis": [{**self.H, **cambios}]}}, texto)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["hipotesis"][0]

    def test_respuesta_detallada(self):
        """Con «verbose» puesto en Claude, la respuesta viene al final de una lista."""
        r, _ = self.preguntar([{"type": "system"}, {"type": "result", "is_error": False, "structured_output": {"hipotesis": [self.H]}}])
        self.assertEqual(len(r.json()["hipotesis"]), 1)
        for raro in ([], [1], "x", 3):
            self.assertEqual(self.preguntar(raro)[0].status_code, 422)

    def test_sin_duplicar_el_motor(self):
        """En Mac, duplicar el motor mata lo que se lanza: ni la pregunta ni la comprobación pueden pasar por ahí."""
        with mock.patch("subprocess._fork_exec", side_effect=AssertionError("se ha duplicado")):
            r, _ = self.preguntar({"is_error": False, "structured_output": {"hipotesis": [self.H]}})
            self.assertEqual(r.status_code, 200, r.text)
            with mock.patch.object(claude, "_programa", lambda: "/bin/true"):
                self.assertTrue(TestClient(app).get("/api/claude/estado").json()["dentro"])

    def test_muerte_sin_palabras(self):
        with tempfile.TemporaryDirectory() as d:
            falso = Path(d, "claude")
            falso.write_text("#!/bin/sh\nkill -9 $$\n")
            falso.chmod(0o755)
            with mock.patch.object(claude, "_programa", lambda: str(falso)):
                r = TestClient(app).post("/api/claude/hipotesis", json={"turnos": [{"de": "persona", "texto": "Prueba"}]})
        self.assertIn("(código -9)", r.json()["error"])

    def test_fallos_de_claude(self):
        """Sesión caducada: se dice que hay que entrar. Y a Claude no le llegan las librerías del motor ni las claves."""
        with tempfile.TemporaryDirectory() as d:
            falso = Path(d, "claude")
            for sale, empieza in (('{"is_error": true, "result": "OAuth token has expired"}', "Hay que volver a entrar"), ('{"is_error": true, "result": "Overloaded"}', "Claude no ha podido"), ("", "Claude no ha podido")):
                falso.write_text(f"#!/bin/sh\nenv > {d}/entorno\ncat > /dev/null\necho '{sale}'\n")
                falso.chmod(0o755)
                with mock.patch.object(claude, "_programa", lambda: str(falso)), mock.patch.dict(os.environ, {"DYLD_FALLBACK_LIBRARY_PATH": "x", "UV_CACHE_DIR": "x", "ANTHROPIC_API_KEY": "x"}):
                    r = TestClient(app).post("/api/claude/hipotesis", json={"turnos": [{"de": "persona", "texto": "Prueba"}]})
                self.assertEqual(r.status_code, 422)
                self.assertTrue(r.json()["error"].startswith(empieza), r.json())
                self.assertNotRegex(Path(d, "entorno").read_text(), "DYLD_|UV_CACHE|ANTHROPIC_API_KEY")

    def test_pregunta_y_comprueba(self):
        r, (orden, dicho, clave) = self.preguntar({"is_error": False, "structured_output": {"hipotesis": [self.H]}})
        c = r.json()["hipotesis"][0]["campos"]
        self.assertEqual((c["posicion"], c["hora"], c["objetos"]), ("39°03.3'N 002°56.7'E", "2026-07-01T06:00", ["persona"]))
        self.assertFalse(clave)                                    # nunca con una clave de API que hubiera puesta
        self.assertEqual(orden[orden.index("--tools") + 1], "")
        self.assertNotIn("Cabrera", " ".join(orden))               # el caso no se ve en la lista de procesos
        self.assertIn("Cabrera", dicho)

    def test_lo_que_no_cuadra_no_se_pone(self):
        self.assertNotIn("hora", self.una(hora_utc="2099-01-01T00:00")["campos"])
        self.assertNotIn("objetos", self.una(objetos=["ovni"])["campos"])
        h = self.una(posicion="3 millas al sur de Punta Inventada")
        self.assertNotIn("posicion", h["campos"])
        self.assertIn("no conozco", h["dudas"][0])
        self.assertIn("compruébalas", self.una(posicion="38 00 N 2 00 E")["dudas"][0])
        self.assertEqual(self.una(texto="MOB en 38 00 N 2 00 E", posicion="38 00 N 2 00 E")["dudas"], [])

    def test_conversacion_y_travesia(self):
        r, _ = self.preguntar({"is_error": False, "structured_output": {"mensaje": "Me falta la hora", "preguntas": ["¿Cuándo salió?"], "hipotesis": []}})
        self.assertEqual(r.json(), {"mensaje": "Me falta la hora", "preguntas": ["¿Cuándo salió?"], "hipotesis": []})
        ruta = {"origen": ["Dellys", "Boumerdès"], "destino": ["Cabrera"], "salida_utc": ["2026-07-01T20:00", "2026-07-02T04:00"], "nudos": [8, 5]}
        c = self.una(posicion=None, hora_utc=None, objetos=["patera"], travesia=ruta)["campos"]
        self.assertEqual(c["travesia"], {"origen": ["Dellys", "Boumerdès"], "destino": ["Cabrera"], "salida": ["2026-07-01T20:00", "2026-07-02T04:00"], "nudos": ["5", "8"]})
        h = self.una(posicion=None, hora_utc=None, travesia={**ruta, "destino": ["Narnia"], "salida_utc": []})
        self.assertTrue(any("Narnia" in d for d in h["dudas"]) and "Falta cuándo salió" in h["dudas"])
        self.assertEqual(TestClient(app).post("/api/claude/hipotesis", json={"turnos": [{"de": "claude", "texto": "x"}]}).status_code, 422)

    def test_si_falla_lo_dice(self):
        r, _ = self.preguntar({"is_error": True, "result": "Not logged in"}, codigo=1)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Not logged in", r.json()["error"])
        with mock.patch.object(claude, "_programa", lambda: None):
            self.assertEqual(TestClient(app).get("/api/claude/estado").json(), {"instalado": False, "dentro": False})
        self.assertEqual(TestClient(app).post("/api/claude/preparar", json={}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
