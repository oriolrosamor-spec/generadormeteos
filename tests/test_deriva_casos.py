"""Casos inventados, sitios y derrotas: lo que entiende `interpretar.py` y, sobre todo, que no se equivoque callado."""
import unittest
from datetime import datetime, timedelta, timezone

from deriva import derrota, tablas, toponimia
from deriva.hipotesis import eslora, llano, situar
from deriva.interpretar import interpretar
from deriva.objetos import NOMBRES, SIN_MEDIDA, propiedades, se_ve
from deriva.travesia import Travesia
from deriva.validacion.casos import AHORA, medir
from deriva.validacion.casos_ciegos import FAMILIAS, SEGUNDA


def primera(t):
    return interpretar(t, AHORA)["hipotesis"][0]["campos"]


class Casos(unittest.TestCase):
    def test_no_se_equivoca_callado(self):
        for familias, minimo in ((None, .98), (FAMILIAS, .95), (SEGUNDA, .95)):
            por, _, raros = medir(250, 99, familias)
            mal = [(t, x) for _, t, x, _ in raros if False in x.values()]
            self.assertLessEqual(len(mal), 1, mal)
            self.assertGreaterEqual(sum(b for _, b, _ in por.values()) / 250, minimo, raros[:5])

    def test_dias(self):
        for t, dia in (("el día 17", 17), ("el 17 de agosto", 17), ("el lunes", 17), ("anteayer", 18)):
            self.assertEqual(primera(f"Velero salió de Marsella {t} a las 10, iba para Palma")["travesia"]["salida"], [f"2026-08-{dia}T08:00"], t)
        self.assertEqual(interpretar("Lancha 3 millas al sur de Cabrera, no contesta por el 16", AHORA)["hipotesis"][0]["campos"].get("hora"), None)      # el canal, no el día

    def test_del_buque(self):
        c = primera("Pasajero desaparecido del ferry Barcelona-Palma, salió a las 9, visto por última vez a las 11, lo echan en falta a las 15")
        v = c["travesia"]
        self.assertEqual((v["visto"], v["falta"], v["gobierno"], c["objetos"]), ("2026-08-20T09:00", "2026-08-20T13:00", "gps", ["persona"]))

    def test_solo_a_bordo(self):
        d = interpretar("Velero de 8 m de eslora, una persona mayor sola, salió de Sète ayer por la mañana hacia Maó", AHORA)
        self.assertEqual([h["campos"]["objetos"][0] for h in d["hipotesis"]], ["velero", "persona", "balsa con lastre"])
        self.assertEqual((d["fase"]["fase"], d["hipotesis"][0]["campos"]["eslora"]), ("Alerta", "8"))
        self.assertIn("La Garde", d["fase"]["primero"][0])

    def test_playa_supuesta_se_dice(self):
        d = interpretar("dos niños en una colchoneta salieron de cala agulla a las 18:10 y no han vuelto", AHORA)["hipotesis"][0]
        self.assertIn("supuesta", dict((a, c) for a, _, c in d["entendido"])["LKP"])


class Sitios(unittest.TestCase):
    def test_sin_irse_fuera(self):
        self.assertRaisesRegex(ValueError, "varios", situar, "cap Blanc")                # hay uno en Túnez, pero aquí se piensa en los de Baleares
        self.assertGreater(situar("Génova")[1], 44)
        self.assertLess(situar("Oliva")[2], 0.1)

    def test_costas(self):
        self.assertEqual(toponimia.region("el med francés")["nombre"], "Mediterráneo francés")
        self.assertEqual(len(toponimia.region("Puertos de Menorca")["destinos"]), 3)
        self.assertIsNone(toponimia.region("Sóller"))

    def test_por_mar(self):
        palma, gibraltar = (39.55, 2.63), (36.14, -5.36)
        self.assertTrue(derrota.giros(palma, gibraltar))
        self.assertGreater(derrota.largo(palma, gibraltar), derrota.millas(palma, gibraltar))
        self.assertFalse([g for g in derrota.giros((43.29, 5.33), (40.1, 4.1)) if derrota.millas(g, (43.29, 5.33)) > 1.5])      # fuera del puerto, derecho

    def test_visto(self):
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        t = lambda **k: Travesia(((39.5, 2.6), (39.5, 2.6)), (((41.3, 2.2), (41.3, 2.2)),), (t0, t0), (20, 20), t0 + timedelta(hours=4), "gps", **k)
        self.assertEqual(t(visto=t0 + timedelta(hours=1)).visto, t0 + timedelta(hours=1))


class SeVe(unittest.TestCase):
    def test_objetos(self):
        for o in NOMBRES:
            self.assertTrue(propiedades(o), o)
        self.assertTrue(set(SIN_MEDIDA) <= set(NOMBRES))
        self.assertEqual((se_ve("velero", 7)["aerea"], se_ve("velero", 13)["aerea"], se_ve("boya de deriva")), ("vela5", "vela12", None))
        self.assertEqual([eslora(llano(t)) for t in ("7m eslora", "eslora de 12,5 m", "velero de 9 metros", "a 300 metros de Palma", "lancha a 30 metros al sur")], [7, 12.5, 9, None, None])

    @unittest.skipUnless(tablas.leer(), "sin las tablas del apéndice N")
    def test_filas(self):
        d = tablas.leer()
        for o in NOMBRES:
            for e in (None, 3, 7, 11, 18, 40, 120):
                if v := se_ve(o, e):
                    self.assertTrue(v["aerea"] in d["avion"]["300"] and v["buque"] in d["buque"] and v["velocidad"] in d["velocidad"]["avion"], (o, e, v))


if __name__ == "__main__":
    unittest.main()
