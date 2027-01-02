"""Planes de acción en PDF. python -m unittest tests.test_deriva_accion"""
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if any(importlib.util.find_spec(m) is None for m in ("opendrift", "reportlab", "contourpy")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt")

from deriva import accion as A

T0 = datetime(2026, 12, 31, 9)
ZONA = ((39.18, 2.38), (39.16, 2.43), (39.10, 2.40), (39.12, 2.35))


def unidad(nombre="Helimer", tipo="helicoptero", **k):
    base = dict(base="Palma", altura_m=150, horas=tuple(T0 + timedelta(minutes=m) for m in (0, 15, 105, 120)), puntos=((39.16, 2.43), (39.10, 2.40), (39.101, 2.395), (39.161, 2.425)),
                vertices=ZONA, busqueda_kt=60, separacion_mn=0.12, barrido_mn=0.15, cobertura=1.3, area_mn2=9, poc=0.27, pod=0.88, pos=0.23, tiempo=((T0, 333, 6, None, None),))
    return A.Unidad(nombre, tipo, **(base | k))


def caso(**k):
    return A.Caso("Prueba", "Persona en el agua", (39.17, 2.33), T0, T0, T0, dict(nombre="Prioritaria", vertices=ZONA, largo=4, ancho=3, eje=113, area=17), 0.5, 0.4, **k)


class Accion(unittest.TestCase):
    def test_una_hoja_por_unidad_y_general(self):
        us = [unidad(), unidad("Avión", "avion"), unidad("Salvamar", "salvamar"), unidad("Buque", "remolcador")]
        todo, una = A.sar_action(caso(), us, T0), A.sar_action(caso(), us, T0, "Helimer")
        self.assertTrue(todo.startswith(b"%PDF") and una.startswith(b"%PDF"))
        self.assertEqual(una.count(b"/Type /Page\n"), 1)
        self.assertGreaterEqual(todo.count(b"/Type /Page\n"), 5)

    def test_version_nueva(self):
        v2 = caso(version=2, actualizado=T0, cambios=("La zona se mueve",))
        self.assertTrue(A.sar_action(v2, [unidad(en_curso=True, cambios=("Entra antes",)), unidad("Avión", "avion")], T0).startswith(b"%PDF"))
        self.assertEqual(A._version(caso(), ("x",)), [])
        self.assertEqual(len(A._version(v2, ())), 2)
        with self.assertRaises(ValueError):
            A.sar_action(caso(version=2), [unidad()], T0)

    def test_rechaza_planes_incompletos(self):
        for malo in (dict(puntos=((39, 2),)), dict(horas=(T0, T0 - timedelta(1), T0, T0))):
            with self.assertRaises(ValueError):
                unidad(**malo)
        with self.assertRaises(ValueError):
            A.sar_action(caso(), [], T0)
        with self.assertRaises(ValueError):
            A.sar_action(caso(), [unidad()], T0, "Otra")

    def test_fms(self):
        from deriva import fms, patrones
        t = patrones.cuadro(0.9, 120, (39.0, 2.95), 131)
        ss = unidad("Helimer (AW139)", patron="SS", puntos=tuple(map(tuple, t.puntos)), vertices=tuple(map(tuple, t.contorno)), separacion_mn=t.separacion_mn, medida=t.medida)
        v = {k: x[1] for k, x in fms.pagina(ss).teclas.items()}
        self.assertEqual((v["1L"], v["2R"], v["3L"], v["4L"]), ("N39°00.0 E002°57.0", "131°", "1.0NM", "60"))
        self.assertAlmostEqual(float(v["4R"][:-2]), fms._mn((t.zona.largo_mn - t.separacion_mn) / 2), places=6)     # la traza, no lo barrido
        self.assertEqual(fms._posicion(-33.999, -112.0199), "S33°59.9 W112°01.2")
        ps = unidad("Helimer (AW139)", separacion_mn=0.04, barrido_mn=0.04, cobertura=1)
        self.assertIsNone(fms.pagina(ps))                       # sin ver su página, no se inventa
        self.assertTrue(any("0,4" in a for a in fms.avisos(ps)))
        self.assertEqual(fms.avisos(ss), [])
        for u in (ss, ps):
            self.assertEqual(A.sar_action(caso(), [u], T0).count(b"/Type /Page\n"), A.sar_action(caso(), [unidad("Otro", patron=u.patron, puntos=u.puntos, vertices=u.vertices, medida=u.medida)], T0).count(b"/Type /Page\n") + 1)
        self.assertFalse(fms.lo_lleva(unidad("CN-235", "avion")) or fms.lo_lleva(unidad("Cuco")))


if __name__ == "__main__":
    unittest.main()
