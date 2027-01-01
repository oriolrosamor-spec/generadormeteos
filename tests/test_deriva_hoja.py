"""Informe backtrack y forward."""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

from deriva import Ajustes, Caso, Serie, calcular, hoja_deriva
from deriva.hoja_deriva import Aceptada, Deriva, Paso, Viaje, _al, _conclusion, _por_milla, curvas, informe_deriva, sitio
from deriva.web.calculo import _relieve

T0 = datetime(2026, 5, 1, 12)


def deriva(atras, costa=0.0, **k):
    signo = -1 if atras else 1
    r = calcular(Caso(39.2, 2.6, T0.replace(tzinfo=timezone.utc), "persona", Serie.constante(270, 15), Serie.constante(90, 0.5),
                      ajustes=Ajustes(horizontes_h=(6, 24), hacia_atras=atras, particulas=1000, costa=False)))
    caja = lambda z: (z.lat, z.lon, z.area_mn2, tuple(z.vertices))
    pasos = tuple(Paso(h.horas, T0 + signo * timedelta(hours=h.horas), costa, h.viento, h.corriente, caja(h.prioritaria), caja(h.amplia), _relieve(h.relieve), ((39.3, 2.4),))
                  for h in r.horizontes)
    return Deriva(**({"nombre": "Prueba", "objeto": "Persona en el agua", "atras": atras, "lkp": (39.2, 2.6), "inicio": T0, "ultima": T0, "pasos": pasos,
                      "fuentes": {"Viento": "a mano"}} | k))


class Hoja(unittest.TestCase):
    def test_sale_en_los_dos_sentidos(self):
        for atras in (True, False):
            pdf = informe_deriva(deriva(atras), T0)
            self.assertTrue(pdf.startswith(b"%PDF"))
            self.assertEqual(pdf.count(b"/Type /Page\n"), 3)

    def test_la_conclusion_apunta_al_lado_bueno(self):
        # Todo empuja hacia el este: venía del oeste y va hacia el este.
        self.assertIn("mn al O (", _conclusion(deriva(True))[1][1])
        self.assertIn("mn al E (", _conclusion(deriva(False))[1][1])
        self.assertEqual([_al(x) for x in (0, 90, 202, 359)], ["N", "E", "SSO", "N"])

    def test_las_curvas_encierran_su_parte(self):
        v = [[4, 3], [2, 1]]
        self.assertEqual(curvas(v, (0.4, 0.7, 0.9)), {0.4: 4, 0.7: 3, 0.9: 2})

    def test_los_rotulos_no_se_pisan(self):
        l = np.array([(x, abs(x - 50)) for x in range(101)], float)
        self.assertEqual(sitio(l, [], 10), (50, 0))
        x, y = sitio(l, [(50, 0)], 10)
        self.assertGreaterEqual(max(abs(x - 50) / 2.2, y), 10)

    def test_la_costa_manda_si_casi_todo_esta_en_ella(self):
        self.assertTrue(_conclusion(deriva(True, 0.8))[0][1].startswith("Origen principal en la propia costa: 80 %"))
        self.assertIn("búsqueda por tierra", _conclusion(deriva(False, 0.3))[0][1])

    def test_la_busqueda_aceptada_va_en_el_forward(self):
        v = ((39.3, 2.6), (39.3, 2.8), (39.2, 2.8), (39.2, 2.6))
        for propia, optima in ((False, None), (True, 0.2)):
            b = Aceptada(24, T0, propia, not propia, v, 40, 0.4, 0.15, optima, (("Salvamar", T0, T0 + timedelta(hours=4), 40, 0.4, 0.4, 0.15),))
            self.assertGreater(len(informe_deriva(deriva(False, busqueda=b), T0)), len(informe_deriva(deriva(False), T0)))

    def test_todo_en_la_costa_y_derrota(self):
        solo = (Paso(6, T0, 1.0, (0, 0), (0, 0), puntos=((39.3, 2.4), (39.31, 2.41))),)
        self.assertTrue(informe_deriva(deriva(True, pasos=solo), T0).startswith(b"%PDF"))
        self.assertTrue(informe_deriva(deriva(False, hasta=(39.4, 2.7), ultima=T0 + timedelta(hours=5)), T0).startswith(b"%PDF"))

    def test_travesia_por_horas_de_reloj(self):
        """Salió y no llegó: no hay partida desde la que contar, y los vértices salen aunque todo quede lejos."""
        w = Viaje((T0 - timedelta(hours=48), T0 - timedelta(hours=24)), (4, 4), "Dellys", "Cabrera", ((39.14, 2.94),))
        d = deriva(False, hasta=(39.4, 2.7), viaje=w)
        cuando, texto = _conclusion(d)[0]
        self.assertEqual(cuando, "01/05 20:00")
        self.assertNotIn("mn al", texto)
        lejos = tuple(replace(d.pasos[0], horas=h) for h in (56, 62, 68, 80, 104))
        with mock.patch("deriva.hoja_deriva._rayada", wraps=hoja_deriva._rayada) as tablas:
            self.assertTrue(informe_deriva(replace(d, pasos=lejos), T0).startswith(b"%PDF"))
            informe_deriva(deriva(False, pasos=lejos), T0)
        filas = [c.args[1] for c in tablas.call_args_list if c.args[0][0] == "RECUADRO DEL 50 %"]
        self.assertEqual([len(f) for f in filas], [4, 4])

    def test_poc_por_milla_solo_si_la_zona_es_enorme(self):
        p = deriva(False).pasos[0]
        self.assertIsNone(_por_milla(p))
        t = _por_milla(replace(p, prioritaria=(38, 3, 5000, p.prioritaria[3])))
        self.assertIn("alrededor del 0,010 %", t)
        self.assertIn("alrededor del 1,0 %", t)

    def test_poc_pod_y_pos(self):
        """POS = POC × POD en cada fila, y con búsqueda aceptada no sale la tabla orientativa."""
        filas = lambda d: [c.args for c in self._tablas(d) if c.args[0][0] == "COBERTURA"]
        (_, f, _), = filas(deriva(False))
        self.assertEqual([x.text.replace(" %", "") for x in f[2][2:]], ["50", "63", "32"])
        v = ((39.3, 2.6), (39.3, 2.8), (39.2, 2.8), (39.2, 2.6))
        b = Aceptada(24, T0, False, True, v, 40, 0.4, 0.15, None, (("Salvamar", T0, T0 + timedelta(hours=4), 40, 0.4, 0.4, 0.15),))
        self.assertFalse(filas(deriva(False, busqueda=b)) or filas(deriva(True)))

    def _tablas(self, d):
        with mock.patch("deriva.hoja_deriva._rayada", wraps=hoja_deriva._rayada) as t:
            informe_deriva(d, T0)
        return t.call_args_list

    def test_sin_monte_carlo_no_hay_informe(self):
        with self.assertRaises(ValueError):
            deriva(True, pasos=(Paso(6, T0, 0.0, (0, 0), (0, 0)),))


if __name__ == "__main__":
    unittest.main()
