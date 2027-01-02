"""Visibilidad, techo y tablas de barrido. Los números de las tablas son inventados: las del manual no van en el repositorio."""
import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from unittest import mock

from deriva import tablas, visibilidad as V
from deriva.areas import Zona
from deriva.despliegue import Encargo, desplegar
from deriva.unidades import FLOTA

AHORA, H = datetime(2026, 12, 31, 17, 40), timedelta(hours=1)
HELI, LIBERTAS = FLOTA[0], FLOTA[3]
TAF = """TAF LEIB 311400Z 3115/0115 33008KT 9999 FEW040 TX16/0112Z TN06/0106Z
  PROB30 TEMPO 3121/0103 3000 SHRA BKN008
  BECMG 0103/0105 0800 FG OVC002
  BECMG 0109/0111 CAVOK
  TEMPO 0111/0115 25017G27KT"""
INVENTADAS = {"fuente": "tabla inventada", "visibilidad_mn": {"aerea": [1, 3], "buque": [3, 5]}, "buque": {"persona": [0.2, 0.9]},
              "helicoptero": {"100": {"persona": [0, 0.4]}, "200": {"persona": [0, 0.2]}}, "avion": {"100": {"persona": [0, 0.1]}},
              "velocidad": {"helicoptero": {"kt": [60, 100], "persona": [1.4, 1.0]}, "avion": {"kt": [100, 200], "persona": [1, 0.5]}}}


class Partes(unittest.TestCase):
    def test_metar(self):
        self.assertEqual(V.leer_metar("METAR LEPA 311730Z 33012KT 9999 FEW028 13/03 Q1017 NOSIG", AHORA), ("LEPA", datetime(2026, 12, 31, 17, 30), 10000, None))
        # Ni el fenómeno previsto ni el alcance en pista son la visibilidad de ahora; FEW y SCT no hacen techo.
        self.assertEqual(V.leer_metar("LEIB 010030Z AUTO 01003KT 0400 R24/0600 FG SCT001 BKN003 OVC010 08/08 Q1020 BECMG 5000", AHORA), ("LEIB", datetime(2027, 1, 1, 0, 30), 400, 300))
        self.assertEqual(V.leer_metar("METAR LEMH 311700Z 01003KT CAVOK 08/08 Q1020", AHORA)[2:], (10000, None))
        self.assertIsNone(V.leer_metar("METAR LEMH 311700Z NIL", AHORA))

    def test_taf(self):
        a, t = V.leer_taf(TAF, AHORA)
        self.assertEqual((a, t.desde, t.hasta), ("LEIB", datetime(2026, 12, 31, 15), datetime(2027, 1, 1, 15)))
        d = datetime(2027, 1, 1)
        self.assertEqual([t.en(d + k * H) for k in (2, 3, 8, 10, 11)], [(10000, None), (800, 200), (800, 200), (800, 200), (10000, None)])
        self.assertEqual(t.ratos[0], (d - 3 * H, d + 3 * H, 30, 3000, 800))
        self.assertIsNone(V.leer_taf("TAF LEIB 311400Z 3115/0115 CNL", AHORA))

    def test_hora_24(self):
        _, t = V.leer_taf("TAF LEPA 311100Z 3112/3124 33008KT 9999 FM312000 33010KT 4000 BR", AHORA)
        self.assertEqual((t.hasta, t.en(AHORA)[0], t.en(AHORA + 3 * H)[0]), (datetime(2027, 1, 1), 10000, 4000))


class Juntar(unittest.TestCase):
    METAR = {"LEIB": (datetime(2026, 12, 31, 17, 30), 6000, 700)}
    TAFS = {"LEIB": V.leer_taf(TAF, AHORA)[1]}

    def cielo(self, a, b, lat=38.8, lon=1.2, **mas):
        return V.juntar(AHORA + a * H, AHORA + b * H, lat, lon, *({"metar": self.METAR, "taf": self.TAFS} | mas).values())

    def test_lo_peor_del_aeropuerto_proximo(self):
        c = self.cielo(0, 2)
        self.assertAlmostEqual(c.mn, 6000 / 1852)
        self.assertEqual((c.techo_ft, c.avisos), (700, ()))
        self.assertIn("METAR de Ibiza de las 17:30", c.fuente)

    def test_luego_solo_el_taf_y_avisa_de_los_ratos(self):
        c = self.cielo(5, 8)
        self.assertAlmostEqual(c.mn, 10000 / 1852)
        self.assertEqual(c.avisos, ("TAF de Ibiza: 30 % de probabilidad de visibilidad de 3000 m y techo a 800 ft, de 21 a 03 UTC",))
        self.assertAlmostEqual(self.cielo(8, 11).mn, 800 / 1852)

    def test_sin_dato_lo_dice(self):
        for c in (self.cielo(0, 2, 38.0, 3.2), self.cielo(20, 26), self.cielo(0, 2, metar={}, taf={})):
            self.assertEqual((c.mn, c.fuente), (V.SIN_DATO_MN, ""))
            self.assertIn("a mano", c.avisos[0])

    def test_un_caso_antiguo_no_mira_los_partes_de_hoy(self):
        with mock.patch.object(V.datos, "_ahora", lambda: AHORA), mock.patch.object(V, "_partes", side_effect=AssertionError):
            self.assertEqual(V.Automatica(38.8, 1.2)(AHORA - 48 * H, AHORA - 44 * H).fuente, "")

    def test_basta_un_servidor_y_se_piden_todos(self):
        pedidos = []

        class Sesion:
            def get(self, url, **_):
                pedidos.append(url)
                if "aviationweather" in url:
                    raise OSError("504")
                a = url[-8:-4]
                return mock.Mock(text=f"2026/12/31 17:30\n{a} 311730Z 33012KT 9000 13/03 Q1017\n" if "metar" in url else TAF.replace("LEIB", a))
        with mock.patch.object(V.datos, "_sesion", Sesion):
            metar, taf = V._partes_leer(AHORA)
        self.assertEqual((set(metar), set(taf)), (set(V.AEROPUERTOS),) * 2)
        self.assertEqual(metar["LEPA"][1], 9000)


class Barrido(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.NamedTemporaryFile("w", suffix=".json")
        self.addCleanup(self.f.close)
        json.dump(INVENTADAS, self.f)
        self.f.flush()
        self.usar(self.f.name)

    def usar(self, ruta):
        e = mock.patch.dict(os.environ, DERIVA_TABLAS=ruta)
        e.start()
        self.addCleanup(tablas.leer.cache_clear)
        self.addCleanup(e.stop)
        tablas.leer.cache_clear()

    def plan(self, unidad=HELI, cielo=V.Cielo(3, "x"), **mas):
        return desplegar([Encargo(unidad, **mas)], Zona(39.05, 2.635, 16, 13, 119, 0.5), datetime(2026, 12, 31, 12), datetime(2026, 12, 31, 6), cielo=lambda *_: cielo)[0]

    def test_interpola_entre_casillas(self):
        u = replace(HELI, altura_m=150)
        self.assertAlmostEqual(tablas.barrido(u, "persona", 3), 0.3)
        self.assertAlmostEqual(tablas.barrido(u, "persona", 2), 0.15)
        self.assertAlmostEqual(tablas.barrido(LIBERTAS, "persona", 1.5), 0.1)  # por debajo de la tabla, en proporción
        self.assertIsNone(tablas.barrido(HELI, "balsa", 3))
        self.assertAlmostEqual(tablas.factor_velocidad(replace(u, busqueda_kt=80), "persona"), 1.2)

    def test_altura_automatica(self):
        alta = replace(HELI, altura_m=400)
        b = self.plan(alta, altura_auto=True)
        self.assertEqual(b.unidad.altura_m, 150); self.assertIn("persona en el agua", b.altura_de)
        self.assertFalse(any("Altura de búsqueda" in a for a in b.avisos))
        self.assertEqual(self.plan(alta).unidad.altura_m, 400)          # lo puesto a mano manda
        nubes = self.plan(alta, V.Cielo(5, "x", 450, "METAR"), altura_auto=True)          # 450 ft son 137 m, menos el margen
        self.assertEqual(nubes.unidad.altura_m, 90); self.assertIn("techo de nubes", nubes.altura_de)
        self.assertEqual(self.plan(LIBERTAS, altura_auto=True).unidad.altura_m, LIBERTAS.altura_m)

    def test_el_plan_usa_la_tabla(self):
        b = self.plan()
        self.assertAlmostEqual(b.barrido_mn, 0.3 * 1.4)
        self.assertEqual(b.barrido_de, "tabla inventada")
        self.assertAlmostEqual(self.plan(LIBERTAS, V.Cielo(9, "x")).barrido_mn, 0.3)  # nunca más que el ejemplo para una salvamar

    def test_sin_visibilidad_no_se_busca(self):
        self.assertIn("barrido de cero", self.plan(cielo=V.Cielo(1, "x")).aviso)

    def test_techo_por_debajo_de_la_altura(self):
        self.assertTrue(any("Techo" in a for a in self.plan(cielo=V.Cielo(5, "x", 400, "METAR de Palma")).avisos))
        self.assertFalse(any("Techo" in a for a in self.plan(cielo=V.Cielo(5, "x", 1500, "METAR de Palma")).avisos))

    def test_lo_escrito_a_mano_manda(self):
        b = self.plan(cielo=V.Cielo(2, "x"), barrido_mn=0.7)
        self.assertAlmostEqual(b.barrido_mn, 0.7 * 1.4)
        self.assertTrue(any("reducir manualmente" in a for a in b.avisos))

    def test_sin_tablas_sigue_como_antes_y_avisa(self):
        self.usar("/no/hay.json")
        b = self.plan(cielo=V.Cielo(1, "x"))
        self.assertAlmostEqual(b.barrido_mn, 0.1 * 1.5)
        self.assertTrue(any("no incluida en el ancho de barrido" in a for a in b.avisos))

    def test_tablas_estropeadas(self):
        self.usar(__file__)
        with self.assertRaises(ValueError):
            tablas.leer()


if __name__ == "__main__":
    unittest.main()
