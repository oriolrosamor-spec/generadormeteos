"""Las maneras de decir una travesía: de un puerto a otro, siempre a distancia cero y sin preguntar lo que ya se ha dicho."""
import unittest
from datetime import datetime, timezone
from itertools import cycle, islice, product

import numpy as np

from deriva import derrota, dicho, hipotesis
from deriva.interpretar import interpretar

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


if __name__ == "__main__":
    unittest.main()
