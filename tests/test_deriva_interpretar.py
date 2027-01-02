"""De la hipótesis contada a una o varias, sin IA. Frases inventadas. python -m unittest tests.test_deriva_interpretar"""
import unittest
from datetime import datetime, timezone

from deriva.geo import leer_posicion
from deriva.hipotesis import buscar_lugar, leer, llano, normalizar
from deriva.interpretar import interpretar
from deriva.unidades import distancia

AHORA = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)      # 21:00 local


def lee(*t):
    return interpretar(list(t), AHORA)


def primera(*t):
    return lee(*t)["hipotesis"][0]["campos"]


class Maneras(unittest.TestCase):
    def test_horas(self):
        for t, sale in (("a las 1830 local", "17:30"), ("a las 1830", "17:30"), ("visto 1830 utc", "18:30"), ("a las cinco y media de la tarde", "16:30"), ("a las 6 menos cuarto de la tarde", "16:45"),
                        ("desde mediodia", "11:00"), ("a medianoche", "23:00"), ("a las 1805", "17:05")):
            self.assertEqual(leer("persona al agua " + t, AHORA)["campos"].get("hora", "")[11:], sale, t)
        self.assertEqual(normalizar(llano("39 10.0 N 002 20.0 E a 12 millas, 1500 m")), "39 10.0 n 002 20.0 e a 12 millas, 1500 m")

    def test_demora_y_distancia(self):
        cabo = buscar_lugar("cabo de Formentor")[1:]
        for t in ("3' al 120 del cabo de Formentor", "demora 120, 3 millas del cabo de Formentor", "en demora 120 distancia 3 millas de cabo de Formentor", "3 millas demora 120 de cabo de Formentor"):
            p = leer_posicion(primera("MOB " + t + ", hace 15 min")["posicion"])
            self.assertAlmostEqual(distancia([cabo, p]), 3, delta=0.1, msg=t)
            self.assertTrue(p[0] < cabo[0] and p[1] > cabo[1], t)


class Tipos(unittest.TestCase):
    def test_salio_y_no_llego(self):
        t = primera("Patera salió de Dellys anoche con rumbo a Mallorca, 15 personas")["travesia"]
        self.assertEqual(t, {"origen": ["Dellys"], "destino": ["Mallorca"], "salida": ["2026-12-30T19:00", "2026-12-31T05:00"], "nudos": []})
        for frase in ("Yate salió de Palma a las 10 hacia Ibiza y no ha llegado, a unos 12 nudos, viento de 20 nudos", "Yate que iba de Palma a Ibiza a 12 nudos, zarpó a las 10. Lo esperaban a las 15"):
            c = primera(frase)
            self.assertNotIn("posicion", c)
            self.assertEqual((c["travesia"]["origen"], c["travesia"]["destino"][0][:15], c["travesia"]["salida"], c["travesia"]["nudos"]), (["Palma"], "Puerto de Ibiza", ["2026-12-31T09:00"], ["12"]), frase)
        d = lee("Velero salió de Sóller hacia Menorca ayer a las 8")
        self.assertEqual((d["preguntas"], d["hipotesis"][0]["campos"]["travesia"]["destino"]), ([], ["Puertos de Menorca"]))     # no se sabe a cuál: entre todos
        self.assertIn("qué puerto o cala de Menorca", " ".join(lee("Velero salió de Menorca hacia Sóller ayer a las 8")["preguntas"]))
        c = primera("Velero salió de Sóller hacia Menorca ayer a las 8", "a Ciutadella")
        self.assertEqual((c["travesia"]["origen"], c["travesia"]["destino"]), (["Sóller"], ["Ciutadella"]))
        d = lee("Kayakista salió esta mañana de Cala Agulla y no ha vuelto", "hacia Cala Ratjada")
        self.assertEqual(d["hipotesis"][0]["campos"]["travesia"]["destino"], ["Cala Ratjada"])
        self.assertFalse(d["preguntas"])

    def test_con_ultima_posicion_no_es_travesia(self):
        c = primera("Velero de Palma a Ibiza, última posición 39 10.0 N 2 20.0 E a las 17:30")
        self.assertNotIn("travesia", c)
        self.assertEqual(c["hora"], "2026-12-31T16:30")

    def test_del_ferry(self):
        d = lee("Hombre al agua desde el ferry entre Palma e Ibiza, lo echan en falta a las 20")
        self.assertEqual(d["hipotesis"][0]["campos"]["objetos"], ["persona"])
        self.assertEqual(d["hipotesis"][0]["campos"]["travesia"]["salida"], [])       # a esa hora no salió
        self.assertIn("a qué hora salió", " ".join(d["preguntas"]))
        d = lee("Hombre al agua, 3 millas al sur de Portocolom, lo echan en falta a las 20")
        self.assertNotIn("hora", d["hipotesis"][0]["campos"])
        self.assertIn("última vez", " ".join(d["preguntas"]))

    def test_radiobaliza(self):
        h, = lee("Radiobaliza en 39 20.0 N 3 40.0 E a las 15:12 UTC")["hipotesis"]
        self.assertEqual((h["campos"]["baliza"], h["campos"]["hora"]), ({"tipo": "EPIRB", "por": "gnss"}, "2026-12-31T15:12"))
        self.assertEqual(len(h["dudas"]), 2)
        self.assertEqual(primera("Alerta PLB por Doppler en 39 20.0 N 3 40.0 E a las 15:12 UTC")["baliza"], {"tipo": "PLB", "por": "doppler"})

    def test_backtrack_elegido_en_pantalla(self):
        atras = lambda t: interpretar([t], AHORA, atras=True)["hipotesis"][0]
        self.assertTrue(atras("Lancha vista en 39 15 N 3 10 E a las 12")["campos"]["hacia_atras"])
        self.assertFalse(any("FORWARD" in d for d in atras("Kayak encontrado vacío en 39 15 N 3 10 E a las 12")["dudas"]))
        h = atras("Velero de 8 m salió de Portocolom hacia Maó hoy a las 9 y no ha llegado")       # sin hallazgo no hay de dónde partir
        self.assertIn("travesia", h["campos"])
        self.assertIn("se calcula en FORWARD", " ".join(h["dudas"]))

    def test_hallado_hacia_atras(self):
        for t in ("Se ha encontrado un kayak vacío en 39 15 N 3 10 E a las 12", "Aparece una persona fallecida en 39 15 N 3 10 E a las 12"):
            self.assertTrue(primera(t)["hacia_atras"], t)
        self.assertFalse(primera("Kayakista visto en 39 15 N 3 10 E a las 12")["hacia_atras"])


class Supuestos(unittest.TestCase):
    def test_lo_que_cambia_la_busqueda(self):
        sitio = " 12 millas al SE de Cabrera a las 04:30"
        for t, sale in (("Pesquero hundiéndose" + sitio + ", tienen balsa", [["balsa con lastre"], ["persona", "persona con chaleco, consciente"], ["pesquero"]]),
                        ("Kayakista a la deriva" + sitio, [["kayak"], ["persona", "persona con chaleco, consciente"]]),
                        ("Lancha averiada a la deriva" + sitio, [["lancha"]]), ("Hombre al agua con chaleco" + sitio, [["persona con chaleco, consciente"]])):
            h = lee(t)["hipotesis"]
            self.assertEqual([x["campos"]["objetos"] for x in h], sale, t)
            self.assertEqual(len({x["campos"]["posicion"] for x in h}), 1)


class Conversacion(unittest.TestCase):
    def test_contestar(self):
        d = lee("Hombre al agua frente a Portocolom")
        self.assertEqual(len(d["preguntas"]), 2)
        d = lee("Hombre al agua frente a Portocolom", "3 millas al este", "las 17:30", "no llevaba chaleco")
        self.assertFalse(d["preguntas"])
        c = d["hipotesis"][0]["campos"]
        self.assertAlmostEqual(distancia([buscar_lugar("Portocolom")[1:], leer_posicion(c["posicion"])]), 3, delta=0.1)
        self.assertEqual((c["hora"], c["objetos"]), ("2026-12-31T16:30", ["persona"]))
        self.assertEqual(primera("Hombre al agua", "sí, con chaleco")["objetos"], ["persona con chaleco, consciente"])

    def test_lo_ultimo_manda(self):
        c = primera("Hombre al agua a las 17:30 en 39 10.0 N 2 20.0 E", "perdón, a las 16:00", "en 39 12.0 N 2 20.0 E")
        self.assertEqual((c["hora"], c["posicion"]), ("2026-12-31T15:00", "39°12.0'N 002°20.0'E"))

    def test_sin_inventar(self):
        d = lee("No sabemos nada")
        self.assertFalse(d["hipotesis"] and {"posicion", "hora", "objetos"} & set(d["hipotesis"][0]["campos"]))
        self.assertEqual(len(d["preguntas"]), 3)
        self.assertIn("teléfono", " ".join(lee("MOB en 39 10.0 N 2 20.0 E, llama el 600 000 000")["hipotesis"][0]["dudas"]))


if __name__ == "__main__":
    unittest.main()
