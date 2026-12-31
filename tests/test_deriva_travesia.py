"""Una embarcación que salió y no llegó: salida, hora y velocidad inciertas. Sin red."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from fastapi.testclient import TestClient

from deriva import Ajustes, Caso, Serie, calcular, hipotesis, parametros
from deriva.travesia import Travesia
from deriva.web.servidor import app

T0 = datetime(2026, 7, 1)
A, B = (37.0, 3.0), (38.0, 3.0)           # 60 millas de mar abierto, al norte


def ruta(origen=(A, A), destino=(B, B), salida=(0, 0), nudos=(6, 6), tope=48, desvio=0):
    return Travesia(origen, destino, tuple(T0 + timedelta(hours=h) for h in salida), nudos, T0 + timedelta(hours=tope), desvio)


def paradas(n=20000, **k):
    lat, lon, t = ruta(**k).sortear(n, np.random.default_rng(1))
    return (lat - 37) * 60, (lon - 3) * 60 * np.cos(np.radians(37.5)), t / 3600


class Sorteo(unittest.TestCase):
    def test_todo_exacto(self):
        y, x, t = paradas()
        np.testing.assert_allclose(t, y / 6, atol=1e-6)            # cada milla, a su hora
        np.testing.assert_allclose(np.histogram(y, 6, (0, 60))[0] / len(y), 1 / 6, atol=0.01)
        self.assertLess(np.abs(x).max(), 1e-6)
        self.assertEqual(ruta().fin, T0 + timedelta(hours=10))

    def test_no_se_para_en_el_futuro(self):
        y, _, t = paradas(tope=5)
        self.assertLessEqual(t.max(), 5)
        self.assertAlmostEqual(y.max(), 30, delta=0.1)
        # Con salida entre 0 y 5 h, al principio de la ruta caben todas las salidas y al final casi ninguna.
        y, _, t = paradas(tope=5, salida=(0, 5))
        self.assertLessEqual(t.max(), 5)
        self.assertAlmostEqual((y < 15).mean(), 0.75, delta=0.02)

    def test_hora_y_velocidad_inciertas(self):
        y, _, t = paradas(salida=(0, 12), nudos=(5, 10))
        cerca = (y > 28) & (y < 32)
        self.assertAlmostEqual(t[cerca].min(), 3, delta=0.4)
        self.assertAlmostEqual(t[cerca].max(), 18, delta=0.5)

    def test_zonas_y_desvio(self):
        _, x, _ = paradas(origen=((37, 2.5), (37, 3.5)))
        self.assertAlmostEqual(np.ptp(x), 60 * np.cos(np.radians(37.5)), delta=0.6)
        y, x, _ = paradas(desvio=0.15)
        lejos = (y > 45) & (y < 55)
        self.assertAlmostEqual(np.median(np.abs(x[lejos])), 0.15 * 50 / 1.1774 * 0.6745, delta=0.4)
        self.assertLess(np.abs(x[y < 5]).max(), np.abs(x[lejos]).max() / 2)

    def test_no_en_tierra(self):
        lat, lon, _ = ruta(origen=((36.77, 3.48),) * 2, destino=((39.8, 3.0),) * 2, tope=200).sortear(3000, np.random.default_rng(0))   # cruza Mallorca
        from deriva.travesia import _mar
        self.assertTrue(_mar(lat, lon).all())

    def test_lo_imposible_lo_dice(self):
        for k in (dict(salida=(3, 1)), dict(salida=(50, 51)), dict(nudos=(8, 4)), dict(nudos=(0, 4)), dict(destino=(A, A)), dict(destino=((60, 3), (60, 3))), dict(desvio=2)):
            with self.assertRaises(ValueError, msg=k):
                ruta(**k)


class EnElMotor(unittest.TestCase):
    def caso(self, **k):
        a = Ajustes(metodos=("montecarlo",), particulas=1000, horizontes_h=(1, 6), error_posicion_mn=0, error_viento_kt=0, error_corriente_kt=0)
        return Caso(0, 0, T0, ("boya de deriva",), Serie.constante(0, 0), Serie.constante(90, 1), ajustes=a, travesia=ruta(**k))

    def test_deriva_desde_donde_se_paro(self):
        c = self.caso()
        r = calcular(c)
        self.assertEqual((c.t0, c.t1, c.centro), (T0, T0 + timedelta(hours=10), (37.5, 3.0)))
        n = r.nube
        # Con 1 kt al este, quien se paró al principio lleva 11 h de deriva y quien al final, 1 h.
        j = int(np.searchsorted(n.s, 11))
        y, x = (n.lat[:, j] - 37) * 60, (n.lon[:, j] - 3) * 60 * np.cos(np.radians(37.5))
        self.assertAlmostEqual(np.median(x[y < 6]), 10.5, delta=0.5)
        self.assertAlmostEqual(np.median(x[y > 54]), 1.5, delta=0.5)
        self.assertIn("Habría llegado el 01/07 10:00 UTC", r.texto())
        self.assertIn("No se supone dónde se paró", r.derrota())

    def test_la_zona_de_ahora(self):
        c = self.caso(tope=8)
        for hace, horas in ((0, (1, 6, 12, 24, 48)), (0.5, (2, 7, 13, 25, 49))):
            r = parametros._del_caso(c, "37 0.0 N 3 0.0 E", c.t1 + timedelta(hours=hace))
            self.assertEqual(r["horizontes_h"][0], horas)
            self.assertEqual(r["metodos"][0], ("montecarlo",))


class Pantalla(unittest.TestCase):
    def test_nombres(self):
        self.assertAlmostEqual(hipotesis.situar("Bourmedes")[1], 36.766, delta=0.01)
        self.assertAlmostEqual(hipotesis.situar("Boumerdès")[1], 36.766, delta=0.01)
        self.assertAlmostEqual(hipotesis.situar("Cabrera")[1], 39.15, delta=0.05)
        self.assertEqual(hipotesis.situar("Argel")[0], "Algiers")
        self.assertIsNone(hipotesis.situar("36 46 N 3 28 E")[0])
        for malo in ("Mallorca", "", "Narnia del Mar"):
            self.assertEqual(TestClient(app).get("/api/sitio", params={"texto": malo}).status_code, 422, malo)

    def test_calcular(self):
        ahora = datetime.now(timezone.utc)
        iso = lambda h: (ahora - timedelta(hours=h)).isoformat()
        caso = {"posicion": "36 46 N 3 28 E", "hora": iso(40), "objetos": ["patera"], "viento": [90, 5], "corriente": [90, 0.5], "elegir": True, "ajustes": {"particulas": 500},
                "travesia": {"origen": ["36 46 N 3 28 E", "36 55 N 3 55 E"], "destino": ["39 09 N 2 57 E"], "salida": [iso(40), iso(30)], "nudos": [4, 8], "tope": iso(0)}}
        r = TestClient(app).post("/api/calcular", json=caso)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(d["horizontes"][0]["etiqueta"], "+1 h")
        self.assertIn("Travesía de", d["derrota"])
        self.assertEqual(len(d["travesia"]["origen"]), 2)
        self.assertTrue(d["nacimiento"]["marcos"])
        caso["travesia"]["salida"] = [iso(-3)]
        self.assertEqual(TestClient(app).post("/api/calcular", json=caso).status_code, 422)

    def test_radiobaliza(self):
        caso = {"posicion": "39 00.0 N 3 00.0 E", "hora": datetime.now(timezone.utc).isoformat(), "objetos": ["radiobaliza suelta"], "viento": [90, 10], "corriente": [90, 0.5], "elegir": True, "ajustes": {"particulas": 500}}
        for baliza, mn in (({"tipo": "EPIRB", "por": "gnss"}, 0.115), ({"tipo": "ELT", "por": "doppler"}, 1.299), ({"tipo": "PLB", "por": "meosar", "error95_mn": 2}, 0.962)):
            r = TestClient(app).post("/api/calcular", json={**caso, "baliza": baliza})
            self.assertEqual(r.status_code, 200, r.text)
            d = r.json()
            f = next(x for x in d["parametros"] if x["clave"] == "error_posicion_mn")
            self.assertAlmostEqual(d["caso"]["error_posicion"], mn, delta=0.002)
            self.assertEqual((f["a_mano"], f["luz"]), (False, "buena"))
            self.assertIn(baliza["tipo"], f["motivo"])
            self.assertTrue(any("puede ir suelta" in a for a in d["avisos"]))


if __name__ == "__main__":
    unittest.main()
