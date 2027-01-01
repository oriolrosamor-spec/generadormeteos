"""Motor de deriva contra soluciones conocidas. python -m unittest tests.test_deriva"""
import importlib.util
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if importlib.util.find_spec("opendrift") is None:
    raise unittest.SkipTest("Falta OpenDrift: pip install -r deriva/requirements.txt")

import numpy as np

from deriva import Ajustes, Caso, Serie, calcular, iamsar, montecarlo
from deriva.areas import mapa_probabilidad, rectangulo_de_circulos, rectangulo_de_particulas, relieve
from deriva.geo import a_plano, leer_coordenada, texto_posicion
from deriva.objetos import NOMBRES, abatimiento_kt, propiedades, tabla

HORA = datetime(2026, 12, 30, 8, tzinfo=timezone.utc)
LAT, LON = 38.5, 5.5  # mar abierto, al sureste de Menorca
SIN_ERROR = dict(error_viento_kt=0, error_corriente_kt=0, particulas=2000)


def caso(horas=(24,), viento=None, corriente=None, objeto="persona", hora_hasta=None, fin=None, **ajustes):
    return Caso(LAT, LON, HORA, objeto, viento, corriente, hora_hasta=hora_hasta,
                lat_hasta=fin and fin[0], lon_hasta=fin and fin[1],
                ajustes=Ajustes(horizontes_h=horas, **ajustes))


def nube(c, h):
    lat, lon, _ = next(iter(montecarlo.calcular(c)[h].values()))
    return a_plano(lat, lon, LAT, LON)


class Geometria(unittest.TestCase):
    def test_coordenadas(self):
        for texto, valor in (("39.55", 39.55), ("39°33,56'N", 39.559333), ("39 33.56 N", 39.559333),
                             ("002°37'30\"W", -2.625), ("N 39 30", 39.5), ("-2.5", -2.5), ("2 30 O", -2.5)):
            self.assertAlmostEqual(leer_coordenada(texto), valor, places=5, msg=texto)
        for malo in ("", "39 75 N", "norte", "N 39 S"):
            with self.assertRaises(ValueError, msg=malo):
                leer_coordenada(malo)

    def test_texto_no_da_60_minutos(self):
        self.assertEqual(texto_posicion(39.99999, -2.5), "40°00.0'N 002°30.0'W")

    def test_rectangulo_encierra_los_circulos(self):
        z = rectangulo_de_circulos([(0, 0, 1), (10, 0, 2)], 90, LAT, LON)
        self.assertAlmostEqual(z.largo_mn, 13)
        self.assertAlmostEqual(z.ancho_mn, 4)
        self.assertAlmostEqual(z.eje, 90)

    def test_rectangulo_de_particulas_y_mapa(self):
        rng = np.random.default_rng(1)
        lat, lon = LAT + rng.normal(0, 5 / 60, 20000), LON + rng.normal(0, 1 / 60, 20000)
        for poc in (0.5, 0.9):
            z = rectangulo_de_particulas(lat, lon, poc)
            self.assertAlmostEqual(z.poc, poc, delta=0.005)
            self.assertLess(min(z.eje, 180 - z.eje), 3)  # eje norte-sur
        self.assertAlmostEqual(sum(c.poc for c in mapa_probabilidad(lat, lon)), 1)

    def test_relieve_conserva_la_probabilidad_y_la_forma(self):
        rng = np.random.default_rng(2)
        coseno = np.cos(np.radians(LAT))
        lat, lon = LAT + rng.normal(0, 6 / 60, 5000), LON + rng.normal(0, 2 / 60 / coseno, 5000)
        r = relieve(lat, lon)
        self.assertAlmostEqual(r.densidad.sum() * r.lado_mn ** 2, 1, delta=0.01)
        self.assertAlmostEqual(r.densidad.max() * 2 * np.pi * 6 * 2, 1, delta=0.12)
        lats, lons = r.centros
        i, j = np.unravel_index(r.densidad.argmax(), r.densidad.shape)
        self.assertLess(abs(lats[i] - LAT) * 60, 2)
        self.assertLess(abs(lons[j] - LON) * 60 * coseno, 1)


class Abatimiento(unittest.TestCase):
    def test_ejemplo_del_manual(self):
        # Manual SAR II, 4.4.2: persona en el agua con 20 nudos -> 0,29 nudos.
        p, = propiedades("persona", [(0.011, 0.07, 0)])
        self.assertAlmostEqual(float(abatimiento_kt(p, 20, "R")[0]), 0.29, places=6)

    def test_divergencia_a_cada_lado(self):
        p, = propiedades("persona", [(0.011, 0.07, 30)])
        for lado, signo in (("L", -1), ("R", 1)):
            s, t = abatimiento_kt(p, 20, lado)
            self.assertAlmostEqual(float(np.hypot(s, t)), 0.29, places=6)
            self.assertAlmostEqual(float(np.degrees(np.arctan2(t, s))), 30 * signo, places=4)

    def test_todos_los_nombres_existen(self):
        for nombre, clave in NOMBRES.items():
            self.assertIn(clave, tabla(), nombre)


class Iamsar(unittest.TestCase):
    def test_error_total_del_manual(self):
        # Manual SAR II, 4.7: X = 5, Y = 1 -> E = 5,099.
        self.assertAlmostEqual(iamsar.error_total(0, 5, 1), 5.099, places=3)

    def test_solo_corriente(self):
        c = caso(corriente=Serie.constante(90, 1), error_posicion_mn=1, error_medio_mn=0, minimo_deriva_kt=0)
        r = iamsar.calcular(c)[24]["persona"]
        self.assertAlmostEqual(r["deriva_mn"], 24, places=4)
        self.assertAlmostEqual(r["rumbo"], 90, places=4)
        # De = (3 + 3 + 0) / 2 = 3 -> E = √10; lado = 2 · 1,1 · E
        self.assertAlmostEqual(r["error_probable_mn"], np.sqrt(10), places=4)
        self.assertAlmostEqual(r["zona"].largo_mn, 2.2 * np.sqrt(10), places=4)

    def test_el_error_no_baja_del_minimo(self):
        def error(kt, **mas):
            c = caso(corriente=Serie.constante(90, kt), error_posicion_mn=0, error_medio_mn=0, **mas)
            return iamsar.calcular(c)[24]["persona"]["error_probable_mn"]
        self.assertAlmostEqual(error(0.2), 0.3 * 24, places=4)
        self.assertAlmostEqual(error(0.2, minimo_deriva_kt=0.5), 0.5 * 24, places=4)
        self.assertAlmostEqual(error(0.2, error_corriente_kt=0.5, memoria_corriente_h=0), 0.3 * 24, places=4)
        self.assertAlmostEqual(error(4), 4 * 24 / 8, places=4)            # deriva larga: manda la fracción
        self.assertAlmostEqual(error(0.2, formula_error="sarmap"), 0.2 * 24 / 8, places=4)

    def test_formula_sarmap(self):
        c = caso(corriente=Serie.constante(90, 1), error_posicion_mn=1, formula_error="sarmap", error_deriva=0.3)
        self.assertAlmostEqual(iamsar.calcular(c)[24]["persona"]["error_probable_mn"], 7.2 + 1, places=4)

    def test_tres_datums_mirando_a_sotavento(self):
        # Viento del oeste: se deriva al este, con la izquierda al norte y la derecha al sur.
        v = Serie([(HORA, 270, 20)])
        r = iamsar.calcular(caso(viento=v, abatimientos=[(0.03, 0, 30)]))[24]["persona"]["tres"]
        (_, li, oi), (_, lc, oc), (_, ld, od) = (r[k][-1] for k in ("izquierda", "centro", "derecha"))
        self.assertTrue(li > lc > ld)
        self.assertAlmostEqual(lc, (li + ld) / 2, places=6)
        self.assertAlmostEqual(lc, r["centro"][0][1], places=4)
        self.assertGreater(oc, r["centro"][0][2] + 0.1)

    def test_tres_datums_coinciden_con_los_del_area(self):
        v = Serie([(HORA, 300, 15)])
        for atras in (False, True):
            r = iamsar.calcular(caso(viento=v, hacia_atras=atras))[24]["persona"]
            for lado, d in zip(("izquierda", "derecha"), r["datums"]):
                np.testing.assert_allclose(r["tres"][lado][-1][1:], d, atol=1e-6)

    def test_divergencia_grande_separa_los_datums(self):
        v = Serie.constante(180, 30)
        junto = iamsar.calcular(caso(viento=v, abatimientos=[(0.03, 0, 10)]))[24]["persona"]
        aparte = iamsar.calcular(caso(viento=v, abatimientos=[(0.03, 0, 45)]))[24]["persona"]
        self.assertEqual((len(junto["circulos"]), len(aparte["circulos"])), (1, 2))

    def test_minimax_y_hora_incierta(self):
        v = Serie.constante(180, 20)
        r = iamsar.calcular(caso(viento=v, abatimientos=[(0.01, 0, 20), (0.03, 0, 20)]))[24]["persona"]
        self.assertEqual(len(r["datums"]), 4)
        r = iamsar.calcular(caso(viento=v, hora_hasta=HORA + timedelta(hours=6)))[24]["persona"]
        self.assertEqual(len(r["datums"]), 4)

    def test_factor_de_seguridad_por_busqueda(self):
        self.assertEqual([Ajustes(num_busqueda=n).fs for n in (1, 2, 3, 4, 5, 9)], [1.1, 1.6, 2.0, 2.3, 2.5, 2.5])


class MonteCarlo(unittest.TestCase):
    def test_solo_corriente(self):
        x, y = nube(caso(corriente=Serie.constante(90, 1), error_posicion_mn=0,
                         objeto="boya de deriva", **SIN_ERROR), 24)
        self.assertAlmostEqual(np.median(x), 24, delta=0.15)
        self.assertAlmostEqual(np.median(y), 0, delta=0.15)

    def test_viento_desde_el_oeste_empuja_al_este_como_en_iamsar(self):
        c = caso(viento=Serie.constante(270, 20), objeto="balsa con lastre", **SIN_ERROR)
        x, y = nube(c, 24)
        self.assertAlmostEqual(np.mean(x), iamsar.calcular(c)[24]["balsa con lastre"]["deriva_mn"], delta=0.8)
        self.assertLess(abs(np.mean(y)), 1.5)

    def test_error_inicial_es_el_radio_del_50(self):
        x, y = nube(caso(horas=(1,), error_posicion_mn=2, objeto="boya de deriva", **SIN_ERROR), 1)
        self.assertAlmostEqual(np.mean(np.hypot(x, y) < 2), 0.5, delta=0.04)

    def test_error_de_corriente_crece_con_el_tiempo(self):
        c = caso(horas=(12, 24), error_posicion_mn=0, objeto="boya de deriva",
                 error_corriente_kt=0.5, memoria_corriente_h=0, error_viento_kt=0, particulas=2000)
        r = montecarlo.calcular(c)
        for h in (12, 24):
            x, y = a_plano(*r[h]["boya de deriva"][:2], LAT, LON)
            self.assertAlmostEqual(np.mean(np.hypot(x, y) < 0.5 * h), 0.5, delta=0.04)

    def test_error_de_corriente_con_memoria(self):
        """Crece como un proceso de Ornstein-Uhlenbeck: casi recto al principio y cada vez menos después."""
        for atras in (False, True):
            c = caso(horas=(6, 24, 48), error_posicion_mn=0, objeto="boya de deriva", hacia_atras=atras,
                     error_corriente_kt=0.5, memoria_corriente_h=8, error_viento_kt=0, particulas=2000)
            r = montecarlo.calcular(c)
            for h in (6, 24, 48):
                x, y = a_plano(*r[h]["boya de deriva"][:2], LAT, LON)
                radio = 0.5 * 8 * np.sqrt(2 * (h / 8 - 1 + np.exp(-h / 8)))
                self.assertAlmostEqual(np.mean(np.hypot(x, y) < radio), 0.5, delta=0.045)

    def test_error_del_viento_con_memoria(self):
        """Con memoria, la nube crece menos que con el error fijo, y ese fijo crece en proporción al tiempo."""
        ancho = {}
        for memoria in (0, 8):
            c = caso(horas=(6, 48), error_posicion_mn=0, objeto="balsa con lastre", viento=Serie.constante(270, 15), prob_trasluchada_h=0,
                     error_corriente_kt=0, error_viento_kt=3.5, memoria_viento_h=memoria, particulas=2000)
            r = montecarlo.calcular(c)
            ancho[memoria] = [np.std(a_plano(*r[h]["balsa con lastre"][:2], LAT, LON)[0]) for h in (6, 48)]
        self.assertLess(ancho[8][1], 0.85 * ancho[0][1])
        self.assertLess(ancho[8][0], ancho[0][0] * 1.02)

    def test_viento_que_rola(self):
        serie = Serie([(HORA, 270, 20), (HORA + timedelta(hours=12), 270, 20),
                       (HORA + timedelta(hours=12, minutes=1), 90, 20), (HORA + timedelta(hours=24), 90, 20)])
        x, _ = nube(caso(viento=serie, prob_trasluchada_h=0, objeto="balsa con lastre", **SIN_ERROR), 24)
        self.assertAlmostEqual(np.mean(x), 0, delta=0.3)

    def test_atras_deshace_la_deriva(self):
        x, _ = nube(caso(corriente=Serie.constante(90, 1), error_posicion_mn=0, hacia_atras=True,
                         objeto="boya de deriva", **SIN_ERROR), 24)
        self.assertAlmostEqual(np.median(x), -24, delta=0.15)

    def test_atras_dice_cuando_viene_de_la_costa(self):
        # La corriente se aleja de tierra: al revés, se topa con ella.
        r = calcular(Caso(39.70, 3.50, HORA, "boya de deriva", None, Serie.constante(90, 1), ajustes=Ajustes(horizontes_h=(6,), hacia_atras=True)))
        self.assertGreater(r.horizontes[0].varadas, 0.3)
        self.assertTrue(any("se encontraba en la costa" in x for x in r.avisos))
        self.assertTrue(any("considerarse la zona y no su centro" in x for x in r.avisos))
        h = r.horizontes[0]
        self.assertTrue(h.en_costa and len(h.en_costa) <= 400)
        if h.mar:
            self.assertAlmostEqual(h.mar[1].poc, 0.9, delta=0.02)

    def test_atras_con_serie_que_cambia(self):
        # La primera mitad del retroceso ve la corriente este; la segunda, la norte.
        serie = Serie([(HORA - timedelta(hours=24), 0, 1), (HORA - timedelta(hours=12, minutes=1), 0, 1),
                       (HORA - timedelta(hours=12), 90, 1), (HORA, 90, 1)])
        r = montecarlo.calcular(caso(horas=(12, 24), corriente=serie, error_posicion_mn=0, hacia_atras=True,
                                     objeto="boya de deriva", **SIN_ERROR))
        for h, (ex, ey) in {12: (-12, 0), 24: (-12, -12)}.items():
            x, y = a_plano(*r[h]["boya de deriva"][:2], LAT, LON)
            self.assertAlmostEqual(np.median(x), ex, delta=0.25)
            self.assertAlmostEqual(np.median(y), ey, delta=0.25)

    def test_derrota_nace_por_la_ruta(self):
        r = calcular(caso(horas=(1,), fin=(LAT + 0.5, LON), hora_hasta=HORA + timedelta(hours=5),
                          viento=Serie.constante(0, 0), corriente=Serie.constante(0, 0)))
        self.assertIn("Derrota a 6,0 kt, velocidad constante. Punto de parada desconocido", r.texto())
        masa = [z.densidad.sum() * z.lado_mn ** 2 for _, z in r.nacimiento]
        self.assertTrue(all(b >= a - 0.01 for a, b in zip(masa, masa[1:])))
        self.assertAlmostEqual(masa[-1], 1, delta=0.03)
        # A mitad de camino, la mitad de la probabilidad y nada por delante del barco.
        t, z = min(r.nacimiento, key=lambda m: abs(m[0] - caso().t0 - timedelta(hours=2.5)))
        self.assertAlmostEqual(z.densidad.sum() * z.lado_mn ** 2, 0.5, delta=0.08)
        lats = z.centros[0]
        self.assertLess(z.densidad[lats > LAT + 0.33].sum() / z.densidad.sum(), 0.02)

    def test_derrota_reparte_a_lo_largo(self):
        x, y = nube(caso(horas=(1,), fin=(LAT + 0.5, LON), hora_hasta=HORA + timedelta(hours=5),
                         error_posicion_mn=0, objeto="boya de deriva", **SIN_ERROR), 1)
        self.assertLess(y.min(), 1)
        self.assertGreater(y.max(), 29)
        self.assertAlmostEqual(np.mean(y), 15, delta=0.7)
        self.assertLess(np.abs(x).max(), 0.2)

    def test_hora_incierta_alarga_la_nube(self):
        x, _ = nube(caso(horas=(1,), corriente=Serie.constante(90, 1), hora_hasta=HORA + timedelta(hours=6),
                         error_posicion_mn=0, objeto="boya de deriva", **SIN_ERROR), 1)
        self.assertAlmostEqual(x.min(), 1, delta=0.2)
        self.assertAlmostEqual(x.max(), 7, delta=0.2)

    def test_costa(self):
        base = dict(objetos="boya de deriva", corriente=Serie.constante(0, 1))
        for desliza in (False, True):
            r = calcular(Caso(39.30, 2.60, HORA, **base, ajustes=Ajustes(
                horizontes_h=(24, 48), costa_deslizante=desliza, metodos=("montecarlo",), particulas=1000)))
            self.assertEqual(r.horizontes[-1].varadas > 0.5, not desliza)


class Motor(unittest.TestCase):
    def test_caso_minimo(self):
        r = calcular(Caso(LAT, LON, HORA, ajustes=Ajustes(particulas=1000)))
        self.assertEqual([h.horas for h in r.horizontes], [6, 12, 24, 48, 72])
        self.assertEqual(r.horizontes[2].instante, datetime(2026, 12, 31, 8))
        self.assertTrue(any("viento" in a for a in r.avisos) and any("corriente" in a for a in r.avisos))
        areas = [h.amplia.area_mn2 for h in r.horizontes]
        self.assertEqual(areas, sorted(areas))
        capas = {f["properties"]["capa"] for f in json.loads(json.dumps(r.geojson()))["features"]}
        self.assertEqual(capas, {"prioritaria", "amplia", "celda", "iamsar", "datum"})

    def test_repetible_y_no_toca_el_azar_global(self):
        c = caso(viento=Serie.constante(270, 20), particulas=500)
        np.random.seed(7)
        esperado = np.random.random()
        np.random.seed(7)
        a = nube(c, 24)
        self.assertEqual(np.random.random(), esperado)
        np.testing.assert_array_equal(a, nube(c, 24))

    def test_varios_objetos_no_se_mezclan(self):
        c = Caso(LAT, LON, HORA, ("boya de deriva", "velero"), Serie.constante(270, 25),
                 ajustes=Ajustes(horizontes_h=(24,), **SIN_ERROR))
        r = montecarlo.calcular(c)[24]
        media = {o: np.mean(a_plano(*v[:2], LAT, LON)[0]) for o, v in r.items()}
        self.assertAlmostEqual(media["boya de deriva"], 0, delta=0.2)
        self.assertGreater(media["velero"], 10)

    def test_entradas_malas(self):
        malas = (
            lambda: Caso(LAT, LON, datetime(2026, 12, 30, 8)),
            lambda: Caso(95, LON, HORA),
            lambda: caso(objeto=()),
            lambda: Ajustes(horizontes_h=()),
            lambda: Ajustes(paso_min=7),
            lambda: Serie.constante(400, 10),
            lambda: caso(fin=(39, 5)),
            lambda: iamsar.calcular(caso(objeto="submarino")),
            lambda: iamsar.calcular(caso(viento=Serie([(HORA, 0, 5), (HORA + timedelta(hours=3), 0, 5)]))),
        )
        for i, mala in enumerate(malas):
            with self.assertRaises(ValueError, msg=i):
                mala()


if __name__ == "__main__":
    unittest.main()
