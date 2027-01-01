"""Datos automáticos del motor de deriva, sin red. python -m unittest tests.test_deriva_datos"""
import importlib.util
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if importlib.util.find_spec("opendrift") is None:
    raise unittest.SkipTest("Falta OpenDrift: pip install -r deriva/requirements.txt")

import numpy as np

from deriva import Ajustes, Caso, Serie, calcular, datos, iamsar, montecarlo, semaforo, vigilancia
from deriva.caso import Conjunto
from deriva.geo import a_plano

HORA = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
T0 = HORA.replace(tzinfo=None)
LAT, LON = 38.5, 5.5
MEDIO = Ajustes(horizontes_h=(24,), particulas=1000, error_viento_kt=0, error_corriente_kt=0, error_posicion_mn=0)

MEDSEA_DE_VERDAD, CONTRASTES_DE_VERDAD = datos.descargar_medsea, datos.descargar_contrastes
BOYAS_DE_VERDAD = datos.descargar_boyas


def setUpModule():
    """Sin red: MEDSEA, los radares de contraste y las boyas solo existen en sus pruebas."""
    for nombre, nada in (("descargar_medsea", None), ("descargar_contrastes", []), ("descargar_boyas", [])):
        p = mock.patch.object(datos, nombre, lambda *_, nada=nada: nada)
        p.start()
        unittest.addModuleCleanup(p.stop)


def campo(u, v, horas=30, desde=-1, nombre="prueba"):
    """u y v: funciones de (hora, lat, lon) en nudos."""
    tiempos = tuple(T0 + timedelta(hours=h) for h in range(desde, horas + 1))
    lats, lons = np.arange(36, 42.01, 0.25), np.arange(3, 9.01, 0.25)
    h, la, lo = np.meshgrid(np.arange(desde, horas + 1.0), lats, lons, indexing="ij")
    return datos.Campo(nombre, T0, tiempos, lats, lons, u(h, la, lo) + 0 * h, v(h, la, lo) + 0 * h)


class Interpolacion(unittest.TestCase):
    def test_exacta_en_un_campo_lineal(self):
        c = campo(lambda h, la, lo: h + 2 * la, lambda h, la, lo: lo)
        u, v = c.en(T0 + timedelta(hours=5, minutes=30), np.array([38.1, 40.6]), np.array([4.33, 8.9]))
        np.testing.assert_allclose(u, [5.5 + 76.2, 5.5 + 81.2])
        np.testing.assert_allclose(v, [4.33, 8.9])

    def test_fuera_de_hora_falla(self):
        with self.assertRaises(datos.SinDatos):
            campo(lambda h, *_: h, lambda h, *_: h).en(T0 + timedelta(hours=31), LAT, LON)

    def test_relevo_gradual(self):
        fino = campo(lambda h, *_: 10, lambda h, *_: 0, horas=12)
        r = datos.Relevo(fino, campo(lambda h, *_: 20, lambda h, *_: 0))
        for h, esperado in ((0, 10), (6, 10), (9, 15), (12, 20), (20, 20)):
            self.assertAlmostEqual(float(r.en(T0 + timedelta(hours=h), LAT, LON)[0][0]), esperado, msg=h)
        self.assertAlmostEqual(float(r.en(T0, 45.0, LON)[0][0]), 20)  # fuera del modelo fino

    def test_tierra_toma_el_mar_mas_proximo(self):
        m = np.full((1, 2, 3, 3), np.nan)
        m[..., 0] = 7
        self.assertTrue((datos._rellenar(m) == 7).all())
        with self.assertRaises(datos.SinDatos):
            datos._rellenar(np.full((1, 2, 3, 3), np.nan))


class Opendap(unittest.TestCase):
    def respuesta(self, *matrices):
        cuerpo = b"".join(m.size.to_bytes(4, "big") * 2 + m.tobytes() for m in matrices)
        return mock.Mock(content=b"Dataset {} x;\nData:\n" + cuerpo)

    def test_lee_varias_matrices(self):
        a, b = np.arange(3, dtype=">f8"), np.arange(6, dtype=">f4").reshape(2, 3)
        sesion = mock.Mock(get=lambda *_, **__: self.respuesta(a, b))
        with mock.patch.object(datos, "_sesion", lambda: sesion):
            x, y = datos._opendap("u", ("a", (3,), ">f8"), ("b", (2, 3), ">f4"))
            np.testing.assert_array_equal(x, a)
            np.testing.assert_array_equal(y, b)
            with self.assertRaises(OSError):
                datos._opendap("u", ("a", (4,), ">f8"))


class EnElMotor(unittest.TestCase):
    def test_campo_uniforme_da_lo_mismo_que_a_mano(self):
        a_mano = Caso(LAT, LON, HORA, "persona", Serie.constante(270, 20), Serie.constante(0, 0.5), ajustes=MEDIO)
        auto = Caso(LAT, LON, HORA, "persona", campo(lambda *_: 20, lambda *_: 0), campo(lambda *_: 0, lambda *_: 0.5),
                    ajustes=MEDIO)
        for metodo in (montecarlo, iamsar):
            a, b = (metodo.calcular(c)[24]["persona"] for c in (a_mano, auto))
            if metodo is montecarlo:
                np.testing.assert_allclose(a[:2], b[:2], atol=1e-4)
            else:
                np.testing.assert_allclose(a["datums"], b["datums"], atol=1e-6)

    def test_la_corriente_cambia_con_el_sitio(self):
        # u = 0,5 · x (en grados desde LON + 1): solución exponencial conocida.
        k = 0.05 * 60 * np.cos(np.radians(LAT))  # nudos por grado -> 0,05 por hora
        c = Caso(LAT, LON, HORA, "boya de deriva", None, campo(lambda h, la, lo: k * (lo - LON + 1), lambda *_: 0),
                 ajustes=MEDIO)
        esperado = 60 * np.cos(np.radians(LAT)) * (np.exp(0.05 * 24) - 1)
        x, _ = a_plano(*montecarlo.calcular(c)[24]["boya de deriva"][:2], LAT, LON)
        self.assertAlmostEqual(np.median(x) / esperado, 1, delta=0.02)
        self.assertAlmostEqual(iamsar.calcular(c)[24]["boya de deriva"]["deriva_mn"] / esperado, 1, delta=0.02)

    def test_resultado_dice_de_donde_salen(self):
        c = Caso(LAT, LON, HORA, "persona", campo(lambda *_: 20, lambda *_: 0), Serie.constante(90, 0.5), ajustes=MEDIO)
        r = calcular(c)
        self.assertIn("prueba", r.fuentes()["Viento"])
        self.assertEqual(r.fuentes()["Corriente"], "a mano")
        np.testing.assert_allclose(r.horizontes[0].viento, (270, 20), atol=1e-6)
        np.testing.assert_allclose(r.horizontes[0].corriente, (90, 0.5), atol=1e-6)


class Completar(unittest.TestCase):
    caso = Caso(LAT, LON, HORA, ajustes=MEDIO)

    def con(self, respuestas, caso=None, socib=None, combinar="nada"):
        def descargar(modelo, variables, *_):
            r = respuestas.get((modelo.clave, variables))
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(datos, "descargar", descargar), \
                mock.patch.object(datos, "descargar_wmop", lambda *_: socib):
            return datos.preparar(caso or self.caso, combinar)[:2]

    def test_todo_disponible(self):
        w, c = campo(lambda *_: 20, lambda *_: 0), campo(lambda *_: 0.5, lambda *_: 0)
        todo = {(datos.AROME.clave, datos.VIENTO): w, (datos.ECMWF.clave, datos.VIENTO): w,
                (datos.SMOC.clave, datos.CORRIENTE): c, (datos.ECMWF.clave, datos.CORRIENTE): c}
        caso, avisos = self.con(todo)
        self.assertIsInstance(caso.viento, datos.Relevo)
        self.assertEqual(avisos, [])
        todo[datos.ECMWF.clave, datos.CORRIENTE] = campo(lambda *_: -0.5, lambda *_: 0)
        self.assertIn("difieren 1,0 kt", self.con(todo)[1][0])
        caso, _ = self.con(todo, socib=campo(lambda *_: 0.5, lambda *_: 0, nombre="SOCIB"))
        self.assertIn("SOCIB", caso.corriente.nombre)
        self.assertIn("prueba", caso.corriente.nombre)

    def test_modelo_que_no_llega_al_punto_no_se_anuncia(self):
        c = campo(lambda *_: 0.5, lambda *_: 0)
        lejos = datos.Campo("SOCIB", T0, c.tiempos, c.lats, c.lons + 10, c.u, c.v)
        caso, _ = self.con({(datos.ECMWF.clave, datos.VIENTO): c, (datos.SMOC.clave, datos.CORRIENTE): c}, socib=lejos)
        self.assertEqual(caso.corriente.nombre, "prueba")

    def test_sin_red_no_calcula_en_calma(self):
        with self.assertRaisesRegex(datos.SinDatos, "viento"):
            self.con({(m.clave, v): OSError() for m in (datos.AROME, datos.ECMWF, datos.SMOC)
                      for v in (datos.VIENTO, datos.CORRIENTE)})

    def test_si_no_llega_al_final_avisa(self):
        corto = campo(lambda *_: 1, lambda *_: 0, horas=10)
        with self.assertRaisesRegex(datos.SinDatos, "no cubren"):
            self.con({(datos.ECMWF.clave, datos.VIENTO): corto, (datos.SMOC.clave, datos.CORRIENTE): corto})

    def test_lo_puesto_a_mano_manda(self):
        s = Serie.constante(0, 0)
        c = Caso(LAT, LON, HORA, viento=s, corriente=s, ajustes=MEDIO)
        self.assertIs(datos.completar(c)[0], c)

    def combinado(self, experiencia=None, combinar="todo", **ajustes):
        """Dos vientos nulos y dos corrientes opuestas de medio nudo."""
        cero = campo(lambda *_: 0, lambda *_: 0, nombre="AROME x")
        este, oeste = (campo(lambda *_, s=s: s, lambda *_: 0, nombre=n) for s, n in ((0.5, "SMOC x"), (-0.5, "ECMWF x")))
        todo = {(datos.AROME.clave, datos.VIENTO): cero, (datos.SMOC.clave, datos.CORRIENTE): este,
                (datos.ECMWF.clave, datos.VIENTO): cero, (datos.ECMWF.clave, datos.CORRIENTE): oeste}
        with mock.patch.object(datos, "descargar", lambda m, v, *_: todo.get((m.clave, v))), \
                mock.patch.object(datos, "descargar_wmop", lambda *_: None):
            return datos.preparar(Caso(LAT, LON, HORA, ajustes=replace(MEDIO, **ajustes)), combinar, experiencia)

    def test_cada_combinacion_llega_a_su_sitio(self):
        for atras in (False, True):
            caso, _, _ = self.combinado(hacia_atras=atras, horizontes_h=(1,))
            h = calcular(caso).horizontes[0]
            self.assertEqual(len(h.combinaciones), 4)
            self.assertAlmostEqual(h.separacion_mn, 1, delta=0.05)
            for nombre, peso, lat, lon in h.combinaciones:
                self.assertAlmostEqual(peso, 0.25)
                x = float(a_plano(lat, lon, LAT, LON)[0])
                self.assertEqual(x > 0, ("SMOC" in nombre) != atras, nombre)
            self.assertEqual(len({round(d[1], 3) for d in h.iamsar["persona"]["datums"]}), 2)

    def test_la_experiencia_manda(self):
        caso, _, _ = self.combinado({"smoc": "dudosa", "ecmwf_mar": "fiable"})
        self.assertEqual(caso.corriente.pesos, (2.0, 0.5))
        caso, _, campos = self.combinado({"smoc": "no_usar"})
        self.assertEqual(caso.corriente.corto, "ECMWF")
        fichas = {f["clave"]: f for f in semaforo.valorar(caso, campos, {"smoc": "no_usar"})}
        self.assertFalse(fichas["smoc"]["usada"])
        self.assertTrue(fichas["ecmwf_mar"]["usada"])
        for mala in ({"smoc": "no_usar", "ecmwf_mar": "no_usar", "socib": "no_usar"}, {"smoc": "regular"}, {"otra": "fiable"}):
            with self.assertRaises(ValueError):
                self.combinado(mala)

    def test_semaforo_y_sugerencia(self):
        caso, _, campos = self.combinado(combinar="nada")
        luces = {(f["magnitud"], f["clave"]): f["luz"] for f in semaforo.valorar(caso, campos)}
        self.assertEqual(luces["corriente", "smoc"], "buena" if caso.ajustes.error_corriente_kt >= 1 else "mala")
        self.assertEqual(luces["corriente", "socib"], "mala")
        self.assertEqual(luces["viento", "arome"], "buena")
        s = semaforo.sugerir(caso, campos)
        self.assertTrue(s["combinar"])
        self.assertIn("24 mn por la corriente", " ".join(s["textos"]))

    def test_caso_antiguo(self):
        """Un caso de hace un mes sale entero del archivo, sin preguntar por la última pasada."""
        t0 = datos._ahora().replace(minute=0, second=0, microsecond=0) - timedelta(days=30)
        pedidas = []

        def banda(modelo, variable, t, n, filas, columnas):
            pedidas.append((t, n))
            m = np.full((filas[1] - filas[0], columnas[1] - columnas[0], n), 5.0)
            m[..., [k for k in range(n) if t + timedelta(hours=k) == t0 + timedelta(hours=2)]] = np.nan  # una hora sin dato
            return m
        with mock.patch.object(datos, "_banda", banda), mock.patch.object(datos, "_ultima", side_effect=AssertionError), \
                mock.patch.dict(datos._memoria, clear=True), ThreadPoolExecutor(4) as hilos:
            c = datos.descargar(datos.AROME, datos.VIENTO, t0, t0 + timedelta(hours=130), LAT, LON, hilos)
        self.assertTrue(c.cubre(t0) and c.cubre(t0 + timedelta(hours=130)))
        self.assertNotIn(t0 + timedelta(hours=2), c.tiempos)
        self.assertGreater(len({t for t, _ in pedidas}), 1)  # de dos ficheros
        self.assertTrue((c.u == 5).all() and (np.diff(c.lats) > 0).all())

    def test_a_caballo_entre_el_archivo_y_las_pasadas(self):
        corte = datos._ahora().replace(minute=0, second=0, microsecond=0) - timedelta(days=datos.ARCHIVO_DIAS)
        t0, t1 = corte - timedelta(hours=5), corte + timedelta(hours=5)
        with mock.patch.object(datos, "_banda", lambda m, v, t, n, f, c: np.ones((f[1] - f[0], c[1] - c[0], n))), \
                mock.patch.object(datos, "_ultima", lambda m: (datos._ahora(), frozenset())), \
                mock.patch.object(datos, "_recorte", lambda m, p, t, v, c: np.full((2, c[1] - c[0], c[3] - c[2]), 2.0)), \
                mock.patch.dict(datos._memoria, clear=True), ThreadPoolExecutor(4) as hilos:
            c = datos.descargar(datos.AROME, datos.VIENTO, t0, t1, LAT, LON, hilos)
        self.assertEqual({b - a for a, b in zip(c.tiempos, c.tiempos[1:])}, {timedelta(hours=1)})
        self.assertEqual((c.u[0, 0, 0], c.u[-1, 0, 0]), (1, 2))

    def test_por_defecto_se_combinan_las_corrientes(self):
        w, c = campo(lambda *_: 20, lambda *_: 0), campo(lambda *_: 0.5, lambda *_: 0)
        lejos = campo(lambda *_: -20, lambda *_: 0)
        todo = {(datos.AROME.clave, datos.VIENTO): w, (datos.ECMWF.clave, datos.VIENTO): lejos,
                (datos.SMOC.clave, datos.CORRIENTE): c, (datos.ECMWF.clave, datos.CORRIENTE): campo(lambda *_: -0.5, lambda *_: 0)}
        with mock.patch.object(datos, "descargar", lambda m, v, *_: todo.get((m.clave, v))), mock.patch.object(datos, "descargar_wmop", lambda *_: None):
            caso, avisos, campos = datos.preparar(replace(self.caso, ajustes=replace(MEDIO, error_viento_kt=3)))
        self.assertIsInstance(caso.corriente, Conjunto)
        self.assertNotIsInstance(caso.viento, Conjunto)
        self.assertEqual(avisos, [])
        s = semaforo.sugerir(caso, campos)
        self.assertTrue(s["combinar"])                       # queda el viento
        self.assertIn("Los modelos de viento no coinciden", s["textos"][-1])

    def test_ecmwf_solo_entra_en_la_mezcla_si_hace_falta(self):
        w, c = campo(lambda *_: 20, lambda *_: 0), lambda n: campo(lambda *_: 0.5, lambda *_: 0, nombre=n)
        todo = {(datos.ECMWF.clave, datos.VIENTO): w, (datos.SMOC.clave, datos.CORRIENTE): c("SMOC x"), (datos.ECMWF.clave, datos.CORRIENTE): c("ECMWF x")}

        def mezcla(socib, experiencia=None):
            with mock.patch.object(datos, "descargar", lambda m, v, *_: todo.get((m.clave, v))), mock.patch.object(datos, "descargar_wmop", lambda *_: socib):
                return [m.corto for m in datos.preparar(self.caso, experiencia=experiencia)[0].corriente.miembros]
        self.assertEqual(mezcla(c("SOCIB x")), ["SOCIB", "SMOC"])
        self.assertEqual(mezcla(None), ["SMOC", "ECMWF"])
        self.assertIn("ECMWF", mezcla(c("SOCIB x"), {"ecmwf_mar": "fiable"}))

    def test_socib_sola_a_media_fuerza(self):
        w, c = campo(lambda *_: 20, lambda *_: 0), lambda n: campo(lambda *_: 0.5, lambda *_: 0, nombre=n)

        def corriente(otra=None, experiencia=None):
            todo = {(datos.ECMWF.clave, datos.VIENTO): w, (datos.SMOC.clave, datos.CORRIENTE): otra}
            with mock.patch.object(datos, "descargar", lambda m, v, *_: todo.get((m.clave, v))), mock.patch.object(datos, "descargar_wmop", lambda *_: c("SOCIB x")):
                caso, avisos, campos = datos.preparar(self.caso, experiencia=experiencia)
            return caso, " ".join(avisos), campos
        caso, avisos, campos = corriente()
        self.assertAlmostEqual(float(caso.corriente.u.max()), 0.25)
        self.assertIn("a la mitad de fuerza", avisos)
        self.assertTrue(next(f for f in semaforo.valorar(caso, campos) if f["clave"] == "socib")["usada"])
        caso, avisos, _ = corriente(c("SMOC x"), {"smoc": "no_usar"})       # elegida por el operador: como viene
        self.assertAlmostEqual(float(caso.corriente.u.max()), 0.5)
        self.assertNotIn("mitad", avisos)

    def test_antes_de_2024_manda_el_reanalisis(self):
        viejo, w = Caso(LAT, LON, HORA - timedelta(days=2000), ajustes=MEDIO), campo(lambda *_: 1, lambda *_: 0)
        w = replace(w, tiempos=tuple(t - timedelta(days=2000) for t in w.tiempos))
        caso, _ = self.con({(datos.ERA5.clave, datos.VIENTO): replace(w, nombre="ERA5"), (datos.SMOC.clave, datos.CORRIENTE): w}, viejo)
        self.assertEqual(caso.viento.nombre, "ERA5")
        with self.assertRaisesRegex(datos.SinDatos, "viento para esa zona y esas fechas"):
            self.con({}, viejo)

    def socib(self, faltan, t0, t1):
        """SOCIB con días sin pasada. La velocidad de cada hora es el día de la pasada de la que sale."""
        def dia(d, lat, lon, desde, hasta):
            if d in faltan:
                raise OSError("404")
            ejes = np.linspace(38, 41, 4), np.linspace(1, 4, 4)
            return [d + timedelta(hours=3 * k) for k in range(desde, hasta)], *ejes, np.full((hasta - desde, 2, 4, 4), d.toordinal(), "float32")
        with mock.patch.object(datos, "_wmop_dia", dia), ThreadPoolExecutor(4) as hilos:
            return datos.descargar_wmop(t0, t1, LAT, LON, hilos)

    def test_un_dia_sin_socib_sale_de_la_pasada_anterior(self):
        d = datetime(2026, 6, 4)
        un = timedelta(days=1)
        t0, t1 = d - un + timedelta(hours=10), d + un + timedelta(hours=10)
        c = self.socib({d}, t0, t1)
        self.assertEqual({b - a for a, b in zip(c.tiempos, c.tiempos[1:])}, {timedelta(hours=3)})
        self.assertEqual(c.u[c.tiempos.index(d + timedelta(hours=12)), 0, 0], (d - un).toordinal())
        self.assertEqual(c.u[c.tiempos.index(d + un), 0, 0], (d + un).toordinal())
        self.assertEqual(self.socib({d - un, d}, t0, t1).u[0, 0, 0], (d - 2 * un).toordinal())
        self.assertTrue(self.socib({d + un}, t0, t1).cubre(t1))           # falta el último día
        with self.assertRaises(OSError):                                  # tres seguidos: entra SMOC
            self.socib({d - 3 * un, d - 2 * un, d - un}, t0, t1)
        self.assertIsNone(self.socib({d - un, d, d + un}, t0, t1))

    def test_no_se_pide_la_posicion(self):
        cajas = {datos._caja(datos.SMOC, la, lo) for la in (39.01, 39.5, 39.99) for lo in (2.01, 2.99)}
        self.assertEqual(len(cajas), 1)


class RadarHF(unittest.TestCase):
    LATS, LONS = np.linspace(38.3, 39.1, 9), np.linspace(0.5, 1.4, 9)

    def radar(self, valor, horas=range(-40, 1)):
        horas = [T0 + timedelta(hours=h) for h in horas]
        z = np.stack([np.full((9, 9), valor(t), complex) for t in horas])
        z[:, :3] = np.nan  # al sur no mide
        return datos.Radar("radar", horas, self.LATS, self.LONS, z)

    def test_mide_proyecta_y_olvida(self):
        r = self.radar(lambda t: 1 + 0j)
        en = lambda h, lat=38.9: complex(r.corregir(T0 + timedelta(hours=h), lat, 1.0, np.array([0j]))[0])
        self.assertAlmostEqual(en(-5.5), 1)
        self.assertAlmostEqual(en(24).real, np.exp(-1), delta=0.03)
        self.assertLess(abs(en(240)), 0.01)
        self.assertEqual(en(-5.5, 38.35), 0)          # sin medida
        self.assertEqual(en(-5.5, 40), 0)             # fuera de la malla

    def test_sigue_el_giro_inercial(self):
        """Un giro de medio nudo tiene que seguir girando igual después de la última medida."""
        giro = 2 * 7.2921e-5 * 3600 * np.sin(np.radians(self.LATS.mean()))
        real = lambda t: 0.5 * np.exp(-1j * giro * ((t - T0) / timedelta(hours=1)))
        r, t = self.radar(real), T0 + timedelta(hours=6)
        sin_olvido = r.corregir(t, 38.9, 1.0, real(t))[0]
        self.assertLess(abs(sin_olvido - real(t)), 0.05)

    def test_corrige_el_modelo_y_se_puede_descartar(self):
        def llano(u, nombre):
            tiempos = tuple(T0 + timedelta(hours=h) for h in range(-1, 31))
            forma = (len(tiempos), 5, 5)
            return datos.Campo(nombre, T0, tiempos, np.linspace(37, 41, 5), np.linspace(-1, 3, 5), np.full(forma, u), np.zeros(forma))
        r = self.radar(lambda t: 1 + 0j)
        todo = {datos.VIENTO: llano(0, "ECMWF x"), datos.CORRIENTE: llano(0, "SMOC x")}

        def preparar(experiencia=None, lon=1.0, radar=lambda *_: r):
            with mock.patch.object(datos, "descargar", lambda m, v, *_: todo[v]), \
                    mock.patch.object(datos, "descargar_wmop", lambda *_: None), \
                    mock.patch.object(datos, "descargar_boyas", lambda *_: []), \
                    mock.patch.object(datos, "descargar_radar", radar):
                caso, _, campos = datos.preparar(Caso(38.9, lon, HORA, ajustes=MEDIO), "nada", experiencia)
            fichas = {f["clave"]: f for f in semaforo.valorar(caso, campos, experiencia) if f["magnitud"] == "corriente"}
            self.assertTrue(semaforo.sugerir(caso, campos, experiencia)["textos"])
            return caso.corriente, fichas
        c, fichas = preparar()
        self.assertAlmostEqual(c.en(T0, 38.9, 1.0)[0][0], 1)
        self.assertIn("radar", c.nombre)
        self.assertTrue(fichas["radar"]["usada"] and fichas["smoc"]["usada"])
        self.assertEqual(fichas["radar"]["luz"], "buena")
        self.assertAlmostEqual(preparar({"radar": "dudosa"})[0].en(T0, 38.9, 1.0)[0][0], 0.5)
        self.assertNotIsInstance(preparar({"radar": "no_usar"})[0], datos.ConRadar)

        def falla(*_):
            raise OSError
        c, fichas = preparar(radar=falla)
        self.assertNotIsInstance(c, datos.ConRadar)
        self.assertEqual(fichas["radar"]["luz"], "mala")
        self.assertNotIn("radar", preparar(lon=2.9, radar=falla)[1])  # lejos ni se pide


class SemaforoCalibrado(unittest.TestCase):
    """El color de la corriente es el acierto medido con boyas."""
    def fichas(self, socib, smoc, radar=None, experiencia=None):
        def llano(u, nombre):
            tiempos = tuple(T0 + timedelta(hours=h) for h in range(-25, 31))
            return datos.Campo(nombre, T0, tiempos, np.linspace(37, 41, 5), np.linspace(-1, 3, 5), np.full((56, 5, 5), u), np.zeros((56, 5, 5)))
        campos = {"corriente": {"socib": socib and llano(*socib), "smoc": smoc and llano(*smoc), "ecmwf_mar": None}}
        caso = Caso(38.9, 1.0, HORA, corriente=campos["corriente"]["socib"], ajustes=MEDIO)
        if radar is not None:
            campos[datos.OBSERVADO] = {"radar": RadarHF().radar(lambda t: radar + 0j)}
            caso = replace(caso, corriente=datos.ConRadar(caso.corriente, campos[datos.OBSERVADO]["radar"]))
        return {f["clave"]: f for f in semaforo.valorar(caso, campos, experiencia)}

    def test_por_desacuerdo_entre_modelos(self):
        for smoc, acierto, luz in ((0.6, 50, "regular"), (0.85, 38, "mala"), (1.5, 24, "mala")):
            f = self.fichas((0.5, "SOCIB"), (smoc, "SMOC"))["socib"]
            self.assertEqual((f["acierto"], f["luz"]), (acierto, luz))
        self.assertEqual(self.fichas((0.5, "SOCIB"), None)["socib"]["acierto"], 37)

    def test_el_radar_manda_sobre_el_acuerdo(self):
        f = self.fichas((0.5, "SOCIB"), (0.5, "SMOC"), radar=1.0)
        self.assertEqual((f["socib"]["acierto"], f["socib"]["luz"]), (28, "mala"))
        self.assertEqual((f["radar"]["acierto"], f["radar"]["luz"]), (58, "regular"))
        f = self.fichas((0.5, "SOCIB"), (1.5, "SMOC"), radar=0.55)
        self.assertEqual((f["socib"]["luz"], f["smoc"]["luz"], f["radar"]["luz"]), ("buena", "mala", "buena"))
        self.assertNotIn("acierto", self.fichas((0.5, "SOCIB"), None, 0.5, {"radar": "dudosa"})["radar"])


class BoyasFijas(unittest.TestCase):
    def fichas(self, boyas, u=10.0, lat=39.4, lon=2.5):
        """Un viento del oeste de `u` nudos en todos los modelos."""
        def bajar(modelo, variables, *_):
            tiempos = tuple(T0 + timedelta(hours=h) for h in range(-7, 31))
            valor = u if variables == datos.VIENTO else 0
            return datos.Campo(modelo.nombre, T0, tiempos, np.linspace(37, 41, 5), np.linspace(-1, 5, 7),
                               np.full((38, 5, 7), valor), np.zeros((38, 5, 7)))
        with mock.patch.object(datos, "descargar", bajar), mock.patch.object(datos, "descargar_wmop", lambda *_: None), \
                mock.patch.object(datos, "descargar_radar", lambda *_: RadarHF().radar(lambda t: 0j)), \
                mock.patch.object(datos, "descargar_boyas", boyas):
            caso, _, campos = datos.preparar(Caso(lat, lon, HORA, ajustes=replace(MEDIO, error_viento_kt=3)))
        return ({f["clave"]: f for f in semaforo.valorar(caso, campos) if f["magnitud"] == "viento"},
                " ".join(semaforo.sugerir(caso, campos)["textos"]), caso)

    def boya(self, z):
        return datos.Boya("Bahía de Palma", 39.5, 2.7, 2.0, {T0 - timedelta(hours=h): z for h in range(6)})

    def test_contrasta_sin_entrar_en_el_calculo(self):
        f, textos, caso = self.fichas(lambda *_: [self.boya(10 + 0j)])
        self.assertIn("10 kt del 270°", f["boya"]["motivos"][0])
        self.assertEqual((f["arome"]["luz"], f["arome"]["acierto"]), ("buena", 83))
        self.assertNotIn("boya", textos)
        f, textos, otro = self.fichas(lambda *_: [self.boya(18 + 0j)])
        self.assertEqual(f["arome"]["acierto"], 68)
        self.assertIn("Falla 8,0 kt", " ".join(f["arome"]["motivos"]))
        self.assertIn("subir el error del viento", textos)
        self.assertEqual(caso.viento.en(T0, 39.4, 2.5), otro.viento.en(T0, 39.4, 2.5))

    def test_el_color_del_viento_es_acierto_medido(self):
        for otros, fallo, acierto, luz in (([1, 2.9], None, 79, "buena"), ([1, 3.5], 2, 70, "buena"), ([1, 4.5], 6, 47, "regular"),
                                           ([2, 6], 6, 37, "mala"), ([9], None, 30, "mala"), ([], None, 56, "regular")):
            boya = mock.Mock(nombre="B", error=lambda _: (fallo, 6)) if fallo else None
            a, _ = semaforo._valorar_viento(None, otros, boya)
            self.assertEqual((a, semaforo.LUCES[semaforo._nivel(a)]), (acierto, luz))

    def test_con_radar_a_la_vez(self):
        f, textos, caso = self.fichas(lambda *_: [self.boya(10 + 0j)], lat=38.9, lon=1.3)
        self.assertTrue(all(isinstance(c, datos.ConRadar) for c in caso.corriente.miembros))
        self.assertTrue(textos)

    def test_lejos_o_sin_red_no_estorba(self):
        def falla(*_):
            raise OSError
        f, textos, _ = self.fichas(falla)
        self.assertEqual((f["boya"]["luz"], f["arome"]["luz"]), ("mala", "buena"))
        self.assertEqual(self.fichas(lambda *_: [self.boya(18 + 0j)], lat=38.1, lon=0.5)[0]["arome"]["luz"], "buena")
        self.assertNotIn("boya", self.fichas(lambda *_: [self.boya(18 + 0j)], lat=38.1, lon=0.5)[0])
        self.assertNotIn("boya", self.fichas(falla, lat=37.2)[0])  # ni se pide

    def test_lee_y_pasa_a_10_m(self):
        s = (T0 - datetime(1970, 1, 1)).total_seconds() + np.array([-600.0, 0, 600])
        das = mock.Mock(text="geospatial_lat_min 39.5;\ngeospatial_lon_min 2.7;\ngeospatial_vertical_min 2.0;")
        # Viento del norte de 5 m/s; la última medida está marcada como mala.
        medidas = [np.zeros(3), np.array([1, 1, 1]), np.array([5.0, 5, 50]), np.array([1, 2, 4])]
        with mock.patch.object(datos, "_ejes", lambda *_: [s]), mock.patch.object(datos, "_opendap", lambda *_: medidas), \
                mock.patch.object(datos, "_sesion", lambda: mock.Mock(get=lambda *_, **__: das)):
            lat, lon, altura, viento = datos._boya_leer("x", T0 - timedelta(hours=1), T0)
        self.assertEqual((lat, lon, altura), (39.5, 2.7, 2.0))
        medidas[2] = np.array([5.0, 90, 5])  # un sensor roto que SOCIB da por bueno
        with mock.patch.object(datos, "_ejes", lambda *_: [s]), mock.patch.object(datos, "_opendap", lambda *_: medidas), \
                mock.patch.object(datos, "_sesion", lambda: mock.Mock(get=lambda *_, **__: das)):
            self.assertIsNone(datos._boya_leer("x", T0 - timedelta(hours=1), T0))
        self.assertAlmostEqual(viento[T0].imag, -5 / datos.KT * np.log(5e4) / np.log(1e4), places=6)
        self.assertAlmostEqual(viento[T0].real, 0, places=6)


class Copernicus(unittest.TestCase):
    """Boyas de Puertos y radares de contraste, con ficheros netCDF de verdad hechos aquí."""

    @staticmethod
    def fichero(dias, **variables):
        from netCDF4 import Dataset
        d = Dataset("x.nc", "w", memory=1024)
        d.createDimension("TIME", 24)
        t = d.createVariable("TIME", "f8", ("TIME",))
        t.units, t[:] = "days since 1950-01-01T00:00:00Z", dias + np.arange(24) / 24
        for n, (dims, valor) in variables.items():
            for k, tam in zip(dims, np.shape(valor)):
                if k not in d.dimensions:
                    d.createDimension(k, tam)
            d.createVariable(n, "i1" if n.endswith("QC") or n == "QCflag" else "f8", dims)[:] = valor
        return bytes(d.close())

    def con(self, hacer, f):
        """`f` recibe la url y da el contenido o None."""
        def get(url, **_):
            with datos._netcdf:
                contenido = f(url)
            return mock.Mock(status_code=200 if contenido else 404, content=contenido, raise_for_status=lambda: None)
        with mock.patch.object(datos, "_sesion", lambda: mock.Mock(get=get)), mock.patch.dict(datos._memoria, clear=True):
            return hacer()

    def boya(self, url):
        if "6100430" not in url:
            return None
        dia = datetime.strptime(url[-11:-3], "%Y%m%d")
        n, qc = ("TIME", "DEPTH"), np.ones((24, 2))
        malo = qc.copy()
        malo[3] = 4
        lleno = lambda x, nivel: np.where(np.arange(2) == nivel, x, np.nan) * np.ones((24, 1))
        return self.fichero((dia - datetime(1950, 1, 1)).days, DEPH=(("DEPTH",), [-3.0, 3.0]), LATITUDE=(("U",), [39.56]), LONGITUDE=(("U",), [2.09]),
                            WSPD=(n, lleno(10, 0)), WDIR=(n, lleno(180, 0)), WSPD_QC=(n, malo), WDIR_QC=(n, qc),
                            HCSP=(n, lleno(0.5, 1)), HCDT=(n, lleno(90, 1)), HCSP_QC=(n, qc), HCDT_QC=(n, qc))

    def test_boyas_de_puertos(self):
        t = datetime.now(timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0) - timedelta(days=2) + 9 * datos.HORA
        b, = self.con(lambda: datos._boyas_puertos(t, t), self.boya)
        self.assertEqual((b.nombre, b.altura_m), ("Dragonera", 3.0))
        self.assertAlmostEqual(b.viento[t].imag, 10 / datos.KT * np.log(5e4) / np.log(1.5e4), places=5)  # del sur: va al norte
        self.assertAlmostEqual(b.viento[t].real, 0, places=5)
        self.assertAlmostEqual(b.corriente[t].real, 0.5 / datos.KT, places=5)                           # hacia el este
        self.assertNotIn(t - 6 * datos.HORA, b.viento)      # la marcada como mala
        self.assertEqual(min(b.corriente), t - 6 * datos.HORA)

    def test_si_falla_una_casa_queda_la_otra(self):
        def falla(*_):
            raise OSError
        una = [datos.Boya("Mahón", 39.7, 4.4, 3.0, {T0: 1j})]
        with mock.patch.object(datos, "_boyas_socib", falla), mock.patch.object(datos, "_boyas_puertos", lambda *_: una):
            self.assertEqual(BOYAS_DE_VERDAD(T0, T0), una)
            with mock.patch.object(datos, "_boyas_puertos", falla), self.assertRaises(OSError):
                BOYAS_DE_VERDAD(T0, T0)

    def test_radar_que_solo_contrasta(self):
        def radar(url):
            if "DeltaEbro" not in url:
                return None
            dia, dims = datetime.strptime(url[-11:-3], "%Y%m%d"), ("TIME", "DEPTH", "LATITUDE", "LONGITUDE")
            malo = np.ones((24, 1, 3, 3))
            malo[:, :, 0] = 4
            u = np.full((24, 1, 3, 3), 0.5)
            u[:, :, 0] = 9
            return self.fichero((dia - datetime(1950, 1, 1)).days, EWCT=(dims, u), NSCT=(dims, 0 * u), QCflag=(dims, malo),
                                LATITUDE=(("LATITUDE",), [40.0, 40.3, 40.6]), LONGITUDE=(("LONGITUDE",), [1.0, 1.4, 1.8]))
        t = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0) - timedelta(days=1)
        r, = self.con(lambda: CONTRASTES_DE_VERDAD(t, t, 40.4, 1.5), radar)
        s = r.serie(40.3, 1.4)
        self.assertEqual(len(s), 25)
        self.assertAlmostEqual(s[t].real, 0.5 / datos.KT, places=5)
        self.assertEqual(r.serie(40.02, 1.4), {})          # marcado como malo
        self.assertEqual(self.con(lambda: CONTRASTES_DE_VERDAD(t - timedelta(days=90), t, 40.4, 1.5), radar), [])
        self.assertEqual(self.con(lambda: CONTRASTES_DE_VERDAD(t, t, 38.9, 1.0), radar), [])

        c = campo(lambda *_: 0.2, lambda *_: 0)
        medida = datos.Contraste("Radar HF del Delta del Ebro", np.array([LAT, LAT + 1]), np.array([LON, LON + 1]), {T0: np.full((2, 2), 0.7 + 0j)})
        boya = datos.Boya("Dragonera", LAT, LON, 3.0, {}, {T0: 0.2 + 0.3j})
        caso = Caso(LAT, LON, HORA, viento=c, corriente=c, ajustes=MEDIO)
        campos = {"corriente": {"smoc": c}, datos.OBSERVADO: {"contrastes": [medida], "boyas": [boya]}}
        f = {x["clave"]: x for x in semaforo.valorar(caso, campos)}
        self.assertIn(" 0,5", " ".join(f["radar_contraste"]["motivos"]))
        self.assertIn(" 0,3", " ".join(f["boya_corriente"]["motivos"]))
        self.assertFalse(f["radar_contraste"]["usada"] or f["boya_corriente"]["usada"])
        self.assertNotEqual(f["radar_contraste"]["luz"], "buena")
        self.assertNotIn("boya", f)                         # sin viento medido no se cuenta como boya de viento


class Medsea(unittest.TestCase):
    LATS, LONS = np.linspace(36, 44, 193), np.linspace(-1, 7, 193)
    T = T0 - timedelta(days=3)

    def bajar(self, t0, t1, lat=39.2, lon=2.2):
        """Valor en m/s: horas desde T, y grados de longitud en `vo`. Tierra al norte de 40 N, donde faltan trozos enteros."""
        minutos = (self.T - datetime(1900, 1, 1)).total_seconds() / 60 + 60 * np.arange(200)
        self.pedidos = []

        def trozo(url, forma, tipo):
            var, resto = url.split("/")[-2:]
            k, i, j = map(int, resto.split("."))
            self.pedidos.append(resto)
            if i >= 7:
                return None
            h, la, lo = np.meshgrid(k * 50 + np.arange(50), i * 16 + np.arange(16), j * 16 + np.arange(16), indexing="ij")
            z = (h if var == "uo" else -1 + lo / 24).astype("float32") * datos.KT / 100
            return np.where(la <= 96, z, 1e20)
        versiones = [(self.T, self.T + timedelta(hours=199), datetime(T0.year, T0.month, T0.day), {"geoChunked": "x"})]
        with mock.patch.object(datos, "_versiones", lambda p, s: versiones if "FORECAST" in p else []), \
                mock.patch.object(datos, "_zarr_abrir", lambda u: ({"chunks": [50, 16, 16], "dtype": "<f4"}, minutos, self.LATS, self.LONS)), \
                mock.patch.object(datos, "_zarr_trozo", trozo), mock.patch.dict(datos._memoria, clear=True), ThreadPoolExecutor(4) as hilos:
            return MEDSEA_DE_VERDAD(t0, t1, lat, lon, hilos)

    def test_junta_los_trozos_en_su_sitio(self):
        c = self.bajar(self.T + timedelta(hours=40.5), self.T + timedelta(hours=110))
        for h, la, lo in ((40.5, 39.2, 2.2), (75, 37.1, 0.3), (110, 38.9, 4.7)):
            u, v = c.en(self.T + timedelta(hours=h), la, lo)
            self.assertAlmostEqual(u[0], h / 100, places=4)
            self.assertAlmostEqual(v[0], lo / 100, places=4)
        self.assertTrue(np.isfinite(c.u).all() and np.abs(c.u).max() < 5)  # la tierra toma el mar próximo

    def test_fuera_de_horas_o_de_zona(self):
        self.assertIsNone(self.bajar(self.T - timedelta(hours=5), self.T + timedelta(hours=5)))
        self.assertIsNone(self.bajar(self.T, self.T + timedelta(hours=5), lon=-9))
        self.assertFalse(self.bajar(self.T, T0 + timedelta(days=9)).cubre(T0 + timedelta(days=9)))

    def test_no_se_pide_la_posicion(self):
        pedidos = []
        for la, lo in ((39.01, 2.01), (39.99, 2.99), (39.5, 2.01)):
            self.bajar(self.T, self.T + timedelta(hours=9), la, lo)
            pedidos.append(sorted(self.pedidos))
        self.assertEqual(pedidos[0], pedidos[1])
        self.assertEqual(pedidos[0], pedidos[2])


class Vigilancia(unittest.TestCase):
    def estado(self, **respuestas):
        """Todas las fuentes recién salidas menos las que se digan: horas de edad, None (sin datos) o una excepción."""
        def leer(clave):
            r = respuestas.get(clave, 1)
            if isinstance(r, Exception):
                raise r
            return None if r is None else (datos._ahora() - timedelta(hours=r), None)
        fuentes = tuple((k, m, n, lambda k=k: leer(k)) for k, m, n, _ in vigilancia.FUENTES)
        with mock.patch.object(vigilancia, "FUENTES", fuentes), mock.patch.dict(vigilancia._guardado, clear=True):
            e = vigilancia.estado()
        self.led = e["led"]
        return {f["clave"]: f["luz"] for f in e["fuentes"]}, e["faltan"]

    def test_led(self):
        nada = OSError()
        for led, r in (("verde", {}), ("amarillo", dict(smoc=nada, radar=200)), ("naranja", dict.fromkeys(("arome", "arpege", "ecmwf"), 17.5)), ("naranja", dict.fromkeys(("sapo", "sapo_copia", "ola_medsea", "mfwam"))),
                       ("rojo", dict.fromkeys(("arome", "arpege", "ecmwf"), nada)), ("negro", dict.fromkeys((f[0] for f in vigilancia.FUENTES), nada))):
            self.estado(**r)
            self.assertEqual(self.led, led, r)

    def test_luces(self):
        luces, faltan = self.estado()
        self.assertEqual((set(luces.values()), faltan), ({"buena"}, []))
        luces, faltan = self.estado(socib=50, smoc=OSError(), arome=None)
        self.assertEqual((luces["socib"], luces["smoc"], luces["arome"], faltan), ("regular", "mala", "mala", []))

    def test_avisa_si_no_queda_ningun_modelo(self):
        self.assertEqual(self.estado(socib=OSError(), medsea=OSError(), smoc=OSError(), ecmwf=OSError(), sapo=None, sapo_copia=None, ola_medsea=None, mfwam=None)[1], ["corriente", "ola"])


if __name__ == "__main__":
    unittest.main()
