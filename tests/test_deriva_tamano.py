"""El tamaño de zona que da más POS. python -m unittest tests.test_deriva_tamano"""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from deriva.areas import Zona, relieve
from deriva.despliegue import Encargo, desplegar, poc_en, pod
from deriva.geo import a_geo, a_plano
from deriva.tamano import C_MAX, C_MIN, optima
from deriva.unidades import Unidad

T0 = datetime(2026, 7, 1, 10)
E = 3.0


def nube(x=0.0, y=0.0, sx=1.0, sy=1.0, n=40000, semilla=0):
    s = E / np.sqrt(2 * np.log(2))   # la mitad, a menos de E
    a, b = np.random.default_rng(semilla).standard_normal((2, n)) * s
    return a_geo(a * sx + x, b * sy + y, 38.5, 5.5)


REDONDA = relieve(*nube())


class Tamano(unittest.TestCase):
    def test_como_los_graficos_del_manual(self):
        # Puntos de las figuras N-5 y N-6 del IAMSAR II, leídos a ojo.
        with patch("deriva.tamano.PLANO", 1.0), patch("deriva.tamano.C_MIN", 0.1), patch("deriva.tamano.C_MAX", 20):
            for zr, ideal, fs in ((3.7, False, 1.0), (17.6, False, 1.5), (12.7, True, 1.5), (40, False, 1.85)):
                z = optima(REDONDA, 0, zr * E ** 2, ideal)
                self.assertAlmostEqual(np.sqrt(z.area_mn2) / 2 / E, fs, delta=0.12, msg=str((zr, ideal)))

    def test_zona_fija_se_busca_entera(self):
        u = Unidad("Sola", "salvamar", "", 38.45, 5.45, 25, 15, 12, 3, 10)
        mia = Zona(38.52, 5.53, 6.0, 3.0, 40.0)
        with patch("deriva.despliegue.llegadas", lambda us, d: [([(x.lat, x.lon), d], 5.0, 0.3) for x in us]):
            libre, = desplegar([Encargo(u)], mia, T0 + timedelta(hours=5), T0, REDONDA)
            fija, = desplegar([Encargo(u)], mia, T0 + timedelta(hours=5), T0, REDONDA, fija=True)
        self.assertEqual(fija.entera, mia)
        self.assertAlmostEqual(fija.zona.area_mn2, 18, places=6)
        self.assertAlmostEqual(fija.cobertura, fija.esfuerzo_mn2 / 18, places=6)
        self.assertGreaterEqual(libre.pos, fija.pos * 0.98)

    def test_mas_esfuerzo_mas_zona_y_mas_pos(self):
        zs = [(e, optima(REDONDA, 30, e)) for e in (2, 10, 50, 250)]
        pos = [z.poc * pod(e / z.area_mn2, False) for e, z in zs]
        self.assertEqual(pos, sorted(pos))
        self.assertEqual([z.area_mn2 for _, z in zs], sorted(z.area_mn2 for _, z in zs))
        self.assertTrue(all(C_MIN - 1e-9 <= e / z.area_mn2 <= C_MAX + 1e-9 for e, z in zs))

    def test_va_al_foco_mayor(self):
        a, b = nube(-15, 0, 0.5, 0.5, 30000), nube(15, 0, 0.5, 0.5, 10000)
        z = optima(relieve(*(np.concatenate(c) for c in zip(a, b))), 90, 10)
        x, y = a_plano(z.lat, z.lon, 38.5, 5.5)
        self.assertLess(np.hypot(x + 15, y), 2)

    def test_la_poc_es_la_del_mapa(self):
        for eje in (0, 37, 140):
            z = optima(REDONDA, eje, 20)
            self.assertAlmostEqual(z.poc, poc_en(z, REDONDA), delta=0.01)
            self.assertAlmostEqual(z.poc, float(z.contiene(*nube(semilla=1)).mean()), delta=0.02)

    def test_extremos(self):
        self.assertIsNone(optima(REDONDA, 0, 0))
        self.assertGreaterEqual(optima(REDONDA, 0, 0.01).area_mn2, 0.2)
        self.assertGreater(optima(REDONDA, 0, 1e5).poc, 0.95)


class EnElDespliegue(unittest.TestCase):
    def desplegar(self, zona, cobertura=None, r=REDONDA, **k):
        u = [Encargo(Unidad(n, "salvamar", "B", 38.5, 5.0, 28, 15, 13, 3.5), barrido_mn=0.5, horas=4) for n in "AB"]
        return desplegar(u, zona, T0 + timedelta(hours=6), T0, r, cobertura=cobertura, **k)

    def test_gana_a_la_zona_fija_y_puede_salirse(self):
        zona = Zona(38.5, 5.5, 3, 3, 0, 0.3)
        fijo, libre = (self.desplegar(zona, c) for c in (1.0, None))
        self.assertGreater(sum(b.pos for b in libre), sum(b.pos for b in fijo) * 1.2)
        self.assertGreater(sum(b.zona.area_mn2 for b in libre), zona.area_mn2)
        self.assertLessEqual(sum(b.zona.area_mn2 for b in fijo), zona.area_mn2 + 1e-6)
        self.assertLess(sum(poc_en(b.zona, REDONDA, zona) for b in libre), 0.31)

    def test_si_se_va_lejos_cuenta_ese_viaje(self):
        lejos = relieve(*nube(20, 0))
        b = self.desplegar(Zona(38.5, 5.5, 3, 3, 0), r=lejos)[0]
        self.assertGreater(b.millas, 35)
        self.assertLess(abs(b.zona.lon - 5.5 - 20 / 60 / np.cos(np.radians(38.5))), 0.1)

    def test_sin_mapa_como_antes(self):
        for b in self.desplegar(Zona(38.5, 5.5, 20, 20, 0), r=None):
            self.assertAlmostEqual(b.cobertura, 1)


if __name__ == "__main__":
    unittest.main()
