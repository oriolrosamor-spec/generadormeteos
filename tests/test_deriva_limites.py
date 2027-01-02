import re
import unittest
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from deriva import limites
from deriva.areas import Zona, relieve
from deriva.geo import a_geo
from deriva.tamano import optima, que_contenga
from deriva.web.servidor import app

ESTATICO = Path(limites.__file__).parent / "web" / "estatico"
AZAR = np.random.default_rng(3)
LAT, LON = a_geo(AZAR.normal(0, 9, 4000), AZAR.normal(0, 6, 4000), 38.07, 3.05)
NUBE = relieve(LAT, LON)          # a caballo de la frontera


def pedido(**mas):
    d = NUBE.densidad
    return {"zona": {"lat": 38.07, "lon": 3.05, "largo": 20, "ancho": 12, "eje": 90}, "objetos": ["persona"], **mas,
            "relieve": {"filas": d.shape[0], "columnas": d.shape[1], "sur": NUBE.sur, "norte": NUBE.norte, "oeste": NUBE.oeste, "este": NUBE.este,
                        "maximo": float(d.max()), "valores": (d / d.max() * 1000).round().astype(int).ravel().tolist()}}


class Limites(unittest.TestCase):
    def test_sitios_conocidos(self):
        espana = {"Palma": (39.5, 2.6), "Mahón": (39.9, 4.35), "Barcelona": (41.3, 2.3), "Cádiz": (36.5, -6.6)}
        argelia = {"Argel": (36.9, 3.1), "Orán": (35.9, -0.7)}
        for n, p in espana.items():
            self.assertTrue(limites.dentro(*p), n)
            self.assertFalse(limites.argelia(*p), n)
        for n, p in argelia.items():
            self.assertFalse(limites.dentro(*p), n)
            self.assertTrue(limites.argelia(*p), n)
        for cual, p in {"francia": (41.0, 6.5), "italia": (40.0, 12.0), "marruecos": (35.3, -4.0), "otra": (37.0, 10.8)}.items():
            self.assertEqual([k for k, f in limites.ADYACENTES.items() if f(*p)], [cual], p)
        for p in ((42.6, 8.5), (43.1, 6.5), (43.6, 7.3)):       # Córcega, Tolón y Niza
            self.assertTrue(limites.francia(*p), p)
        la, lo = (x.ravel() for x in np.meshgrid(np.arange(35, 44.5, .25), np.arange(-7, 15, .25)))
        self.assertTrue((limites.dentro(la, lo).astype(int) + sum(f(la, lo).astype(int) for f in limites.ADYACENTES.values()) == 1).all())     # ni huecos ni solapes
        self.assertEqual([limites.conocido(*p) for p in ((39, 2), (43.6, -4), (28, -15))], [True, False, False])

    def test_la_pantalla_dibuja_la_misma_linea(self):
        js = (ESTATICO / "inicio.js").read_text(encoding="utf-8")
        numeros = lambda t: [[float(eval(x, {"__builtins__": {}})) for x in par] for par in re.findall(r"\[([-\d. +/]+), ([-\d. +/]+)\]", t)]
        frontera = numeros(re.search(r"const FRONTERA = (.*);", js)[1])
        for clave, cual in (("sar_es", "espana"), ("sar_dz", "argelia")):
            trozo = re.search(clave + r": \{ texto:.*?linea: \[(.*?)\] \}", js, re.S)
            tierra = numeros(re.search(r"tierra: \[(.*?)\]\]", trozo[0])[0])
            antes, medio, despues = re.split(r"(\.\.\.FRONTERA|\.\.\.\[\.\.\.FRONTERA\]\.reverse\(\))", trozo[1])
            linea = numeros(antes) + (frontera[::-1] if "reverse" in medio else frontera) + numeros(despues)
            np.testing.assert_allclose(linea, limites.LINEAS[cual])
            np.testing.assert_allclose(tierra, limites.POR_TIERRA[cual])

        suelto = numeros(re.search(r"sar_fr: \{.*?linea: \[(.*?)\], mas", js, re.S)[1])
        np.testing.assert_allclose(suelto, [*limites.LINEAS["francia"][:3], *limites.FRANCIA_ITALIA[::-1]])

    def test_el_reparto_suma_uno(self):
        r = limites.repartida(NUBE)
        self.assertAlmostEqual(sum(r.values()), 1, 6)
        self.assertAlmostEqual(r["espana"], limites.dentro(LAT, LON).mean(), delta=0.02)


class ZonaDentro(unittest.TestCase):
    def entera(self, z, dentro):
        t = np.linspace(0, 1, 50)
        v = np.array(z.vertices)
        borde = np.concatenate([a + (b - a) * t[:, None] for a, b in zip(v, np.roll(v, -1, 0))])
        return dentro(*borde.T).all()

    def test_no_sale_del_limite_y_cuesta_pos(self):
        for eje in (0, 35, 90, 140):
            for esfuerzo in (5, 60, 400):
                z = optima(NUBE, eje, esfuerzo, dentro=limites.dentro)
                self.assertTrue(self.entera(z, limites.dentro), (eje, esfuerzo))
                self.assertLessEqual(z.poc, optima(NUBE, eje, esfuerzo).poc + 0.02 if esfuerzo > 50 else 1)

    def test_con_la_cobertura_pedida(self):
        z = optima(NUBE, 90, 60, dentro=limites.dentro, cobertura=1.5)
        self.assertAlmostEqual(60 / z.area_mn2, 1.5, delta=0.11)

    def test_si_todo_cae_fuera_no_hay_zona(self):
        lejos = relieve(LAT - 1.2, LON)
        self.assertIsNone(optima(lejos, 0, 50, dentro=limites.dentro))

    def test_la_de_al_lado(self):
        z = que_contenga(NUBE, 60, 0.5, limites.argelia)
        self.assertTrue(self.entera(z, limites.argelia))
        self.assertGreaterEqual(z.poc, 0.5 * limites.repartida(NUBE)["argelia"] * 0.95)


class Web(unittest.TestCase):
    web = TestClient(app)

    def test_propuesta_para_la_zona_adyacente(self):
        r = self.web.post("/api/vecina", json=pedido()).json()
        self.assertEqual([x["cual"] for x in r], ["argelia"])
        self.assertTrue(limites.argelia(*np.array(r[0]["vertices"]).T).all())
        self.assertLess(r[0]["poc"], r[0]["parte"])
        self.assertEqual(set(r[0]["barrido"]), {"superficie", "aerea"})

    MIMOSA = {"nombre": "X", "tipo": "salvamar", "posicion": "38 45 N 003 00 E", "velocidad_kt": 25, "busqueda_kt": 15, "autonomia_h": 8, "altura_m": 3, "alistamiento_min": 10}

    def sugerir(self, *lugares):
        """Una hora de búsqueda por lugar: la nube, movida a (lat, lon)."""
        hs = []
        for k, (la, lo) in enumerate(lugares):
            p = pedido()
            for eje, d in (("sur", la - 38.07), ("norte", la - 38.07), ("oeste", lo - 3.05), ("este", lo - 3.05)):
                p["relieve"][eje] += d
            hs.append({"zona": {**p["zona"], "lat": la, "lon": lo, "poc": 0.5}, "relieve": p["relieve"], "instante": f"2026-12-30T{13 + 4 * k}:00:00Z", "viento_kt": 5})
        r = self.web.post("/api/sugerir", json={"horizontes": hs, "unidades": [self.MIMOSA], "aviso": "2026-12-30T10:00:00Z", "objetos": ["persona"], "respetar_sar": True})
        self.assertEqual(r.status_code, 200, r.text[:300])
        return r.json()

    def test_si_entra_despues_en_la_nuestra(self):
        r = self.sugerir((37.3, 3.05), (38.9, 3.05))
        self.assertEqual((r["horizonte"], [u["nombre"] for u in r["elegidas"]], r["fuera"]), (1, ["X"], []))

    def test_si_todo_cae_fuera_lo_dice(self):
        r = self.sugerir((37.3, 3.05))
        self.assertEqual((r["elegidas"], r["todo_fuera"]), ([], True))

    def test_donde_no_hay_limites_no_recorta(self):
        norte = pedido(unidades=[{**self.MIMOSA, "posicion": "43 30 N 004 00 W"}],
                       instante="2026-12-30T12:00:00Z", aviso="2026-12-30T10:00:00Z", viento_kt=5, ola_m=0, visibilidad_mn=10, caso={}, respetar_sar=True)
        norte["zona"] |= {"lat": 43.6, "lon": -4}
        r = self.web.post("/api/desplegar", json=norte)
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertFalse(r.json()["respeta_sar"])
        self.assertEqual(self.web.post("/api/vecina", json=norte).json(), [])


if __name__ == "__main__":
    unittest.main()
