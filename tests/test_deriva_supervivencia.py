"""Supervivencia en el agua. La curva y la tabla son inventadas: las del manual no van en el repositorio."""
import json
import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock

import numpy as np
from fastapi.testclient import TestClient

from deriva import datos, reporte, supervivencia as S, tablas
from deriva.accion import _fuentes, datos_frio, supervivencia
from deriva.web.servidor import app

T0 = datetime(2026, 12, 31, 12)
INVENTADAS = {"fuente": "inventada", "visibilidad_mn": {"aerea": [], "buque": []}, "buque": {}, "helicoptero": {}, "avion": {}, "velocidad": {},
              "supervivencia": {"agua_c": [0, 5, 6, 7, 8, 9, 10, 15, 18, 20], "horas": [2, 7, 8, 9, 10, 11, 12, 17, 20, 22]},
              "frio": {"aire_c": [10, 0, -10], "viento_kt": [0, 20], "peligro": [[0, 0, 1], [0, 1, 2]]}}
PREGUNTA = {"objetos": ["persona"], "lkp": [39.3, 2.6], "inicio": "2026-12-31T12:00Z", "ultima": "2026-12-31T12:00Z",
            "horas": [{"instante": f"{d}Z", "lat": 39.2, "lon": 2.7, "viento_kt": 15} for d in ("2026-12-31T18:00", "2027-01-01T12:00")]}


class Base(unittest.TestCase):
    def usar(self, contenido):
        f = tempfile.NamedTemporaryFile("w", suffix=".json")
        self.addCleanup(f.close)
        json.dump(contenido, f)
        f.flush()
        e = mock.patch.dict(os.environ, DERIVA_TABLAS=f.name)
        e.start()
        self.addCleanup(tablas.leer.cache_clear)
        self.addCleanup(e.stop)
        tablas.leer.cache_clear()

    def setUp(self):
        self.usar(INVENTADAS)


class Cuentas(Base):
    def test_lo_que_queda_baja(self):
        queda = [S.margen(10, (h, h))[0] for h in (0, 6, 12, 24)]
        self.assertEqual(queda, [12, 6, 0, -12])
        self.assertEqual([S.texto_margen(10, x) for x in ((6, 6), (24, 24), (3, 5), (11, 14))],
                         ["Quedan 6 h", "Superado hace 12 h", "Quedan entre 7 h y 9 h", "Quedan 1 h como mucho; puede estar ya superado"])
        self.assertIsNone(S.margen(25, (6, 6)))                  # agua más templada que la curva: no da un límite

    def test_limite_y_fuera_de_la_curva(self):
        self.assertEqual([S.limite(t) for t in (-1, 10, 12.5, 25)], [(2, "fria"), (12, ""), (14.5, ""), (22, "calida")])
        self.assertIn("más de 22 h", S.texto_limite(25))
        self.assertEqual([S.pasado(10, h) for h in ((3, 5), (5, 13), (13, 14))], ["no", "puede", "si"])
        self.assertIsNone(S.pasado(25, (50, 50)))  # la curva no llega: no se dice que se haya pasado

    def test_frio_por_viento(self):
        self.assertAlmostEqual(S.sensacion(-10, 30 / 1.852), -19.5, delta=0.1)
        self.assertIsNone(S.sensacion(14, 20))
        self.assertIsNone(S.sensacion(5, 1))
        self.assertEqual([S.casilla(*x) for x in ((14, 0), (5, 10), (-30, 60))], [(0, 0, 0), (1, 1, 1), (1, 2, 2)])

    def test_con_tablas_de_antes(self):
        self.usar({k: v for k, v in INVENTADAS.items() if k not in ("supervivencia", "frio")})
        self.assertIsNone(S.limite(15))
        self.assertIsNone(S.casilla(5, 5))
        self.assertIsNone(S.pasado(15, (5, 5)))
        _fuentes()
        self.assertTrue(supervivencia(1, S.Frio(15, "x", (5, 5), T0, 8, 10)))


class Mar(unittest.TestCase):
    def test_pasa_a_la_siguiente_fuente(self):
        def cae(*_):
            raise OSError("503")
        with mock.patch.object(S, "FUENTES", (("A", cae), ("B", lambda *_: None), ("C", lambda t, la, lo: la / 2))):
            self.assertEqual(S.agua([(T0, 30, 2), (T0, 32, 2)]), ("C", [15, 16]))
        with mock.patch.object(S, "FUENTES", (("A", cae),)):
            self.assertEqual(S.agua([(T0, 30, 2)]), ("", [None]))

    def test_socib_pide_grados_enteros_y_tapa_la_tierra(self):
        lats, lons, pedidos = np.linspace(36, 44, 539), np.linspace(-5, 9, 631), []

        def opendap(url, *p):
            pedidos.append((url, p))
            if p[0][0] == "lat_rho":
                return [lats, lons]
            z = np.full(p[0][1], 16.0)
            z[0, :5] = 1e37
            return [z]
        with mock.patch.object(datos, "_opendap", opendap), mock.patch.object(datos, "_ahora", lambda: T0), mock.patch.dict(datos._memoria, clear=True):
            self.assertAlmostEqual(S._socib(T0, 39.31, 2.62), 16)
            self.assertAlmostEqual(S._socib(T0, 39.77, 2.05), 16)
        self.assertEqual(len(pedidos), 2)  # el mismo recuadro para todo el grado
        self.assertIn("temp.temp[4:1:4]", pedidos[1][1][0][0])

    def test_boya(self):
        medidas = {datetime(2026, 12, 31, h): 15 + h / 10 for h in (0, 9, 10)}
        with mock.patch.object(datos, "_ahora", lambda: T0), mock.patch.object(datos, "_insitu", lambda url, *_: (39.5, 2.1, medidas) if "6100430" in url else None):
            nombre, lejos, hora, grados = S.boya(T0, 39.3, 2.3)
            self.assertEqual((nombre, hora.hour, grados), ("Dragonera", 10, 16))
            self.assertLess(lejos, 20)
            self.assertIsNone(S.boya(T0, 38, 4))
            self.assertIsNone(S.boya(datetime(2026, 10, 1), 39.3, 2.3))


class Web(Base):
    def pedir(self, agua=lambda p: ("Modelo", [15.0] * len(p)), boya=None, **mas):
        with mock.patch.object(S, "agua", agua), mock.patch.object(S, "aire", lambda p: [8.0] * len(p)), mock.patch.object(S, "boya", lambda *_: boya):
            return TestClient(app).post("/api/supervivencia", json={**PREGUNTA, **mas})

    def test_persona(self):
        d = self.pedir().json()
        a, b = d["puntos"]
        self.assertEqual((a["horas"], a["limite_h"], a["pasado"], b["pasado"], a["hasta"]), ([6, 6], 17, "no", "si", "2027-01-01T05:00:00Z"))
        self.assertEqual(a["peligro"], S.PELIGROS[1])

    def test_derrota_no_sabe_cuando_cayo(self):
        d = self.pedir(ultima="2026-12-31T17:00Z").json()["puntos"]
        self.assertEqual((d[0]["horas"], d[1]["pasado"]), ([1, 6], "si"))

    def test_a_mano_no_pide_el_mar(self):
        d = self.pedir(agua=mock.Mock(side_effect=AssertionError), agua_c=10).json()
        self.assertEqual((d["puntos"][0]["limite_h"], d["a_mano"], d["fuente"]), (12, True, "puesta a mano"))
        self.assertEqual(self.pedir(agua_c=60).status_code, 422)

    def test_sin_mar_vale_la_boya_y_si_no_se_pide(self):
        nada = lambda p: ("", [None] * len(p))
        d = self.pedir(nada, ("Dragonera", 12, T0, 16.0)).json()
        self.assertEqual((d["fuente"], d["agua_c"]), ("boya de Dragonera", 16))
        self.assertIn("a mano", self.pedir(nada).json()["avisos"][0])
        self.assertTrue(any("no coinciden" in a for a in self.pedir(boya=("Dragonera", 12, T0, 12.0)).json()["avisos"]))

    def test_a_quien_no_se_aplica(self):
        for o in ("patera", "persona fallecida"):
            self.assertFalse(self.pedir(objetos=[o]).json()["aplica"])
        d = self.pedir(objetos=["persona con neopreno"]).json()
        self.assertEqual((d["curva"], d["puntos"][0]["limite_h"]), (None, None))
        self.assertFalse(self.pedir(inicio="2027-01-05T00:00Z", ultima="2027-01-05T00:00Z").json()["aplica"])  # hacia atrás


class Informes(Base):
    def test_datos_y_dibujo(self):
        _fuentes()
        for f in (S.Frio(15, "Modelo", (6, 6), T0, 14, 20), S.Frio(3, "Modelo", (1, 60), T0, -20, 50), S.Frio(26, "Modelo", (50, 50), T0)):
            self.assertTrue(supervivencia(3, f))
        d = dict(datos_frio(S.Frio(15, "Modelo", (1, 6), T0, 14, 20)))
        self.assertIn("Entre 1 h", d["En el agua"])
        self.assertIn("17 h", d["Límite realista"])
        self.assertIn("No es un tiempo de búsqueda recomendado", reporte.NO_ES_BUSQUEDA)


if __name__ == "__main__":
    unittest.main()
