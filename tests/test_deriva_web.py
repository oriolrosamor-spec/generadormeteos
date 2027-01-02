"""Pantalla del motor de deriva. python -m unittest tests.test_deriva_web"""
import base64
import importlib.util
import io
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if any(importlib.util.find_spec(m) is None for m in ("opendrift", "fastapi", "httpx")):
    raise unittest.SkipTest("Faltan dependencias: pip install -r deriva/requirements.txt httpx")

import numpy as np
from fastapi.testclient import TestClient

from deriva import datos
from deriva.geo import leer_posicion
from deriva.web.servidor import app

CASO = {"posicion": "38 30 N 5 30 E", "hora": "2026-12-30T08:00Z", "objetos": ["persona"], "viento": [270, 20],
        "corriente": [90, 0.3]}


class Ajustes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.f = Path(d.name) / "GARBI" / "ajustes.json"
        p = mock.patch.dict("os.environ", {"GARBI_CARPETA": str(self.f.parent)})
        p.start()
        self.addCleanup(p.stop)
        self.c = TestClient(app)

    def test_otros_programas_no_se_nombran(self):
        """Ni en pantalla ni en los informes: como mucho, «otros métodos SAR»."""
        for f in (Path(__file__).resolve().parent.parent / "deriva").rglob("*"):
            if f.suffix in (".py", ".js", ".html", ".css", ".md"):
                self.assertNotIn("sar" + "map", f.read_text("utf-8").lower(), f)

    def test_el_lanzador_reconoce_al_servidor(self):
        """Si no lo reconoce, GARBI se queda en «Arrancando» y no abre el navegador."""
        import re
        from fastapi.testclient import TestClient
        from deriva.empaquetar import ARRANQUE
        from deriva.web.servidor import app
        ruta, = re.findall(r'url \+ "(/api/\w+)"', ARRANQUE)
        senal, = re.findall(r"return b'(.+?)' in r", ARRANQUE)
        self.assertIn(senal, TestClient(app, base_url="http://127.0.0.1:8600").get(ruta).text)

    def test_se_recuerdan_entre_sesiones(self):
        self.assertEqual(self.c.get("/api/ajustes").json(), {})
        flota = [{"nombre": "Helimer", "velocidad_kt": 140}]
        for clave, valor in (("deriva-unidades", flota), ("garbi-vista", {"opacidad": 35})):
            self.assertEqual(self.c.put("/api/ajustes", json={"clave": clave, "valor": valor}).status_code, 200)
        self.assertEqual(TestClient(app).get("/api/ajustes").json(), {"deriva-unidades": flota, "garbi-vista": {"opacidad": 35}})

    def test_solo_ajustes_y_sin_estropearse(self):
        self.assertEqual(self.c.put("/api/ajustes", json={"clave": "deriva-reportes", "valor": 1}).status_code, 422)
        self.assertEqual(self.c.put("/api/ajustes", json={"clave": "garbi-vista", "valor": "x" * 600_000}).status_code, 422)
        self.assertFalse(self.f.exists())
        self.f.parent.mkdir()
        self.f.write_text("{a medias")
        self.assertEqual(self.c.get("/api/ajustes").json(), {})

    def test_salir(self):
        with mock.patch("deriva.web.ajustes.threading.Timer") as t:
            self.assertEqual(self.c.post("/api/salir").status_code, 405)
            self.assertFalse(t.called)
            self.assertEqual(self.c.put("/api/salir").json(), {"cerrado": True})
            self.assertTrue(t.return_value.start.called)


class InformeDeMetricas(unittest.TestCase):
    def pedir(self, desde, hasta, apartados=("aprendizaje",)):
        return TestClient(app).put("/api/metricas", json={"desde": str(desde), "hasta": str(hasta), "apartados": list(apartados)})

    def test_fechas_y_apartados(self):
        from datetime import timedelta
        from deriva.web import metricas
        ayer = metricas._ayer()
        with mock.patch.object(metricas.subprocess, "Popen") as p:
            self.assertIn("ayer", self.pedir(ayer - timedelta(days=30), ayer + timedelta(days=1)).json()["error"])
            self.assertIn("Ahora son 5", self.pedir(ayer - timedelta(days=4), ayer).json()["error"])
            self.assertIn("121", self.pedir(ayer - timedelta(days=120), ayer).json()["error"])
            self.assertEqual(self.pedir(ayer - timedelta(days=30), ayer, ()).status_code, 422)
            self.assertEqual(self.pedir(ayer - timedelta(days=30), ayer, ("--otro",)).status_code, 422)
            self.assertFalse(p.called)
        self.assertEqual(TestClient(app).get("/api/metricas/pdf").status_code, 404)

    def test_control_de_calidad(self):
        from deriva.metricas import control
        z = np.full(40, 10 + 0j) + np.arange(40) * 0.1
        z[5], z[12], z[20:25], z[30], z[36] = np.nan, 60, 9 + 2j, 800, 70
        q, fallos = control.revisar(z, "viento")
        self.assertEqual([q[i] for i in (2, 4, 5, 6, 12)], [control.BUENO, control.CASI, control.FALTA, control.CASI, control.MALO])
        self.assertTrue((q[20:25] == control.MALO).all())
        self.assertEqual((q[30], fallos["intervalo global"], fallos["valor fijo"]), (control.MALO, 1, 5))
        self.assertTrue(np.isnan(control.limpiar(z, q)[[5, 12, 22, 30]]).all())
        self.assertEqual(sum(control.cuentas(q).values()), 40)


class Posicion(unittest.TestCase):
    def test_formatos(self):
        for texto in ("39 10.0 N 002 20.0 E", "39 10 2 20", "39°10,0'N 002°20,0'E", "N 39 10 E 2 20", "N39°10' E2°20'",
                      "39 10 00 N, 2 20 00 E", "39 10.0N / 2 20.0E", "39.1666667 2.3333333", "39,1666667 2,3333333",
                      "39.1666667, 2.3333333", "39.1666667,2.3333333"):
            lat, lon = leer_posicion(texto)
            self.assertAlmostEqual(lat, 39 + 1 / 6, places=5, msg=texto)
            self.assertAlmostEqual(lon, 2 + 1 / 3, places=5, msg=texto)
        self.assertEqual(leer_posicion("36 30 N 6 30 W"), (36.5, -6.5))

    def test_lo_dudoso_se_rechaza(self):
        for texto in ("", "39", "39 10 2", "2 20 E 39 10 N", "39,5,2,6", "95 0 2 0", "39 10 N 2 20", "Palma"):
            with self.assertRaises(ValueError, msg=texto):
                leer_posicion(texto)


class Servidor(unittest.TestCase):
    def setUp(self):
        self.web = TestClient(app)

    def test_paginas(self):
        for ruta in ("/", "/app.js", "/inicio.js", "/estilo.css", "/leaflet/leaflet.js", "/api/objetos"):
            self.assertEqual(self.web.get(ruta).status_code, 200, ruta)
        self.assertEqual(self.web.get("/", headers={"host": "otro.example"}).status_code, 400)

    def test_errores_legibles(self):
        for cambio, texto in (({"posicion": "Palma"}, "Posición"), ({"objetos": ["submarino"]}, "submarino"),
                              ({"objetos": []}, "objetos"), ({"hora": "ayer"}, "hora"),
                              ({"ajustes": {"particulas": 5}}, "particulas"), ({"ajustes": {"nada": 1}}, "nada"),
                              ({"ajustes": {"particulas": "x"}}, "ajuste")):
            r = self.web.post("/api/calcular", json={**CASO, **cambio})
            self.assertEqual(r.status_code, 422, cambio)
            self.assertIn(texto, r.json()["error"])

    def test_desplegar(self):
        flota = self.web.get("/api/unidades").json()["flota"]
        self.assertEqual(len(flota), 19)
        self.assertEqual([u["nombre"] for u in flota if not u["operativa"]], ["CN-235 (801 Escuadrón)", "SASEMAR 101 (CN-235)", "SASEMAR 102 (CN-235)", "SASEMAR 103 (CN-235)"])
        d = self.web.post("/api/calcular", json={**CASO, "posicion": "39 10 N 2 20 E", "ajustes": {"particulas": 300, "horizontes_h": [6]}}).json()
        h = d["horizontes"][0]
        plan = {"zona": h["zonas"][0], "unidades": flota[:1] + flota[3:4], "instante": h["instante"], "aviso": CASO["hora"], "viento_kt": 20,
                "objetos": d["objetos"], "relieve": h["relieve"], "caso": d["caso"]}
        partes = mock.patch("deriva.visibilidad._partes", lambda: ({}, {}))
        partes.start()
        self.addCleanup(partes.stop)
        with mock.patch("deriva.oleaje.bajar", lambda *_: None):
            r = self.web.post("/api/desplegar", json=plan)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["ola"], {"fuente": None, "faltan": True})
        con_ola = self.web.post("/api/desplegar", json={**plan, "ola_m": 2}).json()
        self.assertLess(con_ola["pos"], r.json()["pos"])
        self.assertEqual([(u["ola"], u["factores"][0]) for u in con_ola["unidades"]], [(2, 0.25)] * 2)
        self.assertEqual(self.web.post("/api/desplegar", json={**plan, "ola_m": -1}).status_code, 422)
        ve = self.web.post("/api/desplegar", json={**plan, "ola_m": 0, "visibilidad_mn": 2}).json()["unidades"][0]
        self.assertEqual((ve["visibilidad"]["mn"], ve["visibilidad"]["fuente"]), (2, "puesta a mano"))
        self.assertEqual(self.web.post("/api/desplegar", json={**plan, "visibilidad_mn": 0}).status_code, 422)
        self.assertTrue(0 < r.json()["pos"] < r.json()["poc"] <= 1)
        self.assertIn("SRU Track Vertices", r.json()["srutxt"])
        self.assertIsNone(flota[0]["altura_m"])                # las aeronaves, a la que convenga
        self.assertEqual(r.json()["unidades"][0]["altura_m"], 150)
        mano = self.web.post("/api/desplegar", json={**plan, "ola_m": 0, "unidades": [{**flota[0], "altura_m": 90, "barrido_mn": 0.2}]}).json()["unidades"][0]
        self.assertEqual((mano["altura_m"], mano["barrido_de"]), (90, "a mano"))
        self.assertEqual(len(self.web.post("/api/llegadas", json={"zona": plan["zona"], "unidades": flota}).json()), len(flota))
        r = self.web.post("/api/desplegar", json={**plan, "objetos": ["contenedor"], "ola_m": 0})
        self.assertEqual(r.status_code, 200, r.text)           # nombre de un caso guardado con una versión anterior
        r = self.web.post("/api/desplegar", json={**plan, "objetos": ["boya de deriva"], "ola_m": 0})
        self.assertEqual(r.status_code, 422)
        self.assertIn("ancho de barrido", r.json()["error"])

    def test_accion(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        zona = [[39.18, 2.38], [39.16, 2.43], [39.10, 2.40], [39.12, 2.35]]
        u = {"nombre": "Helimer", "tipo": "helicoptero", "altura_m": 150, "horas": horas, "puntos": zona, "vertices": zona, "busqueda_kt": 60, "separacion": 0.1, "barrido": 0.1,
             "cobertura": 1, "area": 9, "poc": 0.5, "pod": 0.8, "pos": 0.4}
        p = {"caso": "Prueba", "objetos": ["persona"], "lkp": [39.17, 2.33], "inicio": CASO["hora"], "aviso": CASO["hora"], "instante": "2026-12-30T11:00Z",
             "zona": {"nombre": "Prioritaria", "vertices": zona, "largo": 4, "ancho": 3, "eje": 113, "area": 12}, "unidades": [u], "poc": 0.5, "pos": 0.4}
        for cambio in ({}, {"solo": "Helimer"}, {"hasta": [39.3, 2.4], "ultima": "2026-12-30T09:00Z", "simulacion": False, "campos": {"canal": "x" * 300}}):
            r = self.web.post("/api/accion", json={**p, **cambio})
            self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"), cambio)
        for cambio, texto in (({"solo": "Otra"}, "Otra"), ({"objetos": ["submarino"]}, "submarino"), ({"unidades": []}, "unidades"), ({"campos": {"nada": "x"}}, "campos"),
                              ({"unidades": [{**u, "horas": {**horas, "fin": None}}]}, "horas")):
            r = self.web.post("/api/accion", json={**p, **cambio})
            self.assertEqual(r.status_code, 422, cambio)
            self.assertIn(texto, r.json()["error"])

    def test_informes(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        s = {"caso": "Prueba", "despliegue": "1", "unidad": "Helimer", "zona": "Prioritaria", "objetos": ["persona"], "plan": horas, "real": horas, "hecho": 0.8,
             "busqueda_kt": 90, "barrido_mn": 0.1, "area_mn2": 15, "cobertura": 1, "poc": 0.5, "pod": 0.79, "ideal": True}
        with mock.patch("deriva.web.informes._ahora", lambda: datetime(2026, 12, 31, 12)):
            c = self.web.post("/api/cierres", json={"salidas": [s]}).json()
            self.assertEqual([(x["tipo"], x["nombre"], x["cerrada"]) for x in c], [("dia", "Día completo", True), ("guardia", "Mañana", True)])
            for ventana in (None, c[0]["clave"], c[1]["clave"]):
                r = self.web.post("/api/informe", json={"salidas": [s], "ventana": ventana})
                self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
            self.assertEqual(self.web.post("/api/informe", json={"salidas": [s], "ventana": "otra"}).status_code, 422)
            r = self.web.post("/api/informe", json={"salidas": [{**s, "real": {**horas, "regreso": "2026-12-30T08:00Z"}}]})
            self.assertIn("orden", r.json()["error"])

    def test_reporte(self):
        horas = {k: f"2026-12-30T{h}:00Z" for k, h in zip(("salida", "entrada", "fin", "regreso"), ("09", "10", "12", "13"))}
        zona = [[39.18, 2.38], [39.16, 2.43], [39.10, 2.40], [39.12, 2.35]]
        contexto = {"tipo": "helicoptero", "lkp": [39.17, 2.33], "inicio": CASO["hora"], "aviso": CASO["hora"], "instante": "2026-12-30T11:00Z", "ola": 1.2,
                    "zona": {"nombre": "Prioritaria", "vertices": zona, "largo": 4, "ancho": 3, "eje": 113, "area": 12}, "tiempo": [{"hora": "2026-12-30T10:00Z", "viento_desde": 270, "viento_kt": 15}]}
        s = {"caso": "Prueba", "despliegue": "1", "unidad": "Helimer", "zona": "Prioritaria", "objetos": ["persona"], "plan": horas, "real": horas, "hecho": 0.8,
             "busqueda_kt": 90, "barrido_mn": 0.1, "area_mn2": 15, "cobertura": 1, "poc": 0.5, "pod": 0.79, "ideal": True, "vertices": zona, "puntos": zona, "contexto": contexto}
        with mock.patch("deriva.web.reportes._ahora", lambda: datetime(2026, 12, 31, 12)):
            r = self.web.post("/api/reporte", json={"salidas": [s]})
            self.assertEqual((r.status_code, r.content[:4]), (200, b"%PDF"))
            t = self.web.post("/api/reporte", json={"salidas": [s], "formato": "texto", "numero": 3, "estado": "suspendido"}).json()["texto"]
            self.assertIn("N.º 3 · FINAL", t)
            self.assertIn("80 % de su zona", t)
            for cambio, texto in (({"salidas": [{**s, "contexto": None}]}, "registrarla"), ({"salidas": [s, {**s, "caso": "Otro"}]}, "un solo caso"), ({"salidas": [s], "estado": "x"}, "Estado")):
                r = self.web.post("/api/reporte", json=cambio)
                self.assertEqual(r.status_code, 422)
                self.assertIn(texto, r.json()["error"])
            # Lo registrado para el caso no estorba a los informes de guardia.
            self.assertEqual(self.web.post("/api/informe", json={"salidas": [s]}).status_code, 200)

    def test_caso_completo(self):
        r = self.web.post("/api/calcular", json={**CASO, "ajustes": {"particulas": 500, "horizontes_h": [6, 24]}})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual([h["etiqueta"] for h in d["horizontes"]], ["+6 h", "+24 h"])
        self.assertEqual(d["horizontes"][0]["instante"], "2026-12-30T14:00:00Z")
        campo, lejos, pista = d["campo"], d["lejos"], d["pista"]
        # Alrededor, mar con el viento y la corriente del caso y tierra vacía, con las horas de cada horizonte.
        self.assertEqual({len(v) for v in lejos["valores"]}, {len(lejos["lats"]) * len(lejos["lons"])})
        self.assertLess(set(h["instante"] for h in d["horizontes"]), set(lejos["tiempos"]))
        self.assertIn(None, lejos["valores"][0])
        self.assertIn([20.0, 0.0, 0.3, 0.0], lejos["valores"][-1])
        self.assertGreater(lejos["lats"][-1] - lejos["lats"][0], campo["lats"][-1] - campo["lats"][0])
        self.assertEqual((campo["tiempos"][0], campo["tiempos"][-1]), ("2026-12-30T08:00:00Z", "2026-12-31T08:00:00Z"))
        self.assertEqual({len(v) for v in campo["valores"]}, {len(campo["lats"]) * len(campo["lons"])})
        self.assertIn([20.0, 0.0, 0.3, 0.0], campo["valores"][0])
        # Viento del oeste y corriente al este: la nube se va hacia el este y se abre.
        self.assertEqual(pista[0][0], "2026-12-30T08:00:00Z")
        self.assertGreater(pista[-1][2], pista[0][2] + 0.1)
        self.assertGreater(pista[-1][3], pista[0][3])
        for h in d["horizontes"]:
            self.assertEqual([z["capa"] for z in h["zonas"]], ["prioritaria", "amplia", "iamsar"])
            raiz = ET.fromstring(h["gpx"])
            ns = {"g": "http://www.topografix.com/GPX/1/1"}
            self.assertEqual(len(raiz.findall("g:rte", ns)), 3)
            self.assertEqual(len(raiz.find("g:rte", ns).findall("g:rtept", ns)), 5)


KML = """<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>Playa</name><Point><coordinates>2.5,39.5,0</coordinates></Point></Placemark>
<Placemark><name>Zona</name><MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>2,39 3,39 3,40 2,39</coordinates></LinearRing></outerBoundaryIs>
</Polygon><LineString><coordinates>2,39 3,40</coordinates></LineString></MultiGeometry></Placemark></Document></kml>"""
GPX = """<gpx><wpt lat="39.5" lon="2.5"><name>A</name></wpt><trk><trkseg><trkpt lat="39" lon="2"/><trkpt lat="40" lon="3"/></trkseg></trk></gpx>"""


def _zip(**ficheros):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for nombre, datos in ficheros.items():
            z.writestr(nombre.replace("__", "."), datos)
    return b.getvalue()


class CapasDelUsuario(unittest.TestCase):
    def pedir(self, *archivos):
        return TestClient(app).post("/api/importar", json={"archivos": [
            {"nombre": n, "datos": base64.b64encode(d if isinstance(d, bytes) else d.encode()).decode()} for n, d in archivos]})

    def test_kml_kmz_y_gpx(self):
        capas = self.pedir(("zonas.kml", KML), ("playas.kmz", _zip(doc__kml=KML)), ("ruta.gpx", GPX)).json()["capas"]
        self.assertEqual([c["nombre"] for c in capas], ["zonas.kml", "playas.kml", "ruta.gpx"])
        punto, zona = capas[0]["geojson"]["features"]
        self.assertEqual((punto["properties"]["nombre"], punto["geometry"]["coordinates"]), ("Playa", [2.5, 39.5]))
        self.assertEqual([g["type"] for g in zona["geometry"]["geometries"]], ["Polygon", "LineString"])
        self.assertEqual(capas[2]["geojson"]["features"][1]["geometry"]["coordinates"], [[2, 39], [3, 40]])

    def test_shp_en_utm_sale_en_latitud_y_longitud(self):
        import geopandas
        from shapely.geometry import Point
        with tempfile.TemporaryDirectory() as d:
            geopandas.GeoDataFrame({"NOMBRE": ["Dique"]}, geometry=[Point(2.6, 39.5)], crs=4326).to_crs(25831).to_file(Path(d) / "x.shp")
            partes = [(f.name, f.read_bytes()) for f in Path(d).iterdir()]
        (capa,) = self.pedir(*partes).json()["capas"]
        rasgo = capa["geojson"]["features"][0]
        self.assertEqual(rasgo["properties"]["nombre"], "Dique")
        for sale, entra in zip(rasgo["geometry"]["coordinates"], (2.6, 39.5)):
            self.assertAlmostEqual(sale, entra, 6)
        sin_prj = self.pedir(*(p for p in partes if not p[0].endswith(".prj")))
        self.assertIn("latitud y longitud", sin_prj.json()["error"])  # son metros: no se cuelan como grados
        self.assertIn(".shx", self.pedir(*(p for p in partes if p[0].endswith(".shp"))).json()["error"])

    def test_lo_que_no_vale_se_dice(self):
        for nombre, datos, texto in (("a.txt", "x", "solo se admiten"), ("a.kml", "<kml", "leer"), ("a.kmz", "x", "abrir"), ("a.zip", _zip(b__txt="x"), "ning"),
                                     ("a.kml", KML.replace("2.5,39.5", "2.5,x"), "números"), ("a.kml", KML.replace("39.5", "395"), "latitud"),
                                     ("a.kml", "<!DOCTYPE k [<!ENTITY a 'b'>]><kml>&a;</kml>", "admite"), ("a.kml", "<kml/>", "no tiene")):
            r = self.pedir((nombre, datos))
            self.assertEqual(r.status_code, 422, nombre)
            self.assertIn(texto, r.json()["error"])


class CapasDeAhora(unittest.TestCase):
    def setUp(self):
        self.web = TestClient(app)
        datos._memoria.clear()

    def campo(self, u, nombre="Modelo"):
        ahora = datos._ahora().replace(minute=0, second=0, microsecond=0)
        lats, lons = np.arange(37, 42.1, 1), np.arange(0, 5.1, 1)
        z = np.full((2, len(lats), len(lons)), float(u))
        return datos.Campo(nombre, ahora, (ahora, ahora + datos.HORA), lats, lons, z, z * 0)

    def test_la_costa_lleva_las_islas(self):
        from shapely.geometry import Point, Polygon
        tierra = [Polygon([(lo, la) for la, lo in a]) for a in self.web.get("/api/costa").json()]
        en_tierra = lambda la, lo: any(p.contains(Point(lo, la)) for p in tierra)
        for sitio in ((39.6, 3.0), (39.0, 1.43), (38.69, 1.45), (39.97, 4.1)):
            self.assertTrue(en_tierra(*sitio), sitio)
        self.assertFalse(en_tierra(39.3, 2.0))   # Canal de Mallorca

    def test_la_corriente_es_la_media_de_lo_que_conteste(self):
        with mock.patch.object(datos, "descargar_wmop", return_value=self.campo(1)), mock.patch.object(datos, "descargar_medsea", side_effect=OSError), \
                mock.patch.object(datos, "descargar", return_value=self.campo(3, "SMOC")):
            d = self.web.get("/api/mapa/corriente").json()
        self.assertTrue(d["puntos"] and all(p[2:] == [2, 0] for p in d["puntos"]))
        self.assertFalse(any(abs(la - 39.625) < .01 and abs(lo - 3) < .01 for la, lo, *_ in d["puntos"]))  # el centro de Mallorca es tierra
        self.assertIn("SMOC", d["nombre"])

    def test_sin_datos_lo_dice_y_vuelve_a_intentarlo(self):
        with mock.patch.object(datos, "descargar", side_effect=OSError) as bajar:
            for _ in range(2):
                self.assertEqual(self.web.get("/api/mapa/viento").status_code, 503)
        self.assertEqual(bajar.call_count, 6)  # los tres modelos, las dos veces
        self.assertEqual(self.web.get("/api/mapa/nada").status_code, 404)

if __name__ == "__main__":
    unittest.main()
