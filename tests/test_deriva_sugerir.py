"""Qué unidades se sugieren y el puente con Claude, con la extensión de verdad. python -m unittest tests.test_deriva_sugerir"""
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from fastapi.testclient import TestClient

from deriva.areas import Relieve, Zona
from deriva.despliegue import Encargo
from deriva.sugerir import AEREAS, MAXIMO, elegir
from deriva.unidades import FLOTA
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
        self.assertEqual(sube, sorted(sube, reverse=True))
        self.assertAlmostEqual(sum(sube), r["pos"])
        self.assertLessEqual(sum(FLOTA[i].aerea for i, _ in r["elegidas"]), AEREAS)
        self.assertEqual(len(r["fuera"]) + len(sube), len(FLOTA))

    def test_si_no_llegan_al_primero_pasa_al_siguiente(self):
        lentas = [Encargo(u) for u in FLOTA if u.nombre == "María Zambrano"]
        r = elegir(lentas, [momento(0.1, 38.2, 1.2), momento(12, 38.2, 1.2)], T)
        self.assertEqual(r["horizonte"], 1)
        self.assertIsNone(elegir(lentas, [momento(0.1, 38.2, 1.2)], T))


class Claude(unittest.TestCase):
    H = {"titulo": "Cayó al salir", "porque": "Es lo que cuadra", "posicion": "39 10 N 2 20 E", "hora_utc": "2026-07-01T06:00", "objetos": ["Persona"], "dudas": ["¿Chaleco?"]}

    def setUp(self):
        self.web = TestClient(app)

    def test_ida_y_vuelta(self):
        id_ = self.web.post("/api/claude/caso", json={"texto": "MOB hace 2 horas"}).json()["id"]
        self.assertIsNone(self.web.get(f"/api/claude/propuesta/{id_}").json()["propuesta"])
        leido = self.web.get("/api/claude/caso").json()
        self.assertEqual((leido["id"], leido["texto"]), (id_, "MOB hace 2 horas"))
        hace = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        h = {**self.H, "hora_utc": hace}
        for malo, dice in (({"posicion": "por ahí"}, ""), ({"hora_utc": "2099-01-01T00:00"}, "futura"), ({"objetos": ["ovni"]}, "desconocido"), ({"hora_hasta_utc": "2020-01-01T00:00"}, "posterior")):
            r = self.web.post("/api/claude/propuesta", json={"id": id_, "hipotesis": [{**h, **malo}]})
            self.assertEqual(r.status_code, 422)
            self.assertIn(dice, r.json()["error"])
        self.assertEqual(self.web.post("/api/claude/propuesta", json={"id": id_, "hipotesis": [h]}).status_code, 200)
        c = self.web.get(f"/api/claude/propuesta/{id_}").json()["propuesta"][0]["campos"]
        self.assertEqual((c["posicion"], c["hora"], c["objetos"]), ("39°10.0'N 002°20.0'E", hace, ["persona"]))
        self.web.post("/api/claude/caso", json={"texto": "otro"})
        self.assertEqual(self.web.post("/api/claude/propuesta", json={"id": id_, "hipotesis": [h]}).status_code, 422)

    @unittest.skipUnless(shutil.which("node"), "hace falta node")
    def test_la_extension(self):
        import tempfile
        import uvicorn
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        servidor = uvicorn.Server(uvicorn.Config(app, port=puerto, log_level="error", lifespan="off"))
        hilo = threading.Thread(target=servidor.run, daemon=True)
        hilo.start()
        while not servidor.started:
            time.sleep(0.05)
        with tempfile.TemporaryDirectory() as d:
            zipfile.ZipFile(io.BytesIO(self.web.get("/api/claude/extension").content)).extractall(d)
            m = json.loads(Path(d, "manifest.json").read_text())
            self.assertTrue(Path(d, m["server"]["entry_point"]).exists())
            p = subprocess.Popen(["node", str(Path(d, m["server"]["entry_point"]))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={**os.environ, "GARBI_PUERTO": str(puerto)})

            def pide(metodo, **params):
                p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}) + "\n")
                p.stdin.flush()
                return json.loads(p.stdout.readline())["result"]
            try:
                self.assertEqual(pide("initialize", protocolVersion="2025-06-18")["serverInfo"]["name"], "garbi")
                self.assertEqual([t["name"] for t in pide("tools/list")["tools"]], [t["name"] for t in m["tools"]])
                id_ = self.web.post("/api/claude/caso", json={"texto": "MOB 5 millas al sur de Cabrera"}).json()["id"]
                self.assertEqual(json.loads(pide("tools/call", name="leer_hipotesis", arguments={})["content"][0]["text"])["id"], id_)
                sitio = json.loads(pide("tools/call", name="situar", arguments={"texto": "5 millas al sur de Cabrera"})["content"][0]["text"])
                self.assertIn("39°03", sitio["posicion"])
                self.assertTrue(pide("tools/call", name="proponer_hipotesis", arguments={"id": id_, "hipotesis": [{**self.H, "objetos": ["ovni"]}]})["isError"])
                h = {**self.H, "hora_utc": "2020-01-01T00:00"}
                self.assertNotIn("isError", pide("tools/call", name="proponer_hipotesis", arguments={"id": id_, "hipotesis": [h]}))
                self.assertEqual(self.web.get(f"/api/claude/propuesta/{id_}").json()["propuesta"][0]["titulo"], h["titulo"])
            finally:
                p.stdin.close()
                p.wait(5)
                p.stdout.close()
                servidor.should_exit = True
                hilo.join(5)


if __name__ == "__main__":
    unittest.main()
