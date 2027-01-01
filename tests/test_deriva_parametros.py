"""Qué elige GARBÍ y cómo marca lo puesto a mano. Sin red: el viento y la corriente van dados o simulados."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from deriva import Ajustes, Caso, Serie, parametros

HORA = datetime(2026, 12, 30, 8, tzinfo=timezone.utc)


def elegir(manual=None, texto="39 10.0 N 2 20.0 E", hace=1, combinar="auto", campos=None, separa=None, **caso):
    manual = manual or {}
    datos = {"viento": Serie.constante(270, 10), "corriente": Serie.constante(90, 0.5)} | caso
    c = Caso(39 + 10 / 60, 2 + 20 / 60, HORA, ajustes=Ajustes(**manual), **datos)
    with mock.patch.object(parametros, "bajar", return_value=campos or {}), mock.patch.object(parametros, "discrepancia", return_value=separa):
        c, _, _, fichas = parametros.recomendar(c, texto, set(manual), combinar, ahora=HORA + timedelta(hours=hace))
    return c, {f["clave"]: f for f in fichas}


class Eleccion(unittest.TestCase):
    def test_caso_reciente_usa_lo_habitual(self):
        c, f = elegir()
        self.assertEqual(c.ajustes, Ajustes(error_posicion_mn=0.1, costa_deslizante=False, horizontes_h=(3, 12, 18, 30, 54)))
        self.assertEqual({x["luz"] for x in f.values()}, {"buena"})
        self.assertFalse(any(x["a_mano"] for x in f.values()))

    def test_caso_de_hace_horas_cuenta_desde_ahora(self):
        self.assertEqual(elegir(hace=19.4)[0].ajustes.horizontes_h, (22, 30, 36, 48, 72))
        for hace in (-2, 400):
            self.assertEqual(elegir(hace=hace)[0].ajustes.horizontes_h, Ajustes().horizontes_h)
        self.assertEqual(elegir({"hacia_atras": True}, hace=19)[0].ajustes.horizontes_h, Ajustes().horizontes_h)

    def test_derrota(self):
        c, _ = elegir(hora_hasta=HORA + timedelta(hours=5), lat_hasta=39.5, lon_hasta=2.4, hace=6)
        self.assertEqual((c.ajustes.metodos, c.ajustes.particulas), (("montecarlo",), 5000))

    def test_redondeo_de_la_posicion(self):
        for texto, mn in (("39 10 N 2 20 E", 0.5), ("39 10.0 N 2 20.0 E", 0.05), ("39°10'N 002°20'E", 0.5), ("39 N 2 E", 30), ("39.17,2.33", 0.3),
                          ("39,17 2,33", 0.3), ("39 10 30 N 2 20 10 E", 0)):
            self.assertAlmostEqual(parametros.redondeo_mn(texto), mn, msg=texto)
        self.assertEqual(elegir(texto="39 10 N 2 20 E")[0].ajustes.error_posicion_mn, 0.5)
        self.assertEqual(elegir({"navegacion": "radar"}, texto="39 10 N 2 20 E")[0].ajustes.error_posicion_mn, 1)

    def test_lo_manual_manda_y_se_marca(self):
        c, f = elegir({"particulas": 500, "error_viento_kt": 5.0, "num_busqueda": 1, "formula_error": "sarmap"})
        self.assertEqual((c.ajustes.particulas, c.ajustes.error_viento_kt, c.ajustes.formula_error), (500, 5, "sarmap"))
        self.assertEqual([f[k]["luz"] for k in ("particulas", "error_viento_kt", "num_busqueda", "formula_error")], ["mala", "regular", "buena", "mala"])
        self.assertEqual(f["particulas"]["recomendado"], "5000")
        self.assertTrue(f["formula_error"]["principal"])

    def test_vientos_distintos_se_combinan(self):
        campos = {"viento": {"arome": object(), "ecmwf": object()}, "corriente": {}}
        for separa, mejor in ((2.0, "corriente"), (6.0, "todo")):
            with mock.patch.object(parametros, "preparar", side_effect=lambda c, u, *_: (c, [], u)) as p:
                _, f = elegir(campos=campos, separa=separa)
            self.assertEqual(p.call_args[0][1], mejor)
            self.assertEqual(f["combinar"]["luz"], "buena")
            with mock.patch.object(parametros, "preparar", side_effect=lambda c, u, *_: (c, [], u)) as p:
                _, f = elegir(campos=campos, separa=separa, combinar="nada")
            self.assertEqual((p.call_args[0][1], f["combinar"]["luz"]), ("nada", "regular"))

    def test_patera_avisa(self):
        self.assertEqual(elegir(objetos=("patera",))[1]["abatimientos"]["luz"], "regular")


if __name__ == "__main__":
    unittest.main()
