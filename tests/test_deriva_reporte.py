"""SAR Report. python -m unittest tests.test_deriva_reporte"""
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if any(importlib.util.find_spec(m) is None for m in ("opendrift", "reportlab", "contourpy")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt")

from deriva import reporte as R
from deriva.informe import Salida

T0 = datetime(2026, 12, 31, 9)
ZONA = ((39.18, 2.38), (39.16, 2.43), (39.10, 2.40), (39.12, 2.35))
TRAZA = ((39.16, 2.43), (39.10, 2.40), (39.101, 2.395), (39.161, 2.425))
AHORA = T0 + timedelta(hours=12)


def horas(*m):
    return tuple(None if x is None else T0 + timedelta(minutes=x) for x in m)


def salida(unidad="Helimer", real=(0, 15, 105, 120), hecho=1.0, **k):
    base = dict(caso="Prueba", despliegue="a", unidad=unidad, zona="Prioritaria +6 h", objetos=("persona",), plan=horas(0, 15, 105, 120), real=horas(*real), busqueda_kt=60,
                barrido_mn=0.15, area_mn2=9.0, cobertura=1.3, poc=0.27, pod=0.88, ideal=False, hecho=hecho, vertices=ZONA, puntos=TRAZA)
    return Salida(**(base | k))


def busqueda(*salidas, **k):
    base = dict(tipos=("helicoptero",) * len(salidas), lkp=(39.17, 2.33), inicio=T0 - timedelta(hours=2), aviso=T0, instante=T0 + timedelta(hours=1),
                zona=dict(nombre="Prioritaria +6 h", vertices=ZONA, largo=4, ancho=3, eje=113, area=17), tiempo=((T0, 333, 6, None, None),), olas=(0.8, 1.2))
    return R.Busqueda(salidas, **(base | k))


def reporte(*b, numero=1, estado="curso", **k):
    return R.Reporte("Prueba", numero, "Persona en el agua", estado, b, **k)


class Reporte(unittest.TestCase):
    def test_solo_cuenta_lo_confirmado(self):
        c = busqueda(salida(), salida("Avión", (0, 15, None, None), None), salida("Buque", (None,) * 4, None)).cuentas(AHORA)
        self.assertEqual((c["calculadas"], c["faltan"], c["sin_salir"]), (1, ["Avión"], ["Buque"]))
        self.assertAlmostEqual(c["area"], salida().hechos()["area"])
        self.assertGreater(c["area_plan"], c["area"])

    def test_lo_del_futuro_no_es_hecho(self):
        b = busqueda(salida())
        self.assertEqual(b.cuentas(T0 + timedelta(minutes=30))["calculadas"], 0)
        self.assertEqual(len(R._sucesos(reporte(b), T0 + timedelta(minutes=30))), 4)

    def test_cambio_de_zona_en_la_cronologia(self):
        a, b = busqueda(salida(real=(0, 15, 60, 60), sigue=True)), busqueda(salida(real=(60, 65, 105, 120), viene=True, despliegue="b"))
        t = " ".join(q for _, q in R._sucesos(reporte(a, b), AHORA))
        self.assertEqual([t.count(x) for x in ("salida de base", "llegada a base", "cambio de zona")], [1, 1, 1])

    def test_tipo_de_parte(self):
        b = busqueda(salida())
        self.assertEqual([reporte(b, numero=n, estado=e).tipo for n, e in ((1, "curso"), (2, "curso"), (1, "cerrado"))], ["Inicial", "De seguimiento", "Final"])
        for malo in (dict(estado="otro"), dict(b=())):
            with self.assertRaises(ValueError):
                reporte(*malo.get("b", (b,)), estado=malo.get("estado", "curso"))

    def test_avisa_de_las_contradicciones(self):
        fuera = salida(real=(0, 15, None, None), hecho=None)
        pegas = " ".join(R._pegas(reporte(busqueda(fuera), estado="hallado"), AHORA))
        self.assertIn("no consta en base: Helimer", pegas)
        self.assertIn("ninguna unidad tiene marcado el hallazgo", pegas)

    def test_texto(self):
        otra = busqueda(salida(plan=horas(300, 315, 405, 420), real=(300, 315, 405, 420), hecho=0.5, despliegue="b"))
        t = R.texto(reporte(otra, busqueda(salida(notas="Boya avistada")), numero=2, campos={"planes": "Relevo a las 22"}), AHORA)
        for x in ("SIMULACIÓN", "N.º 2 · DE SEGUIMIENTO", "Ola: de 0,8 a 1,2 m", "50 % de su zona", "Boya avistada", "Relevo a las 22", R.NO_SUMA, "Por rellenar"):
            self.assertIn(x, t)
        self.assertLess(t.index("Boya avistada"), t.index("50 % de su zona"))
        self.assertNotIn("ANÁLISIS", t)
        self.assertIn("ANÁLISIS", R.texto(reporte(otra, estado="cerrado", simulacion=False), AHORA))

    def test_pdf(self):
        largo = {k: "Texto. " * 150 for k in ("resumen", "planes", "hipotesis", "comunicaciones", "positivo", "mejorar")}
        self.assertTrue(R.sar_report(reporte(busqueda(salida(vertices=(), puntos=(), hecho=0.0, notas="x " * 700)), estado="cerrado", campos=largo), AHORA).startswith(b"%PDF"))
        self.assertTrue(R.sar_report(reporte(busqueda(salida(real=(None,) * 4, hecho=None), tiempo=(), olas=())), AHORA).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
