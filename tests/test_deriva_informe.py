"""Informes de guardia. python -m unittest tests.test_deriva_informe"""
import importlib.util
import sys
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if any(importlib.util.find_spec(m) is None for m in ("opendrift", "reportlab")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt")

from deriva.despliegue import pod
from deriva.informe import Salida, Ventana, cierres, informe_unidad, informe_ventana, por_despliegue, resumen, ventanas

DIA = datetime(2026, 12, 30)
h = lambda horas: DIA + timedelta(hours=horas)
NADA = (None,) * 4
# Invierno: hora local = UTC + 1. Guardias, 07-14-21 UTC.
S = Salida("Caso A", "1", "Helimer", "Prioritaria +6 h", ("persona",), (h(12.5), h(13), h(15), h(15.5)), (h(12.5), h(13), h(15), h(15.5)),
           90, 0.1, 15.3, 1.0, 0.5, pod(1), True, hecho=1.0)


class Guardias(unittest.TestCase):
    def test_cortes_locales(self):
        invierno, verano = ventanas(date(2026, 12, 30)), ventanas(date(2026, 7, 1))
        self.assertEqual([v.inicio.hour for v in invierno], [7, 14, 21, 7])
        self.assertEqual([v.inicio.hour for v in verano], [6, 13, 20, 6])
        self.assertEqual([v.nombre for v in invierno], ["Mañana", "Tarde", "Noche", "Día completo"])
        self.assertEqual(ventanas(date(2026, 12, 30), 0)[3].inicio, datetime(2026, 12, 29, 23))
        with self.assertRaises(ValueError):
            ventanas(date(2026, 12, 30), 7)

    def test_noche_del_cambio_de_hora(self):
        noche = ventanas(date(2026, 10, 24))[2]
        self.assertEqual(noche.fin - noche.inicio, timedelta(hours=11))

    def test_cierres_solo_con_actividad(self):
        c = cierres([S], h(23))
        self.assertEqual([(v.tipo, v.nombre) for v in c], [("dia", "Día completo"), ("guardia", "Tarde"), ("guardia", "Mañana")])
        self.assertEqual(cierres([], h(23)), [])
        # Aún en la mar: cuenta también en la guardia siguiente.
        fuera = replace(S, real=(h(12.5), h(13), None, None), hecho=None)
        self.assertIn("Noche", [v.nombre for v in cierres([replace(fuera, plan=(h(12.5), h(13), h(22), h(23)))], h(22.5))])


class Cuentas(unittest.TestCase):
    manana, tarde, _, dia = ventanas(date(2026, 12, 30))

    def test_el_relevo_reparte_sin_duplicar(self):
        a, b, d = (resumen([S], v, h(30))["total"] for v in (self.manana, self.tarde, self.dia))
        for k in ("fuera_h", "zona_h", "area", "millas", "esfuerzo"):
            self.assertAlmostEqual(a[k] + b[k], d[k], msg=k)
        self.assertAlmostEqual(a["zona_h"], 1)
        self.assertAlmostEqual(d["esfuerzo"], 90 * 0.85 * 2 * 0.1)

    def test_lo_previsto_no_suma(self):
        r = resumen([replace(S, real=NADA, hecho=None)], self.dia, h(30))
        self.assertEqual((r["total"]["salidas"], r["total"]["zona_h"], len(r["previstas"])), (0, 0, 1))

    def test_faltan_datos(self):
        r = resumen([replace(S, hecho=None)], self.dia, h(30))
        self.assertEqual((r["faltan"], r["total"]["area"], r["filas"][0]["estado"]), (["Helimer"], 0, "en base, faltan datos"))
        self.assertAlmostEqual(r["total"]["zona_h"], 2)
        # Sin la hora de dejar la zona no se inventa que siguió hasta el cierre.
        r = resumen([replace(S, real=(h(12.5), h(13), None, h(15.5)), hecho=None)], self.dia, h(30))
        self.assertEqual(r["total"]["zona_h"], 0)

    def test_en_la_mar_al_cierre(self):
        r = resumen([S], self.manana, h(30))
        self.assertEqual(r["filas"][0]["estado"], "en la mar")
        self.assertAlmostEqual(r["total"]["fuera_h"], 1.5)

    def test_media_zona_en_el_mismo_tiempo(self):
        entera, media = S.hechos(), replace(S, hecho=0.5).hechos()
        self.assertAlmostEqual(entera["cobertura"], 1)
        self.assertAlmostEqual(media["cobertura"], 2)
        self.assertAlmostEqual(media["pos"], 0.25 * pod(2))
        self.assertEqual(replace(S, hecho=0.0).hechos()["pos"], 0)

    def test_pos_por_despliegue(self):
        filas = resumen([S, replace(S, unidad="B"), replace(S, unidad="C", despliegue="2", hecho=None)], self.dia, h(30))["filas"]
        uno, dos = por_despliegue(filas)
        self.assertAlmostEqual(uno[4], 2 * 0.5 * pod(1))
        self.assertIsNone(dos[4])

    def test_cambiar_de_zona_en_vuelo_no_es_otra_salida(self):
        a = replace(S, real=(h(12.5), h(13), h(14), h(14)), hecho=0.5, sigue=True)
        b = replace(S, despliegue="2", real=(h(14), h(14.1), h(15), h(15.5)), viene=True)
        t = resumen([a, b], ventanas(date(2026, 12, 30))[3], h(23))["total"]
        self.assertEqual((t["salidas"], t["unidades"]), (1, 1))
        self.assertAlmostEqual(t["fuera_h"], 3)
        self.assertEqual(a.estado(h(23)), "cambió de zona")

    def test_horas_imposibles(self):
        with self.assertRaisesRegex(ValueError, "orden"):
            replace(S, real=(h(13), h(12), None, None))
        with self.assertRaisesRegex(ValueError, "100"):
            replace(S, hecho=1.2)


class Pdf(unittest.TestCase):
    def test_salen(self):
        raro = replace(S, unidad="A & B <x>", notas="Línea 1\n<b>dos</b>", vertices=((39, 2.3), (39.1, 2.3), (39.1, 2.4), (39, 2.4)), puntos=((39, 2.3), (39.1, 2.4)), hallazgo=True)
        self.assertTrue(informe_unidad(raro, h(30)).startswith(b"%PDF"))
        self.assertTrue(informe_unidad(replace(S, real=NADA, hecho=None), h(30)).startswith(b"%PDF"))
        for v in ventanas(date(2026, 12, 30)):
            self.assertTrue(informe_ventana([raro, S, replace(S, real=NADA, hecho=None)] * 15, v, h(30)).startswith(b"%PDF"))
        self.assertTrue(informe_ventana([], Ventana("dia", "x", h(0), h(24)), h(30)).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
