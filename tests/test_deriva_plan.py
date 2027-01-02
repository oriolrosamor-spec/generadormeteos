"""Unidades, sol, despliegue y SRUtxt. python -m unittest tests.test_deriva_plan"""
import importlib.util
import os
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if importlib.util.find_spec("opendrift") is None:
    raise unittest.SkipTest("Falta opendrift: pip install -r deriva/requirements.txt")

from deriva.areas import Zona, relieve
from deriva.despliegue import Encargo, _tramos, desplegar, factor_meteo, poc_en, pod
from deriva.sol import orto_ocaso, sol
from deriva.srutxt import srutxt
from deriva.unidades import FLOTA, _libre, _tierra, distancia, llegadas, rutas_por_mar

ZONA = Zona(39.05, 2.635, 16, 13, 119, 0.5)
MEDIODIA = datetime(2026, 12, 31, 12)
AVISO = datetime(2026, 12, 31, 6)
os.environ["DERIVA_TABLAS"] = "/no/hay/tablas.json"  # las del manual, si están en este equipo, no cambian estas pruebas
HELI, LIBERTAS, MIMOSA = FLOTA[0], FLOTA[3], FLOTA[4]


class Sol(unittest.TestCase):
    def test_palma(self):
        alto, azimut = sol(datetime(2026, 6, 21, 11, 51), 39.55, 2.74)
        self.assertAlmostEqual(alto, 90 - 39.55 + 23.44, delta=0.1)
        self.assertAlmostEqual(azimut, 180, delta=2)
        orto, ocaso = orto_ocaso(datetime(2026, 3, 20), 39.55, 2.74)
        self.assertAlmostEqual((ocaso - orto) / timedelta(hours=1), 12.15, delta=0.1)

    def test_noche_polar(self):
        self.assertEqual(orto_ocaso(datetime(2026, 12, 21), 80, 0), (None, None))


class Llegar(unittest.TestCase):
    def test_bases_de_mar_en_el_agua(self):
        for u in FLOTA:
            if not u.aerea:
                self.assertFalse(_tierra(u.lat, u.lon)[0], u.nombre)

    def test_la_ruta_no_cruza_tierra(self):
        barcos, destino = [u for u in FLOTA if not u.aerea], (39.05, 2.635)
        for u, ruta in zip(barcos, rutas_por_mar([(u.lat, u.lon) for u in barcos], destino)):
            self.assertEqual((ruta[0], ruta[-1]), ((u.lat, u.lon), destino))
            self.assertGreaterEqual(distancia(ruta), distancia([ruta[0], destino]) - 1e-6)
            for a, b in zip(ruta[1:], ruta[2:]):
                self.assertTrue(_libre(a, b), u.nombre)

    def test_sin_paso_por_mar(self):
        self.assertEqual(rutas_por_mar([(39.531, 2.566)], (40.0, -4.0)), [None])

    def test_el_helicoptero_va_directo(self):
        self.assertEqual(len(llegadas([HELI], (39.05, 2.635))[0][0]), 2)


class Teoria(unittest.TestCase):
    def test_pod_de_las_curvas_del_manual(self):
        self.assertAlmostEqual(pod(1), 0.79, delta=0.01)
        self.assertAlmostEqual(pod(1, ideal=False), 0.63, delta=0.01)

    def test_factor_meteorologico(self):
        self.assertEqual([factor_meteo(v, True) for v in (10, 20, 30)], [1, 0.5, 0.25])
        self.assertEqual([factor_meteo(v, False) for v in (10, 20, 30)], [1, 0.9, 0.9])

    def test_factor_por_viento_u_ola_el_peor(self):
        self.assertEqual([factor_meteo(10, True, m) for m in (None, 0, 1, 1.2, 1.5, 1.6)], [1, 1, 1, 0.5, 0.5, 0.25])
        self.assertEqual([factor_meteo(20, True, 0.5), factor_meteo(20, True, 2), factor_meteo(30, True, 0)], [0.5, 0.25, 0.25])
        self.assertEqual([factor_meteo(10, False, m) for m in (0.5, 1.2, 3)], [1, 0.9, 0.9])

    def test_la_ola_de_cada_unidad_a_sus_horas(self):
        pedidas = []

        def ola(desde, hasta):
            pedidas.append((desde, hasta))
            return 0.95 if desde < MEDIODIA else 2.0
        tarde = MEDIODIA + timedelta(hours=1)
        a, b = sorted(desplegar([Encargo(HELI), Encargo(LIBERTAS, entrada=tarde)], ZONA, MEDIODIA, AVISO, ola=ola), key=lambda x: x.entrada)
        self.assertEqual(pedidas[-2:], [(a.entrada, a.fin), (tarde, b.fin)])
        self.assertEqual([(x.ola_m, x.factores[0]) for x in (a, b)], [(0.95, 1), (2.0, 0.25)])
        self.assertAlmostEqual(a.pod, pod(a.cobertura))                 # condiciones ideales
        self.assertAlmostEqual(b.pod, pod(b.cobertura, ideal=False))    # normales
        self.assertTrue(any("si en la zona supera 1 m" in x and "del 100 % al 50 %" in x for x in a.avisos), a.avisos)
        self.assertFalse(any("límite del manual" in x for x in b.avisos))

    def test_barrido_de_los_ejemplos_del_manual(self):
        b = desplegar([Encargo(HELI), Encargo(LIBERTAS)], ZONA, MEDIODIA, AVISO, viento_kt=20)
        self.assertEqual({x.unidad.tipo: round(x.barrido_mn, 4) for x in b}, {"helicoptero": 0.075, "salvamar": 0.15})
        b = desplegar([Encargo(LIBERTAS)], ZONA, MEDIODIA, AVISO, viento_kt=20, fatiga=0.9)
        self.assertAlmostEqual(b[0].barrido_mn, 0.135)

    def test_poc_de_una_normal(self):
        rng = np.random.default_rng(1)
        lat = 39 + rng.normal(0, 5 / 60, 20000)
        lon = 2 + rng.normal(0, 5 / 60 / np.cos(np.radians(39)), 20000)
        z = Zona(39, 2, 10, 10, 30)
        self.assertAlmostEqual(poc_en(z, relieve(lat, lon)), z.contiene(lat, lon).mean(), delta=0.02)


class Desplegar(unittest.TestCase):
    def test_reparto(self):
        b = desplegar([Encargo(u) for u in (HELI, LIBERTAS, MIMOSA)], ZONA, MEDIODIA, AVISO, viento_kt=20)
        self.assertFalse([x.aviso for x in b if x.aviso])
        for x in b:
            self.assertAlmostEqual(x.cobertura, 1)
            self.assertAlmostEqual(x.esfuerzo_mn2, x.unidad.busqueda_kt * 0.85 * 4 * x.barrido_mn)
            self.assertAlmostEqual((x.entrada + timedelta(hours=2) - MEDIODIA).total_seconds(), 0)
            self.assertTrue(ZONA.contiene(*np.array(x.zona.vertices).T).all())
            self.assertTrue(x.zona.contiene(*np.array(x.puntos).T).all())
            # Lo que se navega en zona cabe en el tiempo útil.
            self.assertAlmostEqual(distancia(x.puntos), x.unidad.busqueda_kt * 0.85 * 4, delta=5)
        for i, x in enumerate(b):
            for y in b[i + 1:]:
                self.assertFalse(y.zona.contiene(x.zona.lat, x.zona.lon))

    def test_zona_pequena_sube_la_cobertura(self):
        b, = desplegar([Encargo(LIBERTAS, barrido_mn=2)], Zona(39.05, 2.635, 5, 5, 0), MEDIODIA, AVISO)
        self.assertAlmostEqual(b.zona.area_mn2, 25)
        self.assertEqual(b.cobertura, 3)                      # y de ahí no pasa: termina antes
        self.assertLess(b.fin - b.entrada, timedelta(hours=4))

    def test_quien_no_puede_ir_lo_dice(self):
        corta = replace(LIBERTAS, autonomia_h=1)
        b = desplegar([Encargo(corta), Encargo(HELI, entrada=AVISO), Encargo(MIMOSA)], ZONA, MEDIODIA, AVISO)
        avisos = {x.unidad.nombre: x.aviso for x in b}
        self.assertIn("autonomía", avisos[LIBERTAS.nombre])
        self.assertIn("no llega", avisos[HELI.nombre])
        self.assertEqual(avisos[MIMOSA.nombre], "")

    def test_no_inventa_el_barrido(self):
        with self.assertRaisesRegex(ValueError, "ancho de barrido"):
            desplegar([Encargo(HELI)], ZONA, MEDIODIA, AVISO, es_persona=False)

    def test_avisa_de_la_noche_y_del_sol(self):
        b, = desplegar([Encargo(LIBERTAS)], ZONA, datetime(2026, 12, 31, 20), AVISO)
        self.assertTrue(any("nocturno" in a for a in b.avisos))
        # A primera hora del solsticio de invierno el sol sale por los 120°, el eje de la zona.
        b, = desplegar([Encargo(LIBERTAS, horas=1, barrido_mn=1)], ZONA, datetime(2026, 12, 31, 8), datetime(2026, 12, 31, 3))
        self.assertTrue(any("sol bajo de frente" in a.lower() or "evitar el sol de frente" in a.lower() for a in b.avisos), b.avisos)

    def test_sol_de_frente(self):
        from deriva.sol import aviso_de_frente, de_frente
        # Tarde de invierno: el sol cae por el suroeste. Un tramo hacia él y otro dándole la espalda.
        ida, t = [(39, 3), (38.9, 2.87)], datetime(2026, 12, 31, 14, 30)
        h = timedelta(minutes=30)
        x = de_frente(ida, t, t + h)
        self.assertAlmostEqual(sum(m for *_, m in x), 30, places=3)
        self.assertRegex(aviso_de_frente(x), r"al 22\d°, 30 min")
        self.assertEqual(de_frente(ida[::-1], t, t + h), [])
        self.assertEqual(de_frente(ida, datetime(2026, 6, 21, 12), datetime(2026, 6, 21, 13)), [])      # alto, no deslumbra
        self.assertEqual(de_frente(ida, datetime(2026, 12, 31, 20), datetime(2026, 12, 31, 21)), [])    # de noche
        self.assertEqual(aviso_de_frente([]), "")

    def test_primer_giro(self):
        z = Zona(39, 2, 8, 4, 90)
        # Desde el suroeste: primer tramo al este y se sube al norte, giro a la izquierda.
        puntos, s, giro = _tramos(z, 1, 90, (38.8, 1.8))
        self.assertEqual((len(puntos), s, giro), (8, 1, "Left"))
        self.assertLess(puntos[0][1], puntos[1][1])
        self.assertLess(puntos[0][0], puntos[2][0])
        self.assertEqual(_tramos(z, 1, 90, (39.2, 1.8))[2], "Right")

    def test_instantes_en_orden(self):
        b, = desplegar([Encargo(LIBERTAS)], ZONA, MEDIODIA, AVISO)
        t = [x[0] for x in b.instantes()]
        self.assertEqual(t, sorted(t))
        self.assertEqual((t[0], t[-1]), (b.salida, b.regreso))


class Sru(unittest.TestCase):
    def test_estructura(self):
        b = desplegar([Encargo(LIBERTAS), Encargo(HELI, entrada=AVISO)], ZONA, MEDIODIA, AVISO)
        texto = srutxt({"nombre": "PRUEBA", "inicio": AVISO, "corriente": "c", "viento": "v", "objetos": [("PIW", 0.011, 40, 0.068)],
                        "error_deriva": 0.3, "fs": 1.1, "error_posicion": 0.1}, ZONA, MEDIODIA, b)
        lineas = texto.split("\r\n")
        for linea in ("\tDrift Start Time: 31/12/2026 6:00:00", "\tWind Factor1: 0.011", "\tWind Adjustment1: 0.068", "\tDrift Error:0.30",
                      '\t***** SEARCH AREA *****"', " \tPrediction Time: 31/12/2026 12:00:00", "\tPattern Type: Parallel Search",
                      "\tSRU Name: Salvamar Libertas"):
            self.assertIn(linea, lineas)
        self.assertEqual(sum("SRU Name" in l for l in lineas), 1)
        vertices = lineas.index("\tDistance, Bearing: ") - lineas.index("\tSRU Track Vertices: ") - 1
        self.assertIn(f"\tNumber of Legs: {vertices // 2}", lineas)
        self.assertRegex(texto, r"\tE  39 \d+(\.\d+)? N,  2 \d+(\.\d+)? E")


if __name__ == "__main__":
    unittest.main()
