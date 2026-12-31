import unittest
from datetime import datetime, timedelta
from unittest import mock

import numpy as np
import requests

from deriva import datos, oleaje

AHORA = datetime(2026, 12, 31, 8)
H = timedelta(hours=1)


def fichero(altura=lambda t: 100, falta=(), caido=False):
    """Un servidor SAPO de mentira: apunta lo que se le pide y da centímetros según la hora."""
    pedidos = []

    def opendap(url, pedido):
        expresion, forma, _ = pedido
        copia = url.startswith(oleaje.SAPO_COPIA_RAIZ)
        if caido and not copia:
            pedidos.append("caido")
            raise requests.ConnectionError()
        pasada = datetime.strptime(url.split("-B")[1][:10], "%Y%m%d%H") if copia else datetime.strptime(url[-17:-3], "%Y%m%d%H%M%S")
        if pasada in falta or copia and not caido:
            raise OSError("404")
        inicio = pasada + H if copia else pasada - 12 * H
        if expresion.startswith("time"):
            return [np.array([(inicio + k * H - oleaje.SAPO_EPOCA) / H for k in range(forma[0])])]
        pedidos.append((pasada, expresion, forma))
        a = int(expresion.split("[")[1].split(":")[0])
        z = np.array([altura(inicio + (a + k) * H) for k in range(forma[0])], float)[:, None, None] * np.ones(forma)
        z[:, 0, 0] = -9999
        return [z]
    return pedidos, opendap


class Sapo(unittest.TestCase):
    def setUp(self):
        datos._memoria.clear()
        self.addCleanup(datos._memoria.clear)

    def bajar(self, t0, t1, lat=38.75, lon=1.0, boyas=(), **mas):
        self.pedidos, opendap = fichero(**mas)
        with mock.patch.object(datos, "_opendap", opendap), mock.patch.object(oleaje, "_ahora", lambda: AHORA), \
                mock.patch.object(oleaje, "_boyas_leer", lambda _: list(boyas)), mock.patch.object(oleaje, "_mfwam", lambda *_: "respaldo") as _:
            return oleaje._sapo(t0, t1, lat, lon) if not boyas else oleaje.bajar(t0, t1, lat, lon)

    def test_cada_hora_en_su_sitio(self):
        # El fichero empieza 12 h antes de la pasada: tomar la primera hora como la de la pasada desplazaría todo medio día.
        c = self.bajar(AHORA, AHORA + 4 * H, altura=lambda t: 100 + t.hour)
        self.assertEqual(c.pasada, datetime(2026, 12, 31))
        o = oleaje.Oleaje(c, 38.75, 1.0)
        self.assertAlmostEqual(o.en(AHORA + 2 * H), 1.10)
        self.assertAlmostEqual(o.media(AHORA, AHORA + 4 * H), 1.10)
        self.assertIsNone(o.media(AHORA, AHORA + 9 * H))

    def test_no_dice_donde_es_el_caso(self):
        cortes = []
        for lat, lon in ((39.1, 2.1), (39.9, 2.9)):
            datos._memoria.clear()
            self.bajar(AHORA, AHORA + 4 * H, lat, lon)
            cortes += [e for _, e, _ in self.pedidos]
        self.assertEqual(len(set(cortes)), 1)

    def test_si_falta_una_pasada_usa_la_anterior(self):
        c = self.bajar(AHORA, AHORA + 4 * H, falta={datetime(2026, 12, 31)})
        self.assertEqual(c.pasada, datetime(2026, 12, 30, 12))

    def test_si_socib_no_responde_la_copia_de_puertos(self):
        c = self.bajar(AHORA, AHORA + 4 * H, caido=True, altura=lambda t: 100 + t.hour)
        self.assertEqual((c.nombre, c.pasada, self.pedidos.count("caido")), (oleaje.SAPO_COPIA, datetime(2026, 12, 31), 1))
        self.assertAlmostEqual(oleaje.Oleaje(c, 38.75, 1.0).en(AHORA + 2 * H), 1.10)
        # Su fichero no trae las horas de antes de la pasada: hay que ir a la anterior.
        self.assertEqual(self.bajar(AHORA - 10 * H, AHORA, caido=True).pasada, datetime(2026, 12, 30, 12))

    def test_lo_pasado_sale_de_una_pasada_que_lo_cubre(self):
        c = self.bajar(AHORA - 48 * H, AHORA - 44 * H)
        self.assertEqual(c.pasada, datetime(2026, 12, 29, 12))
        self.assertTrue(c.cubre(AHORA - 48 * H))

    def test_lejos_o_mas_alla_no_llega(self):
        self.assertIsNone(self.bajar(AHORA + 80 * H, AHORA + 84 * H))
        self.assertIsNone(self.bajar(AHORA, AHORA + 4 * H, 36, -3))

    def test_contrasta_con_la_boya_proxima(self):
        boyas = [("Canal de Ibiza", 38.81, 0.81, AHORA - H, 1.9), ("Bahía de Palma", 39.5, 2.7, AHORA - H, 1.1)]
        o = self.bajar(AHORA, AHORA + 4 * H, boyas=boyas)
        self.assertEqual((o.medida.boya, o.medida.altura_m), ("Canal de Ibiza", 1.9))
        self.assertAlmostEqual(o.medida.modelo_m, 1.0)
        self.assertIsNone(self.bajar(AHORA, AHORA + 4 * H, 40.0, 1.5, boyas=boyas).medida)  # a más de 30 mn


class Medsea(unittest.TestCase):
    LATS, LONS = np.linspace(36, 44, 193), np.linspace(-1, 7, 193)
    T = datetime(2026, 12, 29)

    def bajar(self, t0, t1, lat=36.8, lon=2.2, falta=()):
        """Milímetros: 1.000 más las horas desde T; tierra al norte de 40 N."""
        s = (self.T - datetime(1970, 1, 1)) / timedelta(seconds=1) + 3600 * np.arange(200)
        self.pedidos = []

        def trozo(url, forma, tipo):
            self.pedidos.append(url.split("/")[-1])
            k = int(self.pedidos[-1].split(".")[0])
            if k in falta:
                return None
            z = np.ones(forma) * (1000 + 2 * k + np.arange(2))[:, None, None]
            z[:, 97:] = -32767
            return z.astype(tipo)
        versiones = [(self.T, self.T + 199 * H, datetime(2026, 12, 31), {"timeChunked": "x"})]
        with mock.patch.object(datos, "_versiones", lambda *_: versiones), mock.patch.dict(datos._memoria, clear=True), \
                mock.patch.object(oleaje, "_medsea_abrir", lambda u: ({"chunks": [2, 193, 193], "dtype": "<i2"}, 0.001, s, self.LATS, self.LONS)), \
                mock.patch.object(datos, "_zarr_trozo", trozo):
            return oleaje._medsea(t0, t1, lat, lon)

    def test_cada_hora_en_su_sitio(self):
        c = self.bajar(self.T + 5 * H, self.T + 10.5 * H)
        self.assertEqual((c.tiempos[0], c.tiempos[-1]), (self.T + 5 * H, self.T + 11 * H))
        self.assertAlmostEqual(oleaje.Oleaje(c, 36.8, 2.2).en(self.T + 7.5 * H), 1.0075, places=4)
        self.assertEqual(sorted(self.pedidos), sorted(f"{k}.0.0" for k in range(2, 6)))
        self.assertTrue(np.isfinite(self.bajar(self.T, self.T + 2 * H, 39.9).u).all())  # la tierra toma el mar próximo

    def test_lo_que_no_cubre(self):
        self.assertIsNone(self.bajar(self.T - H, self.T + H))
        self.assertIsNone(self.bajar(self.T, self.T + 300 * H))
        self.assertIsNone(self.bajar(self.T, self.T + H, 30, -20))
        with self.assertRaises(OSError):
            self.bajar(self.T, self.T + 5 * H, falta={1})


class Orden(unittest.TestCase):
    def test_sapo_copernicus_y_mfwam(self):
        campo = datos.Campo("x", AHORA, (AHORA, AHORA + 9 * H), np.array([30., 40]), np.array([0., 9]), np.ones((2, 2, 2)), np.zeros((2, 2, 2)))
        def cae(*_):
            raise OSError()
        for sapo, medsea, espera in ((campo, cae, "sapo"), (None, campo, "medsea"), (cae, cae, "mfwam")):
            usado = []
            def pon(n, r):
                return lambda *a: usado.append(n) or (r(*a) if callable(r) else r)
            with mock.patch.object(oleaje, "_sapo", pon("sapo", sapo)), mock.patch.object(oleaje, "_medsea", pon("medsea", medsea)), \
                    mock.patch.object(oleaje, "_mfwam", pon("mfwam", campo)), mock.patch.object(oleaje, "_ahora", lambda: AHORA):
                self.assertIsNotNone(oleaje.bajar(AHORA, AHORA + H, 36.8, 2.2))
            self.assertEqual(usado[-1], espera)


class Tramos(unittest.TestCase):
    def test_varias_unidades_una_descarga(self):
        pedidos = []
        with mock.patch.object(oleaje, "bajar", lambda *a: pedidos.append(a)):
            auto = oleaje.Automatico(39, 2)
            self.assertIsNone(auto(AHORA + 2 * H, AHORA + 6 * H))
            auto(AHORA + 2.5 * H, AHORA + 6.5 * H)
            self.assertIsNone(auto.usado)
        self.assertEqual(pedidos, [(datetime(2026, 12, 31, 9), datetime(2026, 12, 31, 15), 39, 2)])


if __name__ == "__main__":
    unittest.main()
