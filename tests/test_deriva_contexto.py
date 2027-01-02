"""Lo que se pregunta del caso, las rutas que rodean las islas y los nombres de la costa. Casos inventados. python -m unittest tests.test_deriva_contexto"""
import unittest
from datetime import datetime, timezone

import numpy as np

from deriva import derrota
from deriva.derrota import _tierra
from deriva.hipotesis import situar
from deriva.interpretar import interpretar

AHORA = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)
VELERO = "Velero de 11 m salió de Marsella hacia Ciutadella ayer a las 8, sin noticias"


def lee(*t):
    return interpretar(list(t), AHORA)


class Preguntas(unittest.TestCase):
    def test_se_pregunta_una_vez(self):
        self.assertEqual([q["clave"] for q in lee(VELERO)["contexto"]], ["baliza", "personas", "contacto"])
        d = lee(VELERO, "Radiobaliza: no se sabe", "Personas a bordo: no lo sé", "Último contacto: ni idea")
        self.assertEqual([q["clave"] for q in d["contexto"]], ["balsa", "ais", "motor"])
        self.assertIn("Radiobaliza: no se sabe", d["hipotesis"][0]["dudas"])

    def test_radiobaliza_callada_no_es_una_alerta(self):
        for t in ((VELERO + ". Llevaba radiobaliza y no se ha activado",), (VELERO, "Radiobaliza: sí, sin señal recibida"), (VELERO + ", sin señal de la radiobaliza",), (VELERO + ". No llevaba radiobaliza",)):
            d = lee(*t)
            self.assertNotIn("baliza", d["hipotesis"][0]["campos"], t)
            self.assertIn("travesia", d["hipotesis"][0]["campos"], t)
            self.assertNotIn("baliza", [q["clave"] for q in d["contexto"]], t)
        self.assertIn("sigue a flote", lee(VELERO, "Radiobaliza: sí, sin señal recibida")["hipotesis"][0]["porque"])
        self.assertIn("baliza", lee("Señal de radiobaliza EPIRB en 39 10.0 N 002 20.0 E a las 10")["hipotesis"][0]["campos"])

    def test_la_respuesta_cambia_los_supuestos(self):
        titulos = lambda *t: " ".join(h["titulo"] for h in lee(VELERO, *t)["hipotesis"])
        self.assertNotIn("balsa", titulos("Balsa: no"))
        self.assertIn("balsa", titulos("Balsa: no se sabe"))
        self.assertIn("a la deriva, con el velero", titulos())
        base = "Velero de 8 m con 3 personas salió de Portocolom hacia Maó hoy a las 9 y no ha llegado, "
        for t, hay in (("sin balsa y con VHF", 0), ("sin radiobaliza ni balsa", 0), ("no llevaba balsa", 0), ("con VHF", 1), ("con balsa y VHF", 1), ("no se sabe si llevaba balsa", 1)):
            self.assertEqual(["balsa" in h["titulo"] for h in lee(base + t)["hipotesis"]], [False, True][:1 + hay], t)
        self.assertNotIn("alsa", str(lee(base + "sin balsa y con VHF")["hipotesis"]))
        self.assertNotIn("si llevaba", lee(base + "con balsa y VHF")["hipotesis"][1]["porque"])
        self.assertIn("cayó al agua", titulos("Personas a bordo: 1"))
        self.assertNotIn("cayó al agua", titulos("Personas a bordo: 2"))
        self.assertEqual(lee(VELERO, "Último contacto: hoy a las 15")["hipotesis"][0]["campos"]["travesia"]["visto"], "2026-12-31T14:00")
        o = lambda r: lee("Persona al agua a 2 millas al sur de Cala Agulla hace 20 min", r)["hipotesis"][0]["campos"]["objetos"]
        self.assertTrue(any("chaleco" in x for x in o("Chaleco: sí, chaleco")))

    def test_donde_se_perdio(self):
        """Del estrecho a Menorca y a Ibiza: la búsqueda empieza en el último contacto, no en la salida."""
        from deriva.geo import leer_posicion
        v = "Velero de 11 m salió de Gibraltar hace 3 días a las 9 hacia "
        d = lee(v + "Mahón, último contacto ayer a las 18 al sur de Ibiza, sin noticias")
        t = d["hipotesis"][0]["campos"]["travesia"]
        self.assertEqual((t["salida"], t["destino"], len(t["origen"])), (["2026-12-30T17:00"], ["Maó"], 2))
        for p in map(leer_posicion, t["origen"]):
            self.assertTrue(37.9 < p[0] < 38.85 and 0.8 < p[1] < 2.3, p)
        self.assertTrue(any("al sur de Ibiza" in x for x in d["hipotesis"][0]["dudas"]))
        t = lee(v + "Mahón. Último contacto ayer a las 18, a 10 millas al sur de Ibiza")["hipotesis"][0]["campos"]["travesia"]
        la, lo = leer_posicion(t["origen"][0])
        self.assertTrue(38.4 < la < 38.6 and 1.3 < lo < 1.6, t["origen"])        # al sur de Formentera, no encima
        d = lee(v + "San Antonio, desapareció llegando a San Antonio")
        t = d["hipotesis"][0]["campos"]["travesia"]
        self.assertLess(derrota.millas(leer_posicion(t["origen"][1]), situar("San Antonio")[1:]), 6)
        self.assertTrue(any(x.startswith("Hora del último contacto") for x in d["hipotesis"][0]["dudas"]))
        self.assertEqual(lee(v + "San Antonio, sin noticias")["hipotesis"][0]["campos"]["travesia"]["salida"], ["2026-12-28T08:00"])

    def test_flujo_en_toda_la_ruta(self):
        """El viento y la corriente que se dibujan llegan a la salida, aunque sea en otra zona SAR."""
        from datetime import timedelta
        from types import SimpleNamespace
        from deriva.motor import alrededor
        t0 = datetime(2026, 12, 30, 6)
        ruta = SimpleNamespace(origen=((44.3, 8.9),), destino=(((39.3, 3.2),),), giros=(), otras=(), previa=((36.1, -5.3),))
        fijo = lambda t, la, lo: (np.ones(len(la)), np.ones(len(la)))
        campo = SimpleNamespace(en=fijo, dentro=lambda la, lo: np.ones(len(la), bool))
        caso = SimpleNamespace(centro=(41.8, 6.0), travesia=ruta, t0=t0, instante=lambda h: t0 + timedelta(hours=h), viento=campo, corriente=campo)
        r = alrededor(caso, [SimpleNamespace(horas=24, instante=t0 + timedelta(hours=24))])
        self.assertTrue(r["lats"][0] <= 35.1 and r["lats"][-1] >= 45 and r["lons"][0] <= -6.3 and r["lons"][-1] >= 9.9, (r["lats"][::99], r["lons"][::99]))

    def test_embarcaciones_solo_por_agua(self):
        """Lo que corta tierra, se rodea; si no se puede, esa traza no vale. Cabrera y su tierra firme, de prueba."""
        from deriva.despliegue import _por_agua
        from deriva.unidades import _libre
        corta = [(39.15, 2.20), (39.15, 3.60)]                       # por encima de Cabrera
        self.assertFalse(_libre(*corta))
        for pares in (True, False):
            r = _por_agua(corta, pares)
            self.assertTrue(r and all(_libre(a, b) for a, b in zip(r, r[1:])), r)
            self.assertEqual((r[0], r[-1]), (corta[0], corta[1]))
            self.assertTrue(len(r) % 2 == 0 or not pares)
        self.assertIsNone(_por_agua([(39.15, 2.20), (39.60, 2.95)], True))      # acaba en medio de Mallorca
        self.assertIsNone(_por_agua([(39.2, 2.6), (39.9, 2.9)], True))          # habría que rodear Mallorca entera

    def test_pantalla_sin_nombres_repetidos(self):
        """Los guiones comparten ámbito: un `const` repetido en dos deja la página a medias."""
        import re
        from pathlib import Path
        web, vistos = Path(derrota.__file__).parent / "web/estatico", {}
        for g in re.findall(r'<script src="([a-z_]+\.js)"', (web / "index.html").read_text()):
            for linea in (web / g).read_text().splitlines():
                if m := re.match(r"(?:const|let|class|(?:async )?function) ([\w$]+)", linea):
                    self.assertNotIn(m[1], vistos, f"{g} y {vistos.get(m[1])}")
                    vistos[m[1]] = g
        self.assertGreater(len(vistos), 100)

    def test_hace_mucho(self):
        for t, dias in (("hace un mes", 30), ("hace dos semanas", 15)):
            d = lee(f"Patera salió de Dellys {t} hacia Mallorca, 15 personas")
            self.assertEqual(d["preguntas"], [], t)
            self.assertIn(f"{dias} días", d["amplitud"].replace("31 días", "30 días"), t)
        self.assertIsNone(lee(VELERO)["amplitud"])

    def test_fecha_rara(self):
        """Más de 30 días: antes de calcular se pregunta si la fecha está bien, y se respeta lo que se conteste."""
        t = "Velero de 8 m con 3 personas salió de Portocolom hacia Maó el 1 de enero de 2025 a las 9 y no ha llegado"
        salida = lambda *d: lee(t, *d)["hipotesis"][0]["campos"]["travesia"]["salida"]
        d = lee(t)
        self.assertTrue(d["confirmar"])
        self.assertEqual([x["clave"] for x in d["contexto"]], ["fecha"])
        self.assertIn("1 de enero de 2025", d["contexto"][0]["texto"])
        self.assertEqual(d["contexto"][0]["opciones"], ["sí, de 2025", "no, de 2026"])
        d = lee(t, "Fecha: sí, de 2025")
        self.assertEqual((d["confirmar"], d["hipotesis"][0]["campos"]["travesia"]["salida"]), (False, ["2025-01-01T08:00"]))
        self.assertIn("días transcurridos", d["amplitud"])
        self.assertEqual(salida("Fecha: 30 de diciembre de 2026"), ["2026-12-30T08:00"])
        self.assertFalse(lee(t, "Fecha: 30 de diciembre de 2026")["confirmar"])
        self.assertFalse(lee(VELERO)["confirmar"])


class Rutas(unittest.TestCase):
    def test_rodea_las_islas(self):
        for a, b in (("Marsella", "Cala d'Or"), ("Barcelona", "Palma"), ("Argel", "Marsella"), ("Génova", "Cala d'Or"), ("Palma", "Gibraltar")):
            p, q = situar(a)[1:], situar(b)[1:]
            for nombre, giros in derrota.rutas(p, q):
                r = (p, *giros, q)
                for u, v in zip(r, r[1:]):
                    la, lo = (np.linspace(u[k], v[k], 500) for k in (0, 1))
                    lejos = np.array([min(derrota.millas((x, y), p), derrota.millas((x, y), q)) > 5 for x, y in zip(la, lo)])
                    self.assertFalse((_tierra(la, lo) & lejos).any(), (a, b, nombre))
        self.assertEqual([n for n, _ in derrota.rutas(situar("Génova")[1:], situar("Cala d'Or")[1:])], ["por el canal de Menorca", "por el este de Menorca"])


class Tablas(unittest.TestCase):
    def test_ninguna_sin_declarar(self):
        from pathlib import Path
        from deriva import manuales
        dichas = [t[1].split()[-1] for t in manuales.TABLAS if t[0] == manuales.IAMSAR]
        figuras = ["N-1", "N-2", "N-3", "N-13", "N-14"]
        self.assertEqual(sorted(dichas), sorted([f"N-{i}" for i in range(1, 13)] + figuras))
        for m, t, _, estado, donde, prueba in manuales.TABLAS:
            self.assertIn(estado, ("en uso", "en los datos", "consulta", "pendiente", "no aplica"))
            self.assertTrue(donde, t)
            if estado in ("en uso", "consulta"):
                self.assertIn(prueba[1], (Path(manuales.__file__).parent / (prueba[0] + ".py")).read_text(encoding="utf-8"), t)

    def test_consulta(self):
        from deriva import manuales, tablas
        hojas = manuales.consulta()
        self.assertEqual(len({h["clave"] for h in hojas}), len(hojas))
        for h in hojas:
            self.assertEqual({len(f) for f in h["valores"]}, {len(h["columnas"])}, h["clave"])
            self.assertEqual(len(h["valores"]), len(h["filas"]), h["clave"])
            self.assertFalse([f for f in h["filas"] if f in ("persona", "buque") or f[-1:].isdigit() and f.isalnum()], h["clave"])
        if tablas.leer():
            self.assertEqual({f"N-{i}" for i in range(1, 15)} - {h["tabla"].split()[-1] for h in hojas}, set())      # N-1 a N-3, los cuadros; las figuras son el abatimiento

    def test_chaleco_y_altura(self):
        from deriva.despliegue import Encargo, _wu
        from deriva import tablas
        from deriva.unidades import FLOTA
        from deriva.visibilidad import Cielo
        if not tablas.leer():
            self.skipTest("sin las tablas")
        from dataclasses import replace
        h = replace(next(u for u in FLOTA if u.tipo == "helicoptero"), altura_m=150)
        sin, con = (_wu(Encargo(h, chaleco=c), True, Cielo(10, "x"))[0] for c in (False, True))
        self.assertAlmostEqual(con, 4 * sin)
        alto = replace(h, altura_m=300)
        self.assertEqual(_wu(Encargo(alto, chaleco=True), True, Cielo(10, "x"))[0], _wu(Encargo(alto), True, Cielo(10, "x"))[0])


class Nombres(unittest.TestCase):
    def test_de_gibraltar_a_ventimiglia(self):
        """Pueblos, cabos y calas que no son puertos conocidos."""
        for n, p in {"Cap Camarat": (43.20, 6.68), "Porquerolles": (43.00, 6.20), "Ventimiglia": (43.79, 7.61), "Cap Sicié": (43.05, 5.85), "El Jebha": (35.21, -4.66),
                     "Cap Serrat": (37.23, 9.22), "Cap Bon": (37.08, 11.04)}.items():
            self.assertLess(derrota.millas(situar(n)[1:], p), 5, n)
