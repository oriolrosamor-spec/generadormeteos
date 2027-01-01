"""Actualizar el plan: lo ya buscado y las unidades en curso. python -m unittest tests.test_deriva_actualizar"""
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if any(importlib.util.find_spec(m) is None for m in ("opendrift", "fastapi", "httpx")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt httpx")

import numpy as np
from fastapi.testclient import TestClient

from deriva.areas import Zona
from deriva.buscado import Nube, Pasada, pesca, pos
from deriva.despliegue import Encargo, desplegar
from deriva.unidades import Unidad
from deriva.web.servidor import app

T0, H = datetime(2026, 12, 30, 8), timedelta(hours=1)
LANCHA = Unidad("Lancha", "salvamar", "Base", 38.5, 5.0, 28, 15, 13, 3.5)


def nube(u=0.0, v=0.0, n=20000, lado=4):
    """Repartida por igual en un cuadrado de `lado` mn que se mueve a (u, v) nudos."""
    rng, s = np.random.default_rng(0), np.arange(0, 11.0)
    x, y = rng.uniform(-lado / 2, lado / 2, (2, n))
    lat = 38.5 + (y[:, None] + v * s) / 60
    return Nube(T0, s, lat, 5.5 + (x[:, None] + u * s) / 60 / np.cos(np.radians(38.5)), {"persona": np.arange(n)})


def traza(lado=4, cada=0.5):
    """Tramos este-oeste que cubren el cuadrado, como los de `_tramos`."""
    p, l = [], lado / 2 - cada / 2
    for k in range(int(lado / cada)):
        y, s = lado / 2 - cada / 2 - k * cada, 1 if k % 2 else -1
        p += [(38.5 + y / 60, 5.5 + s * l / 60 / np.cos(np.radians(38.5))), (38.5 + y / 60, 5.5 - s * l / 60 / np.cos(np.radians(38.5)))]
    return tuple(p)


class Buscado(unittest.TestCase):
    def test_la_zona_entera_da_la_pod(self):
        self.assertAlmostEqual(pos(nube(), [Pasada(traza(), T0 + H, T0 + 5 * H, 0.5, 0.6)]), 0.6, delta=0.01)

    def test_media_traza_da_la_mitad_y_las_dos_mitades_suman(self):
        a, b = Pasada(traza(), T0 + H, T0 + 3 * H, 0.5, 0.6, 0, 0.5), Pasada(traza(), T0 + 3 * H, T0 + 5 * H, 0.5, 0.6, 0.5, 1)
        n = nube()
        self.assertAlmostEqual(pos(n, [a]), 0.3, delta=0.02)
        self.assertAlmostEqual(pos(n, [a, b]), 0.6, delta=0.01)
        self.assertAlmostEqual(pos(n, [b], n.pesos([a])), 0.3 / 0.7, delta=0.03)

    def test_si_la_nube_se_va_se_encuentra_menos(self):
        p = Pasada(traza(), T0 + H, T0 + 5 * H, 0.5, 0.6)
        self.assertLess(pos(nube(u=1), [p]), 0.35)
        self.assertEqual(pos(nube(u=20), [p]), 0)

    def test_dos_pasadas_por_lo_mismo_se_multiplican(self):
        p = Pasada(traza(), T0 + H, T0 + 5 * H, 0.5, 0.6)
        self.assertAlmostEqual(pos(nube(), [p, p]), 1 - 0.4 ** 2, delta=0.01)

    def test_lo_no_soltado_no_se_ve(self):
        n = nube()
        n.lat[:, :7] = np.nan
        self.assertEqual(pos(n, [Pasada(traza(), T0 + H, T0 + 5 * H, 0.5, 0.6)]), 0)

    def test_pesca_en_proporcion(self):
        i = pesca(np.repeat([1.0, 0.25], 1000))
        self.assertAlmostEqual((i < 1000).mean(), 0.8, delta=0.002)
        self.assertTrue((pesca(np.ones(50)) == np.arange(50)).all())
        with self.assertRaises(ValueError):
            pesca(np.zeros(5))

    def test_datos_imposibles(self):
        for k in ({"hasta": T0}, {"pod": 1.2}, {"de": 0.5, "a": 0.5}, {"puntos": traza()[:3]}):
            with self.assertRaises(ValueError, msg=k):
                Pasada(**{"puntos": traza(), "desde": T0, "hasta": T0 + H, "ancho_mn": 0.5, "pod": 0.5} | k)


class EnCurso(unittest.TestCase):
    ZONA = Zona(38.5, 5.5, 4, 3, 90)

    def uno(self, **k):
        return desplegar([Encargo(LANCHA, **k)], self.ZONA, T0 + 5 * H, T0, viento_kt=5)[0]

    def test_en_curso_sale_de_donde_esta_y_vuelve_a_base(self):
        aqui = (38.5, 5.4)
        b = self.uno(posicion=aqui, listo=T0 + 2 * H, restan_h=6, hasta=T0 + 5 * H)
        self.assertEqual((b.aviso, b.ruta[0], b.salida), ("", aqui, T0 + 2 * H))
        self.assertAlmostEqual((b.fin - (T0 + 5 * H)).total_seconds(), 0, delta=1)
        t = b.instantes()
        self.assertEqual([x[0] for x in t], sorted(x[0] for x in t))
        self.assertAlmostEqual(t[-1][2], LANCHA.lon)
        self.assertGreater(b.regreso - b.fin, b.entrada - b.salida)

    def test_la_autonomia_cuenta_la_vuelta(self):
        b = self.uno(posicion=(38.5, 5.4), listo=T0, restan_h=2, hasta=T0 + 9 * H)
        self.assertLessEqual(b.regreso, T0 + 2 * H + timedelta(seconds=1))
        self.assertIn("Permanencia en zona limitada", b.avisos[0])
        self.assertIn("autonomía", self.uno(posicion=(38.5, 5.4), listo=T0, restan_h=1, hasta=T0 + 9 * H).aviso)

    def test_si_ya_no_le_queda_tiempo_lo_dice(self):
        self.assertIn("que siga con su plan", self.uno(posicion=(38.5, 5.4), listo=T0 + 4 * H, restan_h=9, hasta=T0 + 4.1 * H).aviso)

    def test_en_base_mantiene_su_entrada_si_llega(self):
        self.assertEqual(self.uno(horas=2, listo=T0 + H, no_antes=T0 + 6 * H).entrada, T0 + 6 * H)
        tarde = self.uno(horas=2, listo=T0 + 7 * H, no_antes=T0 + 6 * H)
        self.assertEqual(tarde.salida, T0 + 7 * H)


class Peticion(unittest.TestCase):
    CASO = {"posicion": "38 30 N 5 30 E", "hora": "2026-12-30T08:00Z", "objetos": ["persona"], "viento": [270, 12], "corriente": [90, 0.3],
            "ajustes": {"particulas": 2000}}
    MEDIO = {"nombre": "Lancha", "tipo": "salvamar", "posicion": "38 30 N 5 00 E", "velocidad_kt": 28, "busqueda_kt": 15, "autonomia_h": 13, "altura_m": 3.5,
             "alistamiento_min": 20, "horas": 4}

    @classmethod
    def setUpClass(cls):
        cls.web = TestClient(app)
        r = cls.web.post("/api/calcular", json=cls.CASO).json()
        h = r["horizontes"][0]
        cls.plan = cls.web.post("/api/desplegar", json={"zona": h["zonas"][0], "unidades": [cls.MEDIO], "instante": h["instante"], "aviso": cls.CASO["hora"], "viento_kt": h["viento"][1],
                                                       "ola_m": 0.5, "visibilidad_mn": 10, "objetos": ["persona"], "relieve": h["relieve"], "caso": r["caso"]}).json()

    def pedir(self, ahora, estado, caso=None, **k):
        u = self.plan["unidades"][0]
        e = {**self.MEDIO, "estado": estado, "sale": u["salida"], "entra": u["entrada"], "deja": u["fin"], "puntos": u["puntos"], "separacion": u["separacion"], "pod": u["pod"], **k}
        return self.web.post("/api/actualizar", json={"caso": caso or self.CASO, "ahora": ahora, "aviso": self.CASO["hora"], "zona": "Prioritaria", "ola_m": 0.5, "visibilidad_mn": 10, "unidades": [e]})

    def test_antes_de_salir_y_sin_datos_nuevos_casi_no_cambia(self):
        d = self.pedir("2026-12-30T09:00Z", "base").json()
        self.assertEqual((d["hecho"], d["hechas"]), (0, []))
        self.assertAlmostEqual(d["seguir"], d["nuevo"], delta=0.05)
        self.assertNotEqual(d["consejo"], "actualizar")
        self.assertEqual(d["plan"]["unidades"][0]["entrada"], self.plan["unidades"][0]["entrada"])

    def test_si_cambia_la_corriente_conviene(self):
        d = self.pedir("2026-12-30T09:00Z", "base", {**self.CASO, "corriente": [0, 0.9]}).json()
        self.assertEqual(d["consejo"], "actualizar")
        self.assertGreater(d["nuevo"], d["seguir"] + 0.1)

    def test_en_vuelo_descuenta_lo_hecho_y_encadena(self):
        u = self.plan["unidades"][0]
        a, b = (datetime.fromisoformat(u[k].rstrip("Z")) for k in ("entrada", "fin"))
        d = self.pedir((a + (b - a) / 2).isoformat() + "Z", "fuera", hecho=0.5, donde=u["puntos"][len(u["puntos"]) // 2]).json()
        v = d["plan"]["unidades"][0]
        self.assertTrue(v["en_curso"])
        self.assertGreater(d["hecho"], 0.02)
        self.assertEqual(len(d["hechas"]), 1)
        self.assertLessEqual(v["fin"][:16], u["fin"][:16])
        # La versión siguiente recibe lo hecho en esta, tal cual salió.
        r = self.web.post("/api/actualizar", json={"caso": self.CASO, "ahora": v["entrada"], "aviso": self.CASO["hora"], "zona": "Prioritaria", "ola_m": 0.5, "visibilidad_mn": 10, "hechas": d["hechas"],
                          "unidades": [{**self.MEDIO, "estado": "fuera", "sale": u["salida"], "entra": v["entrada"], "deja": v["fin"], "puntos": v["puntos"], "separacion": v["separacion"],
                                        "pod": v["pod"], "donde": "38 30 N 5 35 E"}]}).json()
        self.assertAlmostEqual(r["hecho"], d["hecho"], delta=0.02)

    def test_errores_legibles(self):
        for k, texto in (({"estado": "fin", "hecho": 1}, "terminado"), ({"estado": "fuera"}, "dónde está"), ({"estado": "base", "deja": "2026-12-30T08:01Z"}, "horas"),
                         ({"estado": "base", "caso": {**self.CASO, "ajustes": {"metodos": ["iamsar"]}}}, "Monte Carlo")):
            r = self.pedir("2026-12-30T10:00Z", **k)
            self.assertEqual(r.status_code, 422, k)
            self.assertIn(texto, r.json()["error"])


if __name__ == "__main__":
    unittest.main()
