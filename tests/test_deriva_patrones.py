"""Patrones de búsqueda del Manual SAR II (5.6), su elección automática y los tiempos de respuesta. Casos inventados."""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from io import BytesIO

import numpy as np

from deriva import patrones
from deriva.areas import Relieve, Zona
from deriva.buscado import Pasada
from deriva.despliegue import Encargo, _rumbo_entre, conjunto, desplegar, pod, solo_en_la_mar
from deriva.objetos import se_ve
from deriva.sugerir import con_patrones, elegir
from deriva.unidades import FLOTA, Unidad, _tierra, distancia

DIA, NOCHE = datetime(2026, 7, 1, 10), datetime(2026, 7, 1, 22)
CENTRO = (39.3, 3.7)
DE = {u.nombre: u for u in FLOTA}


def nube(lat, lon, largo, ancho=None, eje=0):
    """Mapa de probabilidad normal, con sus desviaciones en millas."""
    ancho = ancho or largo
    m = max(largo, ancho) * 4
    k = np.cos(np.radians(lat))
    la, lo = np.meshgrid(np.linspace(-m, m, 90), np.linspace(-m, m, 90), indexing="ij")
    s, c = np.sin(np.radians(eje)), np.cos(np.radians(eje))
    d = np.exp(-((lo * s + la * c) / largo) ** 2 / 2 - ((lo * c - la * s) / ancho) ** 2 / 2)
    lado = 2 * m * 90 / 89
    return Relieve(lat - lado / 120, lat + lado / 120, lon - lado / 120 / k, lon + lado / 120 / k, 0, d / d.sum() / (lado / 90) ** 2)


def horizontes(T, lat, lon, s0, hs=(2, 6, 12)):
    return [(Zona(lat, lon, 3.3 * (s0 + .25 * h), 3.3 * (s0 + .25 * h), 0, .5), T + timedelta(hours=h), nube(lat, lon, s0 + .25 * h), 10, None, None) for h in hs]


class Trazas(unittest.TestCase):
    def test_cuadro_expansivo(self):
        t = patrones.cuadro(0.3, 42, CENTRO, 0, patrones.malla(nube(*CENTRO, 1)))
        self.assertAlmostEqual(distancia(t.puntos), 42, delta=0.2)
        tramos = [distancia(t.puntos[i:i + 2]) for i in range(len(t.puntos) - 1)]
        self.assertEqual(len(tramos) % 4, 1)                                       # 5, 9, 13, 17…
        self.assertAlmostEqual(tramos[0], t.separacion_mn, delta=0.01)
        self.assertAlmostEqual(tramos[2], 2 * t.separacion_mn, delta=0.01)
        self.assertAlmostEqual(tramos[-1], tramos[-3], delta=0.01)
        self.assertEqual(t.puntos[0], CENTRO)
        self.assertGreater(t.puntos[1][0], CENTRO[0])                              # el primero, al rumbo pedido
        self.assertAlmostEqual(t.pod, pod(0.3 / t.separacion_mn), places=6)

    def test_sectores(self):
        t = patrones.sectores(0.3, 27, CENTRO, 0, False, mapa=patrones.malla(nube(*CENTRO, .5)))
        radio = distancia(t.puntos[:2])
        self.assertLessEqual(radio, 5)
        self.assertAlmostEqual(distancia(t.puntos) % (9 * radio), 0, delta=0.2)     # tres diámetros: 9 radios por pasada
        self.assertEqual(t.puntos[0], t.puntos[-1])
        cerca, lejos = (float(t.visto(CENTRO[0] + d / 60, CENTRO[1])) for d in (0.05, radio * .95))
        self.assertGreater(cerca, lejos)
        self.assertGreater(patrones.sectores(0.15, 128, CENTRO, 0, True, 1).zona.largo_mn, 4)
        self.assertIsNone(patrones.sectores(0.3, 1, CENTRO, 0, False))

    def test_derrota_sigue_a_la_nube(self):
        linea, r = [(39.1, 3.45), (39.5, 3.95)], nube(39.33, 3.66, 9, 1, 44)
        for vuelve in (True, False):
            t = patrones.derrota(0.15, 128, linea, vuelve, r)
            self.assertLess(distancia(t.puntos), 131)
            self.assertGreater(t.poc, 0.3)
            self.assertEqual(distancia([t.puntos[0], t.puntos[-1]]) < 2, vuelve)
        self.assertIsNone(patrones.derrota(0.15, 128, [CENTRO, CENTRO], True, r))

    def test_costeo_por_la_mar_y_donde_estan(self):
        g = np.random.default_rng(1)
        la, lo = 39.43 + g.uniform(-.06, .06, 900), 3.27 + g.uniform(-.06, .06, 900)
        si = _tierra(la, lo) & ~_tierra(la, lo + .004)
        t = patrones.costeo(0.3, 26, list(zip(la[si], lo[si])), 0.4, False, (39.3, 3.13))
        self.assertFalse(_tierra(*np.array(t.puntos).T).any())
        self.assertLessEqual(distancia(t.puntos), 26.5)
        self.assertTrue(0.2 < t.poc <= 0.4 and 0 < t.pod < 1)
        self.assertIsNone(patrones.costeo(0.3, 26, [], 0.4, False, CENTRO))

    def test_lo_recorrido_vale_para_actualizar(self):
        p = patrones.cuadro(0.3, 42, CENTRO, 0).puntos
        self.assertEqual(len(patrones.util("SS", p)), 2 * (len(p) - 1))
        Pasada(tuple(patrones.util("SS", p)), DIA, NOCHE, 0.3, 0.5)
        self.assertEqual(patrones.util("PS", p), p)


class Respuesta(unittest.TestCase):
    def test_horario(self):
        """De 9 a 17, hora local; el cambio de hora cuenta."""
        m = DE["Salvamar Mimosa"]
        for utc, minutos in ((datetime(2026, 7, 1, 7), 20), (datetime(2026, 7, 1, 6, 59), 30), (datetime(2026, 7, 1, 15), 30), (datetime(2026, 1, 15, 15, 59), 20), (datetime(2026, 1, 15, 7, 30), 30)):
            self.assertEqual(m.respuesta(utc), timedelta(minutes=minutos), utc)
        self.assertEqual(Unidad("x", "guardamar", "", 39, 3, 25, 15, 40, 6, 20).respuesta(NOCHE), timedelta(minutes=20))

    def test_el_mas_cercano_va_primero(self):
        """Cerca de Portocolom: el helicóptero de Palma y la Salvamar Mimosa, y la Guardamar de relevo. De día y de noche."""
        flota = [u for u in FLOTA if u.operativa]
        for T, sale in ((DIA, 20), (NOCHE, 30)):
            r = elegir([Encargo(u) for u in flota], horizontes(T, 39.40, 3.45, .3), T, mar=True)
            van = [flota[i].nombre for i, _ in r["elegidas"]]
            self.assertEqual(van[:2], ["Helimer Palma (AW139)", "Salvamar Mimosa"])
            self.assertNotIn("Guardamar", van)
            b = r["busquedas"][1]
            self.assertEqual(b.salida, T + timedelta(minutes=sale))
            self.assertTrue(b.entrada == b.llegada and b.fin == r["hasta"])
            self.assertTrue(r["fuera"][[u.nombre for u in flota].index("Guardamar")].startswith("de relevo: en zona a las"))

    def test_otro_organismo_solo_si_llega_bastante_antes(self):
        propio, ajeno = Unidad("propio", "helicoptero", "", 39.0, 3.0, 145, 60, 4.5, 150, 25), Unidad("ajeno", "helicoptero", "", 39.0, 3.0, 145, 60, 4.5, 150, 15, organismo="Otro")
        r = elegir([Encargo(ajeno), Encargo(propio)], horizontes(DIA, *CENTRO, 1), DIA)
        self.assertEqual(r["elegidas"][0][0], 1)
        r = elegir([Encargo(Unidad("ajeno", "helicoptero", "", 39.0, 3.0, 145, 60, 4.5, 150, 5, organismo="Otro")), Encargo(propio)], horizontes(DIA, *CENTRO, 1), DIA)
        self.assertEqual(r["elegidas"][0][0], 0)

    def test_la_cruz_roja_solo_costea(self):
        g = np.random.default_rng(1)
        la, lo = 38.89 + g.uniform(-.05, .05, 3000), 1.44 + g.uniform(-.08, .08, 3000)
        si = _tierra(la, lo) & ~_tierra(la - .006, lo)
        costa, flota = list(zip(la[si], lo[si]))[:200], [DE[n] for n in ("Helimer Palma (AW139)", "Salvamar Naos", "Cruz Roja Ibiza")]
        H = horizontes(DIA, 38.85, 1.45, 1)
        r = elegir([Encargo(u) for u in flota], H, DIA, mar=True, costa=[(costa, .35)] * 3)
        self.assertEqual((r["costeo"], r["fuera"][2]), ([], "la costa con probabilidad ya la recorre otra unidad"))
        flota = [flota[0], replace(flota[1], velocidad_kt=6, busqueda_kt=3), flota[2]]      # si la otra no da para toda
        r = elegir([Encargo(u) for u in flota], H, DIA, mar=True, costa=[(costa, .35)] * 3)
        self.assertNotIn(2, [i for i, _ in r["elegidas"]])
        self.assertEqual([(i, b.patron) for i, b in r["costeo"]], [(2, "OS")])
        r = elegir([Encargo(u) for u in flota], H, DIA, mar=True, costa=[(costa, .01)] * 3)
        self.assertFalse(r["costeo"])
        self.assertIn("no hace falta", r["fuera"][2])

    def test_el_helicoptero_costea_lo_que_no_recorre_la_salvamar(self):
        g = np.random.default_rng(1)
        la, lo = g.uniform(39.55, 40.12, 400000), g.uniform(2.5, 4.35, 400000)         # el norte de Mallorca y toda Menorca
        si = _tierra(la, lo) & ~(_tierra(la + .006, lo) & _tierra(la - .006, lo) & _tierra(la, lo + .006) & _tierra(la, lo - .006))
        costa = list(zip(la[si], lo[si]))[:2000]
        flota = [DE[n] for n in ("Helimer Palma (AW139)", "Salvamar Antares")]
        H = horizontes(DIA, 39.8, 3.6, 12)
        plan = lambda parte: elegir([Encargo(u, barrido_mn=.5) for u in flota], H, DIA, mar=True, es_persona=False, costa=[(costa, parte)] * 3)["busquedas"]
        van = {b.unidad.nombre: b for b in plan(.6)}
        heli, barco = (van[u.nombre] for u in flota)
        self.assertEqual((heli.patron, barco.patron), ("OS", "OS"))
        self.assertLess(heli.poc + barco.poc, .6001)
        self.assertLess((heli.visto(*np.array(barco.puntos).T) > 0).mean(), .15)        # cada uno, su tramo
        self.assertIn("cortados", " ".join(heli.avisos))
        self.assertNotEqual({b.unidad.nombre: b.patron for b in plan(.1)}[flota[0].nombre], "OS")     # con poca en la costa, el helicóptero a la mar


class Automatico(unittest.TestCase):
    def plan(self, patron, relieve, unidades=("Salvamar Mimosa",), **mas):
        z = Zona(*CENTRO, 6, 6, 0, .5)
        return con_patrones([Encargo(DE[u], patron=patron) for u in unidades], z, DIA + timedelta(hours=2), DIA, relieve, 10, **mas)

    def test_segun_el_datum(self):
        for s, patron in ((0.4, "VS"), (1.2, "SS"), (5, "PS")):
            b, = self.plan("auto", nube(*CENTRO, s))
            self.assertEqual(b.patron, patron)
            self.assertTrue(b.porque)
            self.assertIn("TSR", dict(b.descartados))
            self.assertNotIn(patron, dict(b.descartados))

    def test_derrota_y_varias_unidades(self):
        b = self.plan("auto", nube(*CENTRO, 8, 1.7, 45), ("Helimer Palma (AW139)", "Salvamar Mimosa"), linea=[(39.18, 3.55), (39.42, 3.85)])
        self.assertEqual([x.patron for x in b][0], "TSR")
        self.assertIn(b[1].patron, ("PS", "CS"))
        poc, pos = conjunto(b, nube(*CENTRO, 8, 1.7, 45))
        self.assertLessEqual(pos, sum(x.pos for x in b) + 1e-3)          # lo visto dos veces no se cuenta dos veces
        self.assertGreater(pos, max(x.pos for x in b))

    def test_dos_aeronaves_no_en_la_misma_zona(self):
        b = self.plan("auto", nube(*CENTRO, 1.5), ("Helimer Palma (AW139)", "CN-235 (801 Escuadrón)", "Salvamar Mimosa"))
        self.assertFalse(any("Comparte zona" in a for x in b for a in x.avisos))

    def test_a_mano_todos(self):
        linea, r = [(39.2, 3.6), (39.4, 3.8)], nube(*CENTRO, 1.5)
        for patron in ("PS", "CS", "SS", "VS", "TSR", "TSN"):
            b, = self.plan(patron, r, linea=linea)
            self.assertEqual((b.aviso, b.patron, b.porque), ("", patron, "Elegido a mano"))
            self.assertTrue(0 < b.pos <= b.poc <= 1)
            self.assertEqual(b.ruta[-1], b.puntos[0])
            self.assertEqual([t for t, *_ in b.instantes()], sorted(t for t, *_ in b.instantes()))
        self.assertIn("costa", self.plan("OS", r)[0].aviso)
        self.assertIn("derrota", self.plan("TSR", r)[0].aviso)

    def test_tramos_demasiado_juntos(self):
        """En una zona pequeña, la aeronave repite con tramos más separados: la misma cobertura total."""
        b, = desplegar([Encargo(DE["Helimer Palma (AW139)"])], Zona(*CENTRO, 1.5, 1.5, 0, .5), DIA + timedelta(hours=2), DIA, nube(*CENTRO, .4), fija=True)
        self.assertGreaterEqual(b.separacion_mn, 0.099)
        self.assertTrue(any("pasadas con tramos cada 0,1" in a for a in b.avisos), b.avisos)
        vuela = distancia(b.puntos) / ((b.fin - b.entrada).total_seconds() / 3600)
        self.assertTrue(0.6 * 60 < vuela < 1.05 * 60, vuela)             # ni se queda parada ni va más deprisa de lo que puede

    def test_cuadro_por_donde_se_llega(self):
        """El primer tramo, al rumbo de llegada desde la base; con el sol bajo de frente, el más próximo que lo evita. Una aeronave, a 500 pies."""
        def primero(horas, se_ve=None):
            b, = desplegar([Encargo(DE["Helimer Palma (AW139)"], patron="SS", altura_auto=True, se_ve=se_ve)], Zona(*CENTRO, 3, 3, 0, .5), DIA + timedelta(hours=horas), DIA, nube(*CENTRO, .8), es_persona=not se_ve)
            giro = (_rumbo_entre(b.puntos[0], b.puntos[1]) - _rumbo_entre(b.ruta[-2], b.puntos[0]) + 180) % 360 - 180
            return b, giro
        b, giro = primero(2)
        self.assertLess(abs(giro), 1)
        b, giro = primero(8)
        self.assertTrue(1 < abs(giro) <= 46, giro)
        self.assertIn("Tramos reorientados para evitar el sol de frente", b.avisos)
        self.assertFalse([a for a in b.avisos if a.startswith("Sol bajo")])
        b, _ = primero(2, se_ve("balsa con lastre", None))
        self.assertEqual((b.unidad.altura_m, [a for a in b.avisos if "Altura de búsqueda" in a]), (150, []))

    def test_paralelos_avanzan_con_la_deriva(self):
        z = Zona(*CENTRO, 8, 3, 90, .5)
        norte = lambda g: (lambda b: b.puntos[-1][0] - b.puntos[0][0])(desplegar([Encargo(DE["Salvamar Mimosa"], patron="PS")], z, DIA + timedelta(hours=2), DIA, nube(*CENTRO, 2), fija=True, hacia=g)[0])
        self.assertTrue(norte(20) > 0 > norte(160))
        self.assertEqual(norte(90), norte(None))                          # a lo largo de los tramos no dice por dónde empezar

    def test_la_llegada_es_a_donde_empieza(self):
        for b in desplegar([Encargo(DE[n], patron="PS") for n in ("Salvamar Mimosa", "Salvamar Saiph", "Helimer Palma (AW139)")], Zona(*CENTRO, 14, 9, 30, .5), DIA + timedelta(hours=3), DIA, nube(*CENTRO, 5)):
            self.assertLess(distancia(b.ruta) - b.millas, .21, b.unidad.nombre)
            self.assertGreaterEqual(b.entrada + timedelta(seconds=1), b.llegada)
            self.assertEqual(b.ruta[-1], b.puntos[0])

    def test_se_vuelve_desde_donde_se_acaba(self):
        """Y con la autonomía contada así: un helicóptero no se queda sin la vuelta."""
        u = replace(DE["Helimer Palma (AW139)"], autonomia_h=3.0)
        z = Zona(39.0, 3.6, 60, 12, 90, .9)
        for patron in ("PS", "CS"):
            b, = desplegar([Encargo(u, patron=patron, horas=4)], z, DIA + timedelta(hours=3), DIA)
            self.assertEqual(b.aviso, "")
            vuelve = distancia([b.puntos[-1], (u.lat, u.lon)]) / u.velocidad_kt
            self.assertAlmostEqual((b.regreso - b.fin) / timedelta(hours=1), vuelve, delta=.01)
            self.assertLessEqual((b.regreso - b.salida) / timedelta(hours=1), 3.02)

    def test_una_zona_estrecha_no_se_queda_en_una_pasada(self):
        """Lo que se dice que se barre es lo que se barre."""
        for ancho in (4, 6, 8, 9.7, 12):
            b, = desplegar([Encargo(DE["Salvamar Mimosa"], patron="PS", barrido_mn=5.4)], Zona(39.2, 3.0, 34, ancho, 90, .9), DIA + timedelta(hours=3), DIA, fija=True)
            kt = distancia(b.puntos) / ((b.fin - b.entrada) / timedelta(hours=1))
            self.assertTrue(.7 * b.unidad.busqueda_kt < kt < 1.02 * b.unidad.busqueda_kt, (ancho, kt))
            self.assertAlmostEqual(b.cobertura, b.barrido_mn / b.separacion_mn, delta=.25 * b.cobertura)

    def test_la_pod_del_costeo_tiene_tope(self):
        costa = [(39.128 + .0005 * k, 2.917) for k in range(40)]
        for barrido in (.05, .1, .5, 3):
            for aerea in (False, True):
                t = patrones.costeo(barrido, 30, costa, .5, aerea, (39.1, 2.9))
                self.assertTrue(0 < t.pod <= .8, (barrido, aerea, t.pod))
                self.assertLessEqual(float(t.visto(*np.array(costa).T).max()), .8)

    def test_lo_varado_solo_lo_ve_quien_costea(self):
        """Con todo en la orilla, barrer la mar no encuentra nada, y costear sí."""
        costa, r = [(39.128 + .0005 * k, 2.917) for k in range(40)], nube(39.14, 2.95, 1)
        self.assertIs(solo_en_la_mar(r, [], .5), r)
        medio = solo_en_la_mar(r, costa, .4)
        self.assertAlmostEqual(medio.densidad.sum() / r.densidad.sum(), .6, 6)
        i, j = (int((v - a) / (b - a) * n) for v, a, b, n in ((39.137, r.sur, r.norte, r.densidad.shape[0]), (2.917, r.oeste, r.este, r.densidad.shape[1])))
        self.assertLess(medio.densidad[i, j], .6 * r.densidad[i, j])
        z, mar = Zona(39.14, 2.95, 3, 3, 0, .5), solo_en_la_mar(r, costa, 1.0)
        for patron, minimo, maximo in (("PS", 0, .01), ("OS", .5, 1)):
            b = desplegar([Encargo(DE["Salvamar Mimosa"], patron=patron)], z, DIA + timedelta(hours=2), DIA, mar, costa=costa, varadas=1.0)
            self.assertTrue(minimo <= conjunto(b, mar)[1] <= maximo, (patron, conjunto(b, mar)))

    def test_costeo_acaba_cuando_acaba(self):
        b, = desplegar([Encargo(DE["Salvamar Mimosa"], patron="OS")], Zona(39.14, 2.95, 3, 3, 0, .5), DIA + timedelta(hours=2), DIA, nube(39.14, 2.95, 1), costa=[(39.128 + .001 * k, 2.917) for k in range(20)], varadas=.4)
        self.assertEqual(b.aviso, "")
        vuela = distancia(b.puntos) / ((b.fin - b.entrada).total_seconds() / 3600)
        self.assertTrue(.7 * b.unidad.busqueda_kt < vuela < 1.1 * b.unidad.busqueda_kt, vuela)

    def test_paralelos_a_lo_largo_y_transversal_a_lo_ancho(self):
        z, r = Zona(*CENTRO, 8, 3, 90, .5), nube(CENTRO[0], CENTRO[1] + .06, 2)
        ps, cs = (desplegar([Encargo(DE["Salvamar Mimosa"], patron=p)], z, DIA + timedelta(hours=2), DIA, r, fija=True)[0] for p in ("PS", "CS"))
        self.assertGreater(distancia(ps.puntos[:2]), distancia(cs.puntos[:2]))
        self.assertGreater(cs.puntos[0][1], CENTRO[1])                     # empieza por el extremo con más probabilidad
        self.assertAlmostEqual(ps.pos, cs.pos, places=6)


class Salidas(unittest.TestCase):
    def test_srutxt_y_pdf(self):
        from fastapi.testclient import TestClient
        from pypdf import PdfReader

        from deriva.web.servidor import app
        c, r = TestClient(app), nube(*CENTRO, 1.2)
        m = float(r.densidad.max())
        u = next(x for x in c.get("/api/unidades").json()["flota"] if x["nombre"] == "Salvamar Mimosa")
        self.assertEqual((u["alistamiento_min"], u["alistamiento_noche_min"], u["sistemas"]["df"]), (20, 30, "si"))
        cuerpo = {"zona": {"lat": CENTRO[0], "lon": CENTRO[1], "largo": 4, "ancho": 4, "eje": 0, "poc": .5}, "instante": "2026-07-01T12:00Z", "aviso": "2026-07-01T10:00Z", "viento_kt": 10, "viento_de": 250,
                  "objetos": ["persona"], "ola_m": 0.5, "visibilidad_mn": 10, "desde": "2026-07-01T10:30Z", "hasta": "2026-07-01T14:30Z",
                  "relieve": {"sur": r.sur, "norte": r.norte, "oeste": r.oeste, "este": r.este, "maximo": m, "filas": 90, "columnas": 90, "valores": [int(v) for v in (r.densidad / m * 1000).ravel()]}}
        for patron, escrito, sru in (("auto", "Cuadro expansivo", "Expanding Square"), ("VS", "Sectores", "Sector Search")):
            d = c.post("/api/desplegar", json=cuerpo | {"unidades": [u | {"patron": patron}]}).json()
            x = d["unidades"][0]
            self.assertEqual((x["patron_nombre"], x["fin"]), (escrito, "2026-07-01T14:30:00Z"))
            self.assertIn(sru, d["srutxt"])
            medio = {k: x[k] for k in ("nombre", "tipo", "base", "altura_m", "puntos", "vertices", "busqueda_kt", "separacion", "barrido", "cobertura", "area", "poc", "pod", "pos", "avisos", "patron", "medida")}
            medio |= {"horas": {k: x[k] for k in ("salida", "entrada", "fin", "regreso")}, "equipo": "Operativo: Radiogoniómetro (DF)"}
            z = {"nombre": "Prioritaria", "vertices": d["entera"]["vertices"][:4], "largo": 4, "ancho": 4, "eje": 0, "area": 16}
            p = c.post("/api/accion", json={"caso": "PRUEBA", "objetos": ["persona"], "lkp": CENTRO, "inicio": cuerpo["aviso"], "aviso": cuerpo["aviso"], "instante": cuerpo["instante"], "zona": z,
                                            "unidades": [medio], "poc": d["poc"], "pos": d["pos"], "campos": {}, "simulacion": True, "solo": u["nombre"]})
            self.assertEqual(p.status_code, 200, p.text[:300])
            texto = " ".join(h.extract_text() for h in PdfReader(BytesIO(p.content)).pages)
            self.assertIn(f"{escrito} ({x['patron']})", " ".join(texto.split()))

    def test_sin_barrido_las_que_antes_llegan(self):
        from fastapi.testclient import TestClient

        from deriva.web.servidor import app
        c, r = TestClient(app), nube(39.40, 3.45, 1.2)
        m = float(r.densidad.max())
        flota = [u for u in c.get("/api/unidades").json()["flota"] if u["operativa"]]
        h = {"zona": {"lat": 39.40, "lon": 3.45, "largo": 4, "ancho": 4, "eje": 0, "poc": .5}, "instante": "2026-07-01T12:00Z", "viento_kt": 10,
             "relieve": {"sur": r.sur, "norte": r.norte, "oeste": r.oeste, "este": r.este, "maximo": m, "filas": 90, "columnas": 90, "valores": [int(v) for v in (r.densidad / m * 1000).ravel()]}}
        d = c.post("/api/sugerir", json={"horizontes": [h], "unidades": flota, "aviso": "2026-07-01T10:00Z", "objetos": ["boya de deriva"]}).json()       # no está en las tablas
        self.assertTrue(d["falta_barrido"])
        self.assertEqual([u["nombre"] for u in d["elegidas"]][:2], ["Helimer Palma (AW139)", "Salvamar Mimosa"])
        self.assertFalse(any("Cruz Roja" in u["nombre"] for u in d["elegidas"]))


if __name__ == "__main__":
    unittest.main()
