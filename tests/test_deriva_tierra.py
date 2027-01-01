import unittest
from datetime import datetime

import numpy as np

from deriva.areas import Zona, relieve
from deriva.despliegue import SOBRE_TIERRA, Encargo, _tierra, desplegar
from deriva.geo import a_geo
from deriva.unidades import FLOTA

AZAR = np.random.default_rng(1)
MEDIOS = [Encargo(FLOTA[0]), Encargo(next(u for u in FLOTA if u.nombre == "Salvamar Mimosa"))]


def reparto(lat, lon, **mas):
    la, lo = a_geo(AZAR.normal(0, 5, 4000), AZAR.normal(0, 4, 4000), lat, lon)
    b = desplegar(MEDIOS, Zona(lat, lon, 14, 11, 30, .5), datetime(2026, 12, 30, 12), datetime(2026, 12, 30, 8), relieve(la, lo), 10, **mas)
    return [x for x in b if not x.aviso]


def pisa(b):
    return any(_tierra(*np.array(x.puntos).T).any() for x in b)


class SinTierra(unittest.TestCase):
    def test_en_la_costa_el_area_se_va_al_agua(self):
        self.assertTrue(pisa(reparto(39.47, 2.65)))
        for mas in ({}, {"cobertura": 1.0}):
            b = reparto(39.47, 2.65, mar=True, **mas)
            self.assertTrue(b)
            self.assertFalse(pisa(b))
            self.assertGreater(sum(x.pos for x in b), 0.1)

    def test_en_alta_mar_no_cambia_nada(self):
        AZAR.bit_generator.state = np.random.default_rng(5).bit_generator.state
        a = reparto(38.1, 3.0)
        AZAR.bit_generator.state = np.random.default_rng(5).bit_generator.state
        b = reparto(38.1, 3.0, mar=True)
        self.assertEqual([x.zona for x in a], [x.zona for x in b])

    def test_sin_hueco_en_el_agua_se_busca_y_se_avisa(self):
        b = reparto(41.65, -4.7, mar=True)   # Valladolid
        self.assertTrue(all(SOBRE_TIERRA in x.avisos for x in b))


if __name__ == "__main__":
    unittest.main()
