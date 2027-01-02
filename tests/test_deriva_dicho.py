"""Las maneras de decir una travesía: de un puerto a otro, siempre a distancia cero y sin preguntar lo que ya se ha dicho."""
import unittest
from datetime import timedelta, timezone
from datetime import datetime, timezone
from itertools import cycle, islice, product

import numpy as np

from deriva import derrota, dicho, hipotesis
from deriva.interpretar import interpretar
from deriva.geo import leer_posicion

AHORA = datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)
SALE = ["sale de {}", "ha salido de {}", "zarpó del puerto de {}", "sale de la marina de {}", "salió del club náutico de {}", "sale del varadero de {}", "salía del pantalán del puerto deportivo de {}", "parte del muelle de {}",
        "último puerto de escala {}", "puerto de salida: {}", "origen {}", "desatracó del pto. {}", "soltó amarras en {}"]
VA = ["con destino {}", "con destino a {}", "con rumbo a {}", "rumbo {}", "con ruta hacia {}", "con derrota a {}", "con idea de ir a {}", "con intención de fondear en {}", "tenía previsto arrumbar al puerto de {}", "estaba previsto que arrumbara a {}",
      "puerto de destino {}", "próxima escala {}", "y quería llegar a {}", "iba hacia {}", "camino de {}", "pensaba pasar la noche en {}", "se dirigía al fondeadero de {}", "a {}"]
CUANDO = {"ayer a las 9": "2026-12-30T08:00", "ayer a las 0900": "2026-12-30T08:00", "a las 9": "2026-12-31T08:00", "ETD 0900": "2026-12-31T08:00", "ayer 9h": "2026-12-30T08:00"}


def lee(*t):
    return interpretar(list(t), AHORA)


def viaje(t):
    return lee(t)["hipotesis"][0]["campos"]["travesia"]


class Dicho(unittest.TestCase):
    def test_salidas_y_destinos(self):
        for (sale, va), (cuando, hora) in zip(product(SALE, VA), cycle(CUANDO.items())):
            frase = f"velero {sale.format('Ciutadella')} {cuando} {va.format('Formentera')}"
            with self.subTest(frase):
                d = lee(frase)
                t = d["hipotesis"][0]["campos"]["travesia"]
                self.assertEqual((t["origen"], t["destino"], t["salida"], d["preguntas"]), (["Ciutadella"], ["Puertos de Formentera"], [hora], []))

    def test_puertos_de_casa(self):
        """Cada puerto por su nombre, de salida y de llegada, y todos junto al mar."""
        sitios = ["Maó", "Fornells", "Addaia", "Palma", "Club de Mar", "Can Barbarà", "Puerto Portals", "Port Adriano", "Santa Ponsa", "Port d'Andratx", "Sóller", "Port de Pollença", "Alcudiamar", "Cala Ratjada", "Porto Cristo", "Porto Colom", "Cala d'Or",
                  "Colònia de Sant Jordi", "Sa Ràpita", "Cabrera", "Marina Botafoch", "Santa Eulalia", "San Antonio", "La Savina", "s'Espalmador"]
        for a, b in zip(sitios, islice(cycle(sitios), 3, None)):
            with self.subTest(a + " " + b):
                t = viaje(f"lancha sale del puerto de {a} ayer a las 9 con destino al puerto de {b}")
                self.assertTrue(len(t["origen"]) == len(t["destino"]) == 1, t)
                _, la, lo = hipotesis.situar(a)
                self.assertTrue(38.6 < la < 40.1 and 1.2 < lo < 4.4, (a, la, lo))
                self.assertLess(derrota.a_costa(la, lo)[0], 1.5, a)

    def test_solo_el_puerto(self):
        d = lee("velero puerto de ciutadella ayer a las 9")
        self.assertEqual(d["hipotesis"][0]["campos"]["travesia"]["origen"], ["Ciutadella"])
        self.assertTrue(len(d["preguntas"]) == 1 and d["preguntas"][0].startswith("Destino"), d["preguntas"])
        d = lee("velero sale de puerto ayer a las 9 con destino Cabrera")
        self.assertEqual((d["hipotesis"][0]["campos"]["travesia"]["destino"], d["preguntas"]), (["Cabrera"], ["Salida: ¿de qué puerto salió?"]))
        d = lee("velero sale de puerto ayer a las 9 con destino Cabrera", "de Palma")
        self.assertEqual((d["hipotesis"][0]["campos"]["travesia"]["origen"], d["preguntas"]), (["Palma"], []))
        # Quien cae al agua cerca de un puerto no ha «salido» de él: ahí la distancia sí importa.
        self.assertIn("distancia", lee("hombre al agua cerca de Portocolom a las 9")["preguntas"][0])

    def test_erratas(self):
        d = lee("velero sale de cituadella ayer a las 9 hacia fomentera")
        self.assertEqual(d["hipotesis"][0]["campos"]["travesia"]["origen"], ["Ciutadella"])
        self.assertIn("«cituadella» se entiende como Ciutadella", d["hipotesis"][0]["dudas"])
        for bien in ("marinero", "ciudadano", "alicante", "moraira"):
            self.assertEqual(dicho.corrige(bien), (bien, []))

    def test_frases_de_radio(self):
        """Las formas normalizadas, en español y en inglés."""
        for frase in ("velero, último puerto de escala Mahón, puerto de destino Palma, ETD 0900, ETA 2100", "sailing yacht, last port of call Mahon, bound for Palma, ETD 0900",
                      "sailing vessel departed from Mahon at 0900, port of destination Palma, overdue"):
            t = viaje(frase)
            self.assertEqual((t["origen"], t["destino"], t["salida"]), (["Maó"], ["Palma"], ["2026-12-31T08:00"]), frase)
        self.assertTrue(lee("fishing vessel sinking 5 miles south of Portocolom at 1000")["hipotesis"][0]["campos"].get("posicion"))

    def test_origen_no_es_hacia_atras(self):
        self.assertFalse(lee("velero, origen Palma, destino Cabrera, ayer a las 9")["hipotesis"][0]["campos"]["hacia_atras"])
        self.assertTrue(lee("restos hallados a las 9 en 39°20'N 003°30'E, calcular el origen de la deriva")["hipotesis"][0]["campos"]["hacia_atras"])


class DistanciaACosta(unittest.TestCase):
    def por(self, a, b, navega):
        """Millas a la costa en cada punto de la ruta, fuera de los puertos."""
        a, b = hipotesis.situar(a)[1:], hipotesis.situar(b)[1:]
        r = []
        for _, g in derrota.rutas(a, b, navega):
            c = (a, *g, b)
            p = np.concatenate([np.linspace(x, y, max(int(derrota.millas(x, y) / .3), 2)) for x, y in zip(c, c[1:])])
            lejos = np.min([np.hypot(p[:, 0] - q[0], (p[:, 1] - q[1]) * .77) * 60 for q in (a, b)], axis=0) > derrota.LIBRE_MN
            self.assertFalse(derrota._tierra(*p[lejos].T).any(), (a, b, navega))
            r.append(derrota.a_costa(*p[lejos].T))
        return np.concatenate(r)

    def test_menores_y_buques(self):
        for a, b in (("Palma", "Cala Ratjada"), ("Sóller", "Maó"), ("Palma", "Cabrera")):
            with self.subTest(a + b):
                cerca, lejos = self.por(a, b, "cabotaje"), self.por(a, b, "altura")
                self.assertLess(np.median(cerca), 4)
                self.assertGreater(lejos.min(), 1.2)
                self.assertGreater(np.median(lejos), np.median(cerca) + 1.5)
        self.assertGreater(self.por("Barcelona", "Argel", "altura").min(), 1.2)

    def test_las_particulas_tambien(self):
        from datetime import datetime as D
        from deriva.travesia import Travesia
        a, b = hipotesis.situar("Palma")[1:], hipotesis.situar("Cala Ratjada")[1:]
        for navega in ("cabotaje", "altura"):
            t = Travesia((a, a), ((b, b),), (D(2026, 12, 30, 8), D(2026, 12, 30, 8)), (5, 6), D(2026, 12, 31, 8), "incierto", navega=navega)
            la, lo = (np.asarray(x) for x in t.sortear(1500, np.random.default_rng(1))[:2])
            lejos = np.min([np.hypot(la - q[0], (lo - q[1]) * .77) * 60 for q in (a, b)], axis=0) > derrota.LIBRE_MN
            d = derrota.a_costa(la[lejos], lo[lejos])
            self.assertTrue(d.min() > .9 if navega == "altura" else np.percentile(d, 95) < 6, (navega, d.min(), np.percentile(d, 95)))

    def test_segun_la_embarcacion(self):
        for frase, navega in (("velero de 11 m", "cabotaje"), ("velero de 30 m", "altura"), ("lancha", "cabotaje"), ("mercante", "altura"), ("ferry", "altura"), ("patera", None)):
            self.assertEqual(viaje(f"{frase} sale de Palma ayer a las 9 hacia Alcúdia").get("navega"), navega, frase)


class CienCasos(unittest.TestCase):
    """Fallos que sacaron los cien casos inventados."""
    def lee(self, *dichos):
        return interpretar(list(dichos))

    def test_sitios_que_se_llaman_igual(self):
        caso = "Kayak con 1 persona a 2 millas al sur de {} hace 3 horas"
        r = self.lee(caso.format("cap Blanc"))                       # acababa en El Cabo, Asturias
        self.assertTrue(r["preguntas"])
        q, = r["contexto"]
        self.assertEqual((q["clave"], q["texto"]), ("sitio", "¿Qué Cap Blanc?"))
        self.assertTrue(q["opciones"][0].startswith("Mallorca"), q)   # el del faro
        for o in q["opciones"]:
            h = self.lee(caso.format("cap Blanc"), f"Sitio: {o}")["hipotesis"][0]["campos"]
            la, lo = leer_posicion(h["posicion"])
            la0, lo0 = leer_posicion(o.split(" · ")[1])
            self.assertLess(abs(la0 - la - 2 / 60) + abs(lo - lo0), .002)
        for dicho in ("Punta Prima, en Menorca,", "Punta Prima de Menorca"):
            self.assertAlmostEqual(leer_posicion(self.lee(caso.format(dicho))["hipotesis"][0]["campos"]["posicion"])[1], 4.278, 2)
        self.assertEqual(self.lee("Kayak en cap Blanc hace 3 horas")["contexto"][0]["clave"], "sitio")

    def test_sitios_de_ibiza_y_formentera(self):
        """La Mola de Formentera acababa en Menorca, y cala Jondal, en Asturias."""
        for dicho, donde in (("a 5 millas al sur de la Mola de Formentera", (38.580, 1.584)), ("frente a Cala Jondal", (38.861, 1.31)), ("frente a Cala Comte", (38.962, 1.21)), ("frente a cala Conta", (38.962, 1.21)),
                             ("a 2 millas al sur de Cala d'Hort", (38.857, 1.223)), ("a 2 millas al sur de la Mola de Menorca", (40.017, 4.138)), ("a 1 milla al este de Cala Llonga, en Ibiza,", (38.953, 1.54))):
            la, lo = leer_posicion(self.lee(f"Tabla de paddle surf con 1 persona {dicho} hace 2 horas")["hipotesis"][0]["campos"]["posicion"])
            self.assertLess(abs(la - donde[0]) + abs(lo - donde[1]), .03, (dicho, la, lo))
        for dicho in ("la Mola", "Cala Llonga", "los Freus"):
            self.assertEqual(self.lee(f"Kayak a 2 millas al sur de {dicho} hace 1 hora")["contexto"][0]["clave"], "sitio", dicho)

    def test_posicion_tierra_adentro(self):
        r = self.lee("Windsurfista a 20 millas al norte de cap de Barbaria hace 5 horas")        # el centro de Ibiza
        self.assertTrue(any("cae en tierra" in p for p in r["preguntas"]), r["preguntas"])
        self.assertFalse(self.lee("Windsurfista a 2 millas al oeste de cap de Barbaria hace 5 horas")["preguntas"])

    def test_llevar_radiobaliza_no_es_que_haya_saltado(self):
        ruta = "Un velero de 8 metros salió de Portocolom el 1 de enero hacia Maó. "
        for dice, lleva in (("Lleva radiobaliza y VHF. Sin noticias.", 1), ("Con RB y balsa, no hay noticias desde entonces.", 1), ("Lleva VHF y radiobaliza.", 0)):
            r = self.lee(ruta + dice)
            self.assertIn("travesia", r["hipotesis"][0]["campos"], dice)
            self.assertEqual("baliza" in [x["clave"] for x in r["contexto"]], not lleva, dice)
        self.assertEqual(self.lee("Radiobaliza activada de un velero en 39 50 N 3 40 E hace 2 horas")["hipotesis"][0]["titulo"][:11], "Radiobaliza")
        self.assertEqual(self.lee("Velero con EPIRB activada en 39 50 N 3 40 E hace 2 horas")["hipotesis"][0]["titulo"][:11], "Radiobaliza")

    def test_mascotas_a_bordo_y_la_isla_que_se_dice(self):
        t = ("Un velero de 8 metros, salió de Cala Romántica (Mallorca), el dia 01 de enero e iba para Cala Fornells en Menorca, iban 6 personas, 2 perros y un gato. "
             "No lleva AIS, pero si lleva RB y VHF. No hay noticias desde entonces.")
        r = self.lee(t)
        c = r["hipotesis"][0]["campos"]
        self.assertEqual(c["objetos"], ["velero"])
        self.assertIn("Fornells · 40°", c["travesia"]["destino"][0])
        self.assertNotIn("baliza", [x["clave"] for x in r["contexto"]])
        self.assertEqual(hipotesis.situar("Cala Fornells")[0], "Cala Fornells")
        self.assertIn("animal muerto", hipotesis._objetos("un velero con 2 personas informa de una vaca muerta"))

    def test_los_de_a_bordo_no_estan_en_el_agua(self):
        for que, objeto in (("Mercante de 90 m con 9 personas", "buque a la deriva"), ("Ferry con 200 personas", "buque a la deriva"), ("Barco con 3 personas", "embarcación deportiva"),
                            ("Embarcación de buceo de 9 m con 6 personas", "embarcación deportiva")):
            for resto in (" salió de Maó hacia Palma hace 20 horas y no ha llegado", " sin gobierno a 10 millas al sur de Cabrera hace 2 horas"):
                self.assertEqual(self.lee(que + resto)["hipotesis"][0]["campos"]["objetos"], [objeto], que + resto)
        for dicho in ("Persona caída de un ferry con 200 personas", "Un mercante con 9 tripulantes informa de hombre al agua", "Desaparecido del barco con 3 personas un tripulante"):
            self.assertTrue(self.lee(dicho + " a 10 millas al sur de Cabrera hace 2 horas")["hipotesis"][0]["campos"]["objetos"][0].startswith("persona"), dicho)


class ElAno(unittest.TestCase):
    """Con año, el que se escribe; sin año, el que corre, o el anterior si esa fecha aún no ha llegado."""
    def salida(self, cuando):
        from datetime import datetime, timezone
        from deriva.interpretar import interpretar
        ahora = datetime(2027, 1, 2, 13, tzinfo=timezone.utc)
        d = interpretar([f"Velero de 8 m con 3 personas salió de Portocolom hacia Maó {cuando} y no ha llegado"], ahora)
        p = interpretar([f"Persona al agua en 39 30 N 3 50 E {cuando}"], ahora)
        return d["hipotesis"][0]["campos"]["travesia"].get("salida"), p["hipotesis"][0]["campos"].get("hora")

    def test_escrito(self):
        for cuando in ("el 1 de enero de 2026 a las 9", "el 1 de enero  de 2026 a las 9", "el 1 de enero de 2026, a las 9", "el 1 enero 2026 a las 9", "el 1 de enero del 2026 a las 9", "el 1/1/2026 a las 9", "el 1-1-2026 a las 9", "el 01.01.26 a las 9", "el 2026-01-01 a las 9", "a las 9 del 1 de enero 2026"):
            self.assertEqual(self.salida(cuando), (["2026-01-01T08:00"], "2026-01-01T08:00"), cuando)

    def test_sin_escribir(self):
        for cuando, t in (("el 1 de enero a las 9", "2027-01-01T08:00"), ("el 30 de diciembre a las 9", "2026-12-30T08:00"), ("el 1 de enero a las 2030", "2027-01-01T19:30")):
            self.assertEqual(self.salida(cuando), ([t], t), cuando)


class DosRutas(unittest.TestCase):
    def test_cuanto_pesa_la_otra(self):
        a, b = (39.0, 3.0), (39.0, 5.0)
        def parte(mas, navega):             # la segunda, `mas` millas más larga
            base = derrota._largo((a, b))
            h = (((base + mas) / 2) ** 2 - (base / 2) ** 2) ** .5 / 60
            return derrota.parte_otra(a, b, [("una", ()), ("otra", ((39.0 + h, 4.0),))], navega)
        self.assertEqual([parte(x, "cabotaje") for x in (0.5, 1.8)], [.5, .5])
        self.assertEqual(parte(4.5, "altura"), .5)
        self.assertLess(parte(4.5, "cabotaje"), .45)
        self.assertTrue(.19 < parte(9.2, "cabotaje") < .25)

    def viaje(self, **k):
        from datetime import datetime as D
        from deriva.travesia import Travesia
        a, b = hipotesis.situar("Ciutadella")[1:], hipotesis.situar("La Savina")[1:]
        return Travesia((a, a), ((b, b),), (D(2026, 12, 30, 8), D(2026, 12, 30, 8)), (5, 6), D(2026, 12, 31, 20), "gps", 0, navega="cabotaje", **k)

    def test_al_abrigo(self):
        from types import SimpleNamespace
        viento = lambda u, v: SimpleNamespace(en=lambda t, la, lo: (np.full(len(la), u), np.full(len(la), v)))
        t = self.viaje(abrigo=True)
        self.assertEqual(len(t.pasos), 2)
        norte = next(i for i, x in enumerate(t.pasos) if "norte de Mallorca" in x)
        def por_el_norte(u, v):
            t.abrigar(viento(u, v))
            return (1 - t.parte[0][0], t.parte[0][0])[norte]
        calma, tramontana, sur = por_el_norte(1, 1), por_el_norte(0, -27), por_el_norte(0, 27)
        self.assertLess(tramontana, calma)          # con norte duro, por el sur de Mallorca
        self.assertGreater(sur, tramontana)
        self.assertGreaterEqual(min(tramontana, 1 - tramontana), .2)
        t.abrigar(viento(0, -27)); self.assertIn("abrigo", t.texto())
        from deriva.caso import Serie
        t.abrigar(Serie.constante(0, 24)); self.assertIn("24 kt de media", t.texto())       # el viento del programa va en nudos
        h = t.salida[0].replace(tzinfo=timezone.utc)
        t.abrigar(Serie(((h, 0, 24), (h + timedelta(hours=2), 0, 24)))); self.assertIn("24 kt de media", t.texto())   # serie más corta que la ruta
        manual = self.viaje(); antes = manual.parte.copy(); manual.abrigar(viento(0, -27))
        self.assertTrue((manual.parte == antes).all())

    def test_de_puerto_a_puerto_sin_cruzar_tierra(self):
        from deriva import derrota, hipotesis
        for de, a in (("Maó", "Sóller"), ("Alcúdia", "Port d'Andratx"), ("Ciutadella", "Fornells"), ("La Savina", "Sant Antoni"), ("Cabrera", "Maó"), ("Portocolom", "La Savina")):
            p, q = (tuple(hipotesis.situar(x)[1:]) for x in (de, a))
            for navega in ("cabotaje", ""):
                for nombre, g in derrota.rutas(p, q, navega):
                    camino = (p, *g, q)
                    self.assertFalse([t for t in zip(camino, camino[1:]) if derrota.seco(*t)], (de, a, navega, nombre))

    def test_de_la_bocana_a_rumbo_directo(self):
        """Ni a la salida ni a la llegada se pasa de largo para volver."""
        rumbo = lambda p, q: np.degrees(np.arctan2((q[1] - p[1]) * np.cos(np.radians(p[0])), q[0] - p[0])) % 360
        a, b = (39.4167, 3.255), (39.8877, 4.2645)
        camino = (a, *derrota.giros(a, b, navega="cabotaje"), b)
        tramos = [(rumbo(p, q), derrota.millas(p, q)) for p, q in zip(camino, camino[1:])]
        self.assertLess(tramos[0][1], 1.6)                      # de Portocolom a la bocana
        self.assertGreater(tramos[1][1], 45)                    # y de ahí, de un tirón
        self.assertAlmostEqual(tramos[1][0], rumbo(camino[1], (39.80, 4.29)), delta=4)
        self.assertLess(derrota._largo(camino), 63)             # antes, 64: rodeaba la entrada de Maó
        largos = [x for x in tramos if x[1] > 1]
        self.assertTrue(all(abs((y - x + 180) % 360 - 180) < 75 for (x, _), (y, _) in zip(largos[1:], largos[2:])), tramos)

    def test_ni_islotes_ni_quiebros(self):
        """Ninguna derrota pisa tierra, islotes incluidos, ni pasa arrimada, ni vira sin que haga falta."""
        from deriva import navegacion
        for de, a in (("Port d'Andratx", "Port de Sóller"), ("La Savina", "Ciutadella"), ("Santa Eulària", "Colònia de Sant Jordi"), ("Cabrera", "Palma")):
            p, q = (tuple(hipotesis.situar(x)[1:]) for x in (de, a))
            for navega in ("cabotaje", "altura"):
                for nombre, g in derrota.rutas(p, q, navega):
                    # En el Freu Gran no hay una milla a cada banda para un buque: por el centro, poco menos de media.
                    mal = [m for m in navegacion.revisar((p, *g, q), navega) if not (navega == "altura" and m[0] == "resguardo" and derrota.millas(m[1], (38.807, 1.418)) < .5)]
                    self.assertEqual(mal, [], (de, a, navega, nombre))

    def test_navegacion_ve_lo_que_esta_mal(self):
        from types import SimpleNamespace
        from deriva import navegacion
        a, b = (39.30, 3.30), (39.75, 3.70)
        que = lambda c: [x for x, _ in navegacion.revisar(c, "cabotaje")]
        self.assertEqual(que((a, b)), [])
        self.assertEqual(que((a, (39.50, 3.60), b)), ["quiebro"])
        self.assertEqual(navegacion.corregir((a, (39.50, 3.60), b), "cabotaje"), [a, b])
        self.assertIn("tierra", que((a, (39.60, 2.50))))                                     # por encima de Mallorca
        self.assertIn("tierra", que(((38.60, 1.20), (38.70, 1.90))))                         # Formentera
        self.assertIn("resguardo", que(((39.20, 2.80), (39.2646, 3.053), (39.20, 3.40))))     # raspando el cabo de ses Salines
        viaje = lambda giros: SimpleNamespace(origen=(a, a), destino=(((39.60, 2.30),) * 2,), giros=[[giros]], otras=[[None]])
        self.assertEqual(len(navegacion.avisos(viaje(()))), 1)
        self.assertEqual(navegacion.avisos(viaje(((39.10, 3.0), (39.30, 2.30)))), [])

    def test_quitar_una(self):
        t = self.viaje()
        sola = self.viaje(sin=(t.pasos[0],))
        self.assertEqual((sola.pasos, sola.otras), ([], [[None]]))
        self.assertEqual(sola.giros[0][0], t.otras[0][0])


class Sueltos(unittest.TestCase):
    def test_objetos(self):
        from deriva.objetos import NOMBRES, grupos, propiedades, tabla
        self.assertEqual(set(NOMBRES.values()), set(tabla()))               # toda la tabla, y en español
        self.assertEqual(sorted(n for _, x in grupos() for n in x), sorted(NOMBRES))
        self.assertTrue(all(propiedades(n) for n in NOMBRES) and propiedades("contenedor"))
        for que, objetos in (("contenedor de 40 pies", ["contenedor de 40 pies"]), ("contenedor de veinte pies", ["contenedor de 20 pies"]), ("contenedor", ["contenedor de 40 pies", "contenedor de 20 pies"]), ("pallet", ["palé"]), ("tronco", ["tronco"]),
                             ("vaca muerta", ["animal muerto"]), ("cuerpo de una vaca", ["animal muerto"]), ("un delfín", ["animal muerto"]), ("bombona de butano vacía", ["bombona o depósito de gas, vacío"]),
                             ("depósito de gas", ["bombona o depósito de gas, lleno", "bombona o depósito de gas, vacío"]), ("bidón", ["bidón"])):
            d = lee(f"{que} a la deriva a 5 millas al sur de Cabrera a las 9")
            self.assertEqual([(h["titulo"], h["campos"]["hacia_atras"], h["campos"]["objetos"]) for h in d["hipotesis"]], [("Hacia dónde va", False, objetos), ("De dónde viene", True, objetos)], que)
            self.assertEqual((d["preguntas"], d["contexto"]), ([], []))
        self.assertEqual(lee("un pesquero avisa de un contenedor de 20 pies a 5 millas al sur de Cabrera a las 9, ¿de dónde viene?")["hipotesis"][0]["titulo"], "De dónde viene")

    def test_primero_la_gente(self):
        for t, o in (("velero choca con un contenedor a 5 millas al sur de Cabrera a las 9 y se hunde", "persona"), ("hombre al agua desde un portacontenedores a 5 millas al sur de Cabrera a las 9", "persona"), ("cuerpo flotando a 5 millas al sur de Cabrera a las 9", "persona fallecida")):
            self.assertEqual(lee(t)["hipotesis"][0]["campos"]["objetos"][0], o, t)
        self.assertEqual(viaje("velero sale del Toro ayer a las 9 hacia Cabrera")["destino"], ["Cabrera"])


if __name__ == "__main__":
    unittest.main()
