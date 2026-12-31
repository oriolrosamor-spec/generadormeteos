"""Leer AIS y cruzarlo con un cálculo hacia atrás."""
import json
import unittest
from datetime import datetime, timedelta

import numpy as np

from deriva import ais
from deriva.geo import a_geo

T0 = datetime(2026, 5, 3, 12)
S0 = (T0 - datetime(1970, 1, 1)).total_seconds()
H = np.arange(0, 49.0)


def nube(n=400):
    """Viene del oeste a un nudo, y se abre."""
    g = np.random.default_rng(0).standard_normal((2, n))
    x, y = -H[:, None] + g[0] * (0.3 + H[:, None] * 0.12), g[1] * (0.3 + H[:, None] * 0.12)
    return a_geo(x, y, 39.0, 2.0)


def recto(nombre, hace, x, y, kt=10, rumbo=0, dura=6):
    """Pasa por (x, y) hace `hace` horas."""
    h = np.arange(hace + dura / 2, max(hace - dura / 2, 0), -1 / 12)
    r, av = np.radians(rumbo), (hace - h) * kt
    la, lo = a_geo(x + av * np.sin(r), y + av * np.cos(r), 39.0, 2.0)
    return ais.Barco(nombre, nombre, "", S0 - h * 3600, la, lo)


class Cruce(unittest.TestCase):
    def test_gana_quien_pasa_por_el_sitio_a_la_hora(self):
        barcos = [recto("bien", 20, -20, 0), recto("sitio, a otra hora", 40, -20, 0), recto("hora, en otro sitio", 20, -20, 25, rumbo=90)]
        r = ais.cruzar(barcos, T0, H, *nube())
        self.assertEqual(r[0]["id"], "bien")
        self.assertAlmostEqual(r[0]["hace_h"], 20, delta=0.5)
        self.assertLess(r[0]["nivel"], 0.2)
        self.assertEqual([x["id"] for x in r], ["bien"])

    def test_la_ventana_de_tiempo_manda(self):
        b = [recto("a", 20, -20, 0), recto("b", 8, -8, 0)]
        self.assertEqual({x["id"] for x in ais.cruzar(b, T0, H, *nube())}, {"a", "b"})
        self.assertEqual([x["id"] for x in ais.cruzar(b, T0, H, *nube(), 14, 30)], ["a"])
        with self.assertRaises(ValueError):
            ais.cruzar(b, T0, H, *nube(), 30, 14)

    def test_no_se_inventa_por_donde_fue_sin_senal(self):
        b = recto("x", 20, -20, 0, kt=4, dura=16)
        k = np.abs((S0 - b.t) / 3600 - 20) > 2
        hueco = ais.Barco("x", "", "", b.t[k], b.lat[k], b.lon[k])
        entero, = ais.cruzar([b], T0, H, *nube())
        r = ais.cruzar([hueco], T0, H, *nube())
        self.assertTrue(not r or r[0]["suma"] < entero["suma"] / 2)
        cerca = recto("y", 20, -20, 0, kt=0.3, dura=16)
        k = np.abs((S0 - cerca.t) / 3600 - 20) > 2
        r, = ais.cruzar([ais.Barco("y", "", "", cerca.t[k], cerca.lat[k], cerca.lon[k])], T0, H, *nube())
        self.assertEqual(len(r["huecos"]), 1)
        self.assertAlmostEqual(r["huecos"][0][0], 22, delta=0.3)
        self.assertTrue(r["parado"])

    def test_los_inventados_lo_parecen(self):
        b = ais.inventados(T0, H, *nube())
        self.assertTrue(all(x.nombre.startswith("INVENTADO") for x in b))
        self.assertIn("INV001", [x["id"] for x in ais.cruzar(b, T0, H, *nube())][:5])


class Lectura(unittest.TestCase):
    def test_csv_de_varias_formas(self):
        casos = {
            "MMSI,BaseDateTime,LAT,LON,VesselName,VesselType\n224000001,2026-05-03T10:00:00,39.1,2.1,UNO,70\n224000001,2026-05-03T10:10:00,39.2,2.1,UNO,70\n": "utc",
            "mmsi;fecha;latitud;longitud;nombre;tipo\n224000001;03/05/2026 12:00;39,1;2,1;UNO;70\n224000001;03/05/2026 12:10;39,2;2,1;UNO;70\n": "local",
            "MMSI;Fecha;Hora;Lat;Lon;Name;Type\n224000001;13/05/2026;10:00;39,1;2,1;UNO;70\n224000001;13/05/2026;10:10;39,2;2,1;UNO;70\n": "utc",
            "mmsi,timestamp,lat,lon,name,type\n224000001,1777802400,39.1,2.1,UNO,70\n224000001,1777803000,39.2,2.1,UNO,70\n": "utc"}
        for texto, zona in casos.items():
            (b,), _, total = ais.leer(texto.encode(), zona)
            self.assertEqual((b.id, b.nombre, b.tipo, total, list(b.lat)), ("224000001", "UNO", "Carga", 1, [39.1, 39.2]))
            self.assertEqual((datetime(1970, 1, 1) + timedelta(seconds=b.t[0])).strftime("%H:%M"), "10:00")

    def test_formato_de_ais_catcher(self):
        # El nombre llega en un mensaje aparte, sin posición.
        filas = [{"class": "AIS", "mmsi": 224000001, "rxtime": "20260503100000", "lat": 39.1, "lon": 2.1}, {"class": "AIS", "mmsi": 224000001, "rxtime": "20260503100500", "shipname": "UNO", "shiptype": 30},
                 {"class": "AIS", "mmsi": 224000001, "rxtime": "20260503101000", "lat": 39.2, "lon": 2.1}, {"class": "AIS", "mmsi": 2241010, "rxtime": "20260503101000", "lat": 39.2, "lon": 2.1}]
        (b,), _, _ = ais.leer("\n".join(map(json.dumps, filas)).encode(), "local")
        self.assertEqual((b.nombre, b.tipo, len(b.t)), ("UNO", "Pesquero", 2))
        self.assertEqual(b.t[0], (datetime(2026, 5, 3, 10) - datetime(1970, 1, 1)).total_seconds())

    def test_quita_saltos_y_lo_que_sobra(self):
        f = ["mmsi,time,lat,lon"] + [f"224000001,2026-05-03 {10 + i // 60:02d}:{i % 60:02d}:00Z,{39 + i / 600 + (3 if i == 30 else 0)},2.1" for i in range(120)] + ["224000002,2026-05-03 10:00:00Z,10,10"]
        b, _, total = ais.leer("\n".join(f).encode(), "utc", S0 - 86400, S0, (38, 41, 1, 3))
        self.assertEqual((len(b), total), (1, 2))
        self.assertLess(b[0].lat.max(), 40)
        self.assertLess(len(b[0].t), 30)

    def test_dice_lo_que_falta(self):
        for malo, dice in ((b"", "vac"), (b"!AIVDM,1,1,,A,x,0*00", "NMEA"), (b"a,b\n1,2\n", "identificador"), (b"hola", "CSV"), (b"mmsi,time,lat,lon\n224000001,nada,39,2\n", "ninguna")):
            with self.assertRaisesRegex(ValueError, dice):
                ais.leer(malo)
        with self.assertRaisesRegex(ValueError, "no coincide"):
            ais.leer(b"mmsi,time,lat,lon\n224000001,2020-01-01T00:00:00Z,39,2\n", "utc", S0 - 86400, S0)


if __name__ == "__main__":
    unittest.main()
