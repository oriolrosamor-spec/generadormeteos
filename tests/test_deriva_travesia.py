"""Una embarcación que salió y no llegó: salida, hora y velocidad inciertas. Sin red."""
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from fastapi.testclient import TestClient

from deriva import Ajustes, Caso, Serie, calcular, hipotesis, parametros
from deriva import montecarlo
from deriva.caso import Conjunto
from deriva.objetos import propiedades
from deriva.travesia import Travesia, faros
from deriva.web.servidor import app

T0 = datetime(2026, 7, 1)
A, B = (37.0, 3.0), (38.0, 3.0)           # 60 millas de mar abierto, al norte


def ruta(origen=(A, A), destino=(B, B), salida=(0, 0), nudos=(6, 6), tope=48, desvio=0, gobierno="gps"):
    return Travesia(origen, destino if isinstance(destino[0][0], tuple) else (destino,), tuple(T0 + timedelta(hours=h) for h in salida), nudos, T0 + timedelta(hours=tope), gobierno, desvio)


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

    def test_varios_destinos(self):
        c = (38.0, 4.0)
        y, x, _ = paradas(destino=((B, B), (c, c)))
        self.assertAlmostEqual((x > 1).mean(), 0.5, delta=0.02)               # la mitad, a cada uno
        self.assertAlmostEqual(float(np.max(x / np.maximum(y, 1e-9))), np.cos(np.radians(37.5)), delta=0.01)
        t = ruta(destino=((B, B), (c, c)))
        self.assertIn("hacia 2 destinos posibles", t.texto())
        self.assertEqual(len(t.traza(lambda t, a, b: (0 * a, 0 * a))), 2)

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
        self.assertIn("Llegada estimada: el 01/07 10:00 UTC", r.texto())
        self.assertIn("Punto de parada desconocido", r.derrota())

    def test_a_rumbo_la_empuja_el_mar(self):
        c = self.caso(gobierno="rumbo")
        r = calcular(c)
        n = r.nube
        # 1 kt al este desde que sale, navegando o parada: a las 11 h todas están 11 millas al este de su ruta.
        j = int(np.searchsorted(n.s, 11))
        x = (n.lon[:, j] - 3) * 60 * np.cos(np.radians(37.5))
        self.assertAlmostEqual(np.median(x), 11, delta=0.2)
        self.assertLess(x.std(), 0.3)
        self.assertIn("el arrastre es de 10 mn hacia el 090°", r.derrota())
        self.assertAlmostEqual(r.traza[0][0][-1][0], 38, delta=0.02)
        self.assertIsNone(calcular(self.caso()).traza)

    def test_cada_una_navega_y_deriva_en_su_modelo(self):
        c = replace(self.caso(gobierno="rumbo"), corriente=Conjunto((Serie.constante(90, 0), Serie.constante(90, 2)), (1, 1)))
        nube = []
        montecarlo.calcular(c, nube=nube)
        n = nube[0]
        x = (n.lon[:, int(np.searchsorted(n.s, 11))] - 3) * 60 * np.cos(np.radians(37.5))
        self.assertTrue(np.all((np.abs(x) < 1) | (np.abs(x - 22) < 1)), np.sort(x)[::50])
        self.assertAlmostEqual((x > 10).mean(), 0.5, delta=0.05)

    def test_el_viento_tambien(self):
        t = ruta(gobierno="rumbo")
        for viento, este in ((0, 0), (20, 1)):
            e = montecarlo.empuje(replace(self.caso(), viento=Serie.constante(270, viento), corriente=Serie.constante(0, 0)), propiedades("patera")[0])
            (marcas, creia), = t.traza(e)
            self.assertAlmostEqual(creia[0], 38, delta=1e-6)
            self.assertEqual(marcas[-1][1] > 3.02, bool(este))

    def test_sin_saber_como_navega(self):
        # Rumbo a Cabrera con 1 kt al este: quien no corrige se va; quien corrige a ratos o ve un faro se acerca más.
        corre = lambda t, lat, lon: (np.ones(len(lat)), np.zeros(len(lat)))
        k = dict(origen=((37.0, 2.9),) * 2, destino=((39.14, 2.95),) * 2, tope=60)
        x = {}
        for g in ("rumbo", "incierto"):
            lat, lon, t = ruta(gobierno=g, **k).sortear(6000, np.random.default_rng(3), corre)
            final = lat > 38.8
            x[g] = ((lon[final] - 2.95) * 60 * np.cos(np.radians(39)) < 12).mean()
            self.assertTrue((np.diff(t) >= 0).all())
        self.assertEqual(x["rumbo"], 0)
        self.assertAlmostEqual(x["incierto"], 1 / 3, delta=0.06)          # los que corrigen a ratos; con 1 kt, el faro queda lejos
        self.assertGreater(len(faros()), 10)
        with self.assertRaises(ValueError):
            ruta(gobierno="a ojo")

    def test_quien_ve_un_faro_va_hacia_el(self):
        r, n = ruta(origen=((37.0, 2.9),) * 2, destino=((39.14, 2.95),) * 2), 3
        uno = lambda x: np.full(n, float(x))
        lat, lon, llego = r._navegar(uno(37), uno(2.9), (np.array([uno(37), uno(39.14)]), np.array([uno(2.9), uno(2.95)]), np.array([uno(0), uno(128.5)])), uno(6), uno(0), uno(24 * 3600), lambda t, la, lo: (np.full(len(la), 0.5), np.zeros(len(la))),
                                     np.arange(n), uno(4 * 3600))
        self.assertEqual(llego.tolist(), [False, False, True])
        self.assertLess(Travesia.millas(lat[2], lon[2], 39.129, 2.922), 4)

    def test_la_zona_de_ahora(self):
        c = self.caso(tope=8)
        for hace, horas in ((0, (1, 6, 12, 24, 48)), (0.5, (2, 6, 12, 24, 48))):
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
        for malo in ("", "Narnia del Mar"):
            self.assertEqual(TestClient(app).get("/api/sitio", params={"texto": malo}).status_code, 422, malo)

    def test_isla_entera_es_su_costa_sur(self):
        for isla in ("Mallorca", "Isla de Menorca", "Eivissa", "Formentera"):
            tramo = TestClient(app).get("/api/sitio", params={"texto": isla}).json()["tramo"]
            for x in tramo:
                self.assertTrue(hipotesis.situar(x)[0], x)
        self.assertIsNone(hipotesis.costa("Cabrera"))
        self.assertEqual([x["nombre"] for x in hipotesis.destinos("Mallorca")], ["Cabrera", "Colònia de Sant Jordi", "SE de Mallorca"])
        self.assertEqual(len(hipotesis.destinos("Ibiza")), 2)
        self.assertIsNone(hipotesis.destinos("Menorca"))
        # Las distancias de un mapa publicado, en km.
        for a, b, km in (("Tipasa", "Far des Penjats", 265), ("Dellys", "Cap de ses Salines", 271), ("Bugía", "Cap de ses Salines", 330), ("Jijel", "Illa de l'Aire", 357)):
            self.assertAlmostEqual(float(Travesia.millas(*hipotesis.situar(a)[1:], *hipotesis.situar(b)[1:])) * 1.852, km, delta=5)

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
        self.assertEqual(len(d["travesia"]["destino"]), 1)                    # también como se guardaba antes, sin lista de destinos
        caso["travesia"] |= {"destino": [["39 09 N 2 57 E"], ["39 16 N 3 03 E", "39 25 N 3 15 E"]], "nombres": ["Cabrera", "SE"]}
        d = TestClient(app).post("/api/calcular", json=caso).json()
        self.assertEqual((len(d["travesia"]["destino"]), len(d["travesia"]["traza"])), (2, 2))
        self.assertTrue(any("Cabrera, SE" in a for a in d["avisos"]))
        self.assertTrue(d["nacimiento"]["marcos"])
        caso["travesia"]["salida"] = [iso(-3)]
        self.assertEqual(TestClient(app).post("/api/calcular", json=caso).status_code, 422)

    def test_calcular_de_puerto_a_puerto(self):
        iso = lambda h: (datetime.now(timezone.utc) - timedelta(hours=h)).isoformat()
        def avisos(destino):
            r = TestClient(app).post("/api/calcular", json={"posicion": "39 25 N 3 15.3 E", "hora": iso(30), "objetos": ["velero"], "viento": [270, 10], "corriente": [90, 0.3], "elegir": True, "ajustes": {"particulas": 300},
                                     "travesia": {"origen": ["39 25.0 N 3 15.3 E"], "destino": [[destino]], "salida": [iso(30)], "nudos": [4, 5], "navega": "cabotaje", "tope": iso(0)}})
            self.assertEqual(r.status_code, 200, r.text[:400])
            return [x for x in r.json()["avisos"] if "cruza tierra" in x]
        self.assertEqual(avisos("39 52.5 N 4 18.0 E"), [])
        self.assertEqual(len(avisos("39 36.0 N 3 00.0 E")), 1)      # en medio de Mallorca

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


class Freus(unittest.TestCase):
    def test_es_pas_no_se_cruza(self):
        """Entre Formentera y s'Espalmador se pasa a pie: ni derrotas ni unidades."""
        from deriva import derrota, unidades
        self.assertTrue(derrota.seco((38.775, 1.415), (38.775, 1.455)))
        self.assertFalse(unidades._libre((38.775, 1.425), (38.775, 1.445)))
        for navega in ("", "cabotaje", "altura"):
            for nombre, g in derrota.rutas((38.73492, 1.41528), (38.905, 1.4467), navega):
                c = ((38.73492, 1.41528), *g, (38.905, 1.4467))
                self.assertFalse(any(derrota._cruza(p, q, (38.765, 1.4345), (38.783, 1.4285)) for p, q in zip(c, c[1:])), (navega, nombre, g))

    def test_los_islotes_de_los_freus(self):
        """Miden 200 m: ni se pisan ni un buque se cuela entre ellos."""
        from deriva import derrota, navegacion
        ibiza, denia, vedella = (38.905, 1.4467), (38.85, .12), (38.9135, 1.2215)
        for navega, destino in (("", denia), ("altura", denia), ("cabotaje", vedella), ("altura", vedella)):
            nombre, g = next(r for r in derrota.rutas(ibiza, destino, navega) if "Freus" in r[0])
            c = (ibiza, *g, destino)
            self.assertEqual([m for m in navegacion.revisar(c, navega) if m[0] == "tierra"], [], navega)
            if navega == "altura":
                lejos = derrota._lector(c)
                self.assertGreater(min(float(lejos(*navegacion._puntos(p, q)).min()) for p, q in zip(c[1:], c[2:-1])), .35)


if __name__ == "__main__":
    unittest.main()
