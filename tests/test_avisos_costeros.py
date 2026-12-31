"""Avisos especiales de costeras (Meteoalerta, CAP) en la hoja de Gijón: python -m unittest discover tests

Los CAP de los fixtures siguen la estructura de los de AEMET (bloque es-ES y bloque en-GB, con el
nivel en <parameter> y el fenómeno en <eventCode>) y llevan los textos, niveles y horas reales
de los avisos de Asturias del 30-31/12/2026.
"""
import io
import sys
import tarfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from services import avisos_costeros as ac
from services import boletin_nacional, extractor_ccs, formato_gijon
from test_gijon_xml import FEED_VACIO, alta_mar_xml, config_gijon, costeros_real_xml, falso_fetch_bytes, hoja_desde_xml, lineas

AHORA = datetime(2026, 12, 31, 13, 0)
OCC, ORI = "633301", "633302"
URL = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/"

T_OCC = ("Mar combinada del Noroeste de 5 a 6 m aumentando a 6 a 8 m. Viento del Oeste de 50 a 61 km/h (fuerza 7), "
         "localmente de 62 a 74 km/h (fuerza 8) de madrugada.")
T_ORI = ("Mar combinada del noroeste de 5 a 6 m aumentando temporalmente a 6 a 7 m mar adentro. Ocasionalmente mar adentro "
         "a partir de la madrugada del día 1, viento del oeste o suroeste de 62 a 74 km/h (fuerza 8).")
T_AMARILLO = "Mar combinada del noroeste de 4 a 5 metros."


def cap_xml(ident, enviado, onset, expires, nivel, texto, zona="Litoral oriental asturiano", codigo="633302C",
            estado="Actual", tipo="Alert", referencias="", con_nivel=True, root="alert"):
    sev = {"amarillo": "Moderate", "naranja": "Severe", "rojo": "Extreme"}[nivel]
    param_nivel = f"<parameter><valueName>AEMET-Meteoalerta nivel</valueName><value>{nivel}</value></parameter>" if con_nivel else ""
    info = lambda idioma, titulo: f"""<info><language>{idioma}</language><category>Met</category>
<event>Aviso de costeros de nivel {nivel}</event><responseType>Monitor</responseType><urgency>Future</urgency>
<severity>{sev}</severity><certainty>Likely</certainty>
<eventCode><valueName>AEMET-Meteoalerta fenomeno</valueName><value>CO;Costeros</value></eventCode>
<effective>{enviado}</effective><onset>{onset}</onset>{f"<expires>{expires}</expires>" if expires else ""}
<senderName>AEMET.</senderName><headline>{titulo}. Costa - {zona}</headline><description>{texto}</description>
<web>https://www.aemet.es/es/eltiempo/prediccion/avisos</web>{param_nivel}
<area><areaDesc>Costa - {zona}</areaDesc><geocode><valueName>AEMET-Meteoalerta zona</valueName><value>{codigo}</value></geocode></area>
</info>"""
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<{root} xmlns="urn:oasis:names:tc:emergency:cap:1.2"><identifier>{ident}</identifier><sender>web@aemet.es</sender>
<sent>{enviado}</sent><status>{estado}</status><msgType>{tipo}</msgType><source>AEMET</source><scope>Public</scope>
{f"<references>{referencias}</references>" if referencias else ""}
{info("es-ES", f"Aviso de costeros de nivel {nivel}")}{info("en-GB", "Moderate coastalevent warning")}</{root}>""".encode()


def feed_xml(*urls, atom=False):
    if atom:
        items = "".join(f'<entry><title>aviso</title><link href="{u}"/></entry>' for u in urls)
        return f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Avisos</title>{items}</feed>'.encode()
    items = "".join(f"<item><title>aviso</title><link>{u}</link><guid>{u}</guid></item>" for u in urls)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Avisos</title>{items}</channel></rss>'.encode()


# Los avisos de Asturias del 30-31/12/2026, tal como estaban publicados a las 13:00 UTC del 31/12.
CAPS = {
    "occ_naranja": cap_xml("occ31", "2026-12-30T09:53:22+00:00", "2026-12-31T00:00:00+01:00", "2026-12-31T23:59:59+01:00",
                           "naranja", T_OCC, "Litoral occidental asturiano", "633301C"),
    "occ_amarillo_2ene": cap_xml("occ02", "2026-12-30T22:50:01+00:00", "2027-01-02T09:00:00+01:00", "2027-01-02T17:59:59+01:00",
                                 "amarillo", T_AMARILLO, "Litoral occidental asturiano", "633301C"),
    "occ_caducado": cap_xml("occ24", "2026-12-24T17:50:04+00:00", "2026-12-24T18:00:00+01:00", "2026-12-24T23:59:59+01:00",
                            "amarillo", T_AMARILLO, "Litoral occidental asturiano", "633301C"),
    "ori_viejo": cap_xml("ori31a", "2026-12-30T09:53:30+00:00", "2026-12-31T00:00:00+01:00", "2026-12-31T23:59:59+01:00",
                         "naranja", T_OCC),
    "ori_nuevo": cap_xml("ori31b", "2026-12-31T10:13:48+00:00", "2026-12-31T11:00:00+01:00", "2027-01-01T23:59:59+01:00",
                         "naranja", T_ORI, tipo="Update", referencias="web@aemet.es,ori31a,2026-12-30T09:53:30+00:00"),
    "ori_nuevo_sin_referencias": cap_xml("ori31b", "2026-12-31T10:13:48+00:00", "2026-12-31T11:00:00+01:00",
                                         "2027-01-01T23:59:59+01:00", "naranja", T_ORI),
    "ori_amarillo_2ene": cap_xml("ori02", "2026-12-31T10:25:52+00:00", "2027-01-02T12:00:00+01:00", "2027-01-02T17:59:59+01:00",
                                 "amarillo", T_AMARILLO),
}


def url(nombre):
    return f"{URL}{nombre}.xml"


def descarga(feeds, caps):
    """feeds: {zona: [nombres de CAPS]}; caps: dict nombre -> bytes. Devuelve el fetch y su mapa."""
    mapa = {url(n): b for n, b in caps.items()}
    mapa.update({ac.URL_FEED.format(zona=z): feed_xml(*[url(n) for n in nombres]) for z, nombres in feeds.items()})

    def fetch(u):
        if u not in mapa:
            raise OSError(f"sin red: {u}")
        if isinstance(mapa[u], Exception):
            raise mapa[u]
        return mapa[u]
    return fetch


FEEDS_DEL_DIA = {OCC: ["occ_caducado", "occ_naranja", "occ_amarillo_2ene"],
                 ORI: ["ori_viejo", "ori_nuevo", "ori_amarillo_2ene"]}


TAR = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_C_LEMM_20261231113200_AFAZ633301.tar.gz"


def feed_con_paquete(*urls, paquete=TAR):
    """Como el feed real de AEMET: primero «Estado completo de avisos…» (un tar.gz), luego un elemento por aviso."""
    completo = (f"<item><title>Estado completo de avisos para Litoral occidental asturiano</title>"
                f"<description>Fichero tar.gz que contiene todos los avisos para Litoral occidental asturiano de 11:32 31-12-2026 CET "
                f"(UTC+1) a 23:59 02-01-2027 CET (UTC+1).</description><link>{paquete}</link><guid>{paquete}</guid></item>") if paquete else ""
    items = "".join(f"<item><title>aviso</title><link>{u}</link><guid>{u}</guid></item>" for u in urls)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Avisos</title>{completo}{items}</channel></rss>'.encode()


def paquete_tar(caps: dict, gz=True) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz" if gz else "w") as tar:
        for nombre, raw in caps.items():
            info = tarfile.TarInfo(f"{nombre}.xml")
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


class Feed(unittest.TestCase):
    def test_el_elemento_tar_gz_del_estado_completo_no_es_un_aviso(self):
        urls = [url("a"), url("b")]
        self.assertEqual(ac.urls_cap(feed_con_paquete(*urls)), urls)

    def test_un_feed_con_solo_el_paquete_no_es_un_error(self):
        self.assertEqual(ac.urls_cap(feed_con_paquete()), [])
        self.assertEqual(ac._enlaces(feed_con_paquete(), ac.URL_FEED)[1], [TAR])

    def test_rss_y_atom(self):
        urls = [url("a"), url("b")]
        self.assertEqual(ac.urls_cap(feed_xml(*urls)), urls)
        self.assertEqual(ac.urls_cap(feed_xml(*urls, atom=True)), urls)

    def test_el_enlace_puede_ir_en_un_atributo_o_ser_relativo(self):
        enclosure = (b'<rss version="2.0"><channel><item><title>a</title><link>https://www.aemet.es/es/eltiempo/prediccion/avisos</link>'
                     b'<enclosure url="https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_1.xml" type="application/xml"/>'
                     b'</item></channel></rss>')
        self.assertEqual(ac.urls_cap(enclosure), ["https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_1.xml"])
        relativo = b'<rss version="2.0"><channel><item><link>/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_2.xml</link></item></channel></rss>'
        self.assertEqual(ac.urls_cap(relativo), ["https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_2.xml"])

    def test_el_error_de_un_aviso_sin_enlace_enseña_como_viene(self):
        feed = b'<rss version="2.0"><channel><item><title>aviso raro</title><link>https://www.aemet.es/es/avisos</link></item></channel></rss>'
        with self.assertRaisesRegex(ValueError, "aviso raro"):
            ac.urls_cap(feed)

    def test_feed_sin_avisos_es_una_lista_vacia(self):
        self.assertEqual(ac.urls_cap(FEED_VACIO), [])

    def test_un_aviso_sin_enlace_es_un_error_y_no_se_ignora(self):
        feed = b'<rss version="2.0"><channel><item><title>aviso sin enlace</title></item></channel></rss>'
        with self.assertRaises(ValueError):
            ac.urls_cap(feed)

    def test_el_enlace_al_propio_feed_no_cuenta(self):
        feed = (b'<rss version="2.0"><channel><item><link>https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/'
                b'CAP_AFAZ633301_RSS.xml</link></item></channel></rss>')
        with self.assertRaises(ValueError):
            ac.urls_cap(feed)


class Cap(unittest.TestCase):
    def test_lee_el_aviso_naranja_del_litoral_oriental(self):
        a = ac.parsear_cap(CAPS["ori_nuevo"])
        self.assertEqual((a["nivel"], a["estado"], a["tipo"]), ("NARANJA", "Actual", "Update"))
        self.assertEqual(a["inicio"], datetime(2026, 12, 31, 10, 0))          # 11:00 hora oficial
        self.assertEqual(a["fin"], datetime(2027, 1, 1, 22, 59, 59))          # 23:59:59 hora oficial
        self.assertEqual(a["texto"], T_ORI)
        self.assertEqual(a["fenomeno"], "CO;Costeros")

    def test_usa_el_bloque_en_espanol_aunque_venga_despues(self):
        cabecera, es, en = CAPS["occ_naranja"].decode().split("<info>")[0], *CAPS["occ_naranja"].decode().split("<info>")[1:3]
        en = en.split("</alert>")[0]
        raw = (cabecera + "<info>" + en + "<info>" + es + "</alert>").encode()
        self.assertEqual(ac.parsear_cap(raw)["texto"], T_OCC)

    def test_sin_parametro_de_nivel_sale_de_la_severidad(self):
        raw = cap_xml("x", "2026-12-31T10:00:00+00:00", "2026-12-31T11:00:00+01:00", "2026-12-31T23:59:59+01:00",
                      "naranja", T_ORI, con_nivel=False)
        self.assertEqual(ac.parsear_cap(raw)["nivel"], "NARANJA")

    def test_sin_fin_no_se_adivina(self):
        raw = cap_xml("x", "2026-12-31T10:00:00+00:00", "2026-12-31T11:00:00+01:00", None, "naranja", T_ORI)
        with self.assertRaises(ValueError):
            ac.parsear_cap(raw)

    def test_lo_que_no_es_cap_es_un_error(self):
        with self.assertRaises(ValueError):
            ac.parsear_cap(b"<html><body>Error</body></html>")


class Vigentes(unittest.TestCase):
    def avisos(self, *nombres):
        return [ac.parsear_cap(CAPS[n]) for n in nombres]

    def test_solo_lo_que_esta_en_vigor_o_empieza_en_24_horas(self):
        v = ac.vigentes(self.avisos("occ_naranja", "occ_amarillo_2ene", "occ_caducado"), AHORA)
        self.assertEqual([a["id"] for a in v], ["occ31"])

    def test_la_actualizacion_sustituye_al_aviso_que_cita(self):
        v = ac.vigentes(self.avisos("ori_viejo", "ori_nuevo", "ori_amarillo_2ene"), AHORA)
        self.assertEqual([a["id"] for a in v], ["ori31b"])

    def test_dos_avisos_de_la_zona_que_se_solapan_se_queda_el_ultimo(self):
        v = ac.vigentes(self.avisos("ori_viejo", "ori_nuevo_sin_referencias"), AHORA)
        self.assertEqual([a["id"] for a in v], ["ori31b"])

    def test_el_horizonte_son_24_horas(self):
        a = ac.parsear_cap(cap_xml("f", "2026-12-31T10:00:00+00:00", "2027-01-01T14:00:00+01:00", "2027-01-01T23:59:59+01:00", "amarillo", T_AMARILLO))
        self.assertEqual(len(ac.vigentes([a], AHORA)), 1)                       # empieza a las 13:00 UTC: justo a las 24 h
        self.assertEqual(len(ac.vigentes([a], AHORA - timedelta(minutes=1))), 0)

    def test_los_de_prueba_y_los_cancelados_no_se_dan(self):
        prueba = ac.parsear_cap(cap_xml("t", "2026-12-31T10:00:00+00:00", "2026-12-31T11:00:00+01:00", "2026-12-31T23:59:59+01:00",
                                        "naranja", T_ORI, estado="Test"))
        self.assertEqual(ac.vigentes([prueba], AHORA), [])
        base = ac.parsear_cap(CAPS["occ_naranja"])
        cancelacion = ac.parsear_cap(cap_xml("c", "2026-12-31T12:00:00+00:00", "2026-12-31T00:00:00+01:00", "2026-12-31T23:59:59+01:00",
                                             "naranja", T_OCC, tipo="Cancel", referencias="web@aemet.es,occ31,2026-12-30T09:53:22+00:00"))
        self.assertEqual(ac.vigentes([base, cancelacion], AHORA), [])


# Litoral oriental asturiano a las 13:00 UTC del 31/12: tres avisos naranja que se solapan (el último
# actualiza a los otros dos) y los de la madrugada y mañana del 2/1, que aún quedan a más de 24 horas.
T_ORI_A = T_OCC
T_ORI_B = ("Viento del oeste o suroeste de 50 a 61 km/h (fuerza 7), localmente de 62 a 74 km/h (fuerza 8) mar adentro. "
           "Mar combinada del noroeste de 5 a 7 metros.")
T_ORI_D = ("Viento del oeste o suroeste de 50 a 74 km/h (fuerza 7 u 8) de madrugada. Mar combinada del noroeste de 5 a 6 metros.")
REFS_ORI_C = "web@aemet.es,ori_a,2026-12-30T09:53:22+00:00 web@aemet.es,ori_b,2026-12-30T10:39:23+00:00"
ORIENTAL_REAL = {
    "ori_a": cap_xml("ori_a", "2026-12-30T09:53:22+00:00", "2026-12-31T00:00:00+01:00", "2026-12-31T23:59:59+01:00", "naranja", T_ORI_A),
    "ori_b": cap_xml("ori_b", "2026-12-30T10:39:23+00:00", "2027-01-01T00:00:00+01:00", "2027-01-01T23:59:59+01:00", "naranja", T_ORI_B),
    "ori_c": cap_xml("ori_c", "2026-12-31T10:13:48+00:00", "2026-12-31T11:00:00+01:00", "2027-01-01T23:59:59+01:00", "naranja", T_ORI,
                     tipo="Update", referencias=REFS_ORI_C),
    "ori_d": cap_xml("ori_d", "2026-12-31T10:25:52+00:00", "2027-01-02T00:00:00+01:00", "2027-01-02T11:59:59+01:00", "naranja", T_ORI_D),
    "ori_e": cap_xml("ori_e", "2026-12-31T10:25:52+00:00", "2027-01-02T12:00:00+01:00", "2027-01-02T17:59:59+01:00", "amarillo", T_AMARILLO),
}


class LitoralOrientalReal(unittest.TestCase):
    def ids(self, caps):
        return [a["id"] for a in ac.vigentes([ac.parsear_cap(c) for c in caps.values()], AHORA)]

    def test_con_las_referencias_queda_solo_la_ultima_actualizacion(self):
        self.assertEqual(self.ids(ORIENTAL_REAL), ["ori_c"])

    def test_sin_referencias_tambien_porque_se_solapan(self):
        sin_refs = {**ORIENTAL_REAL, "ori_c": cap_xml("ori_c", "2026-12-31T10:13:48+00:00", "2026-12-31T11:00:00+01:00",
                                                      "2027-01-01T23:59:59+01:00", "naranja", T_ORI)}
        self.assertEqual(self.ids(sin_refs), ["ori_c"])

    def test_al_acercarse_el_2_de_enero_entran_los_avisos_de_ese_dia(self):
        caps = [ac.parsear_cap(c) for c in ORIENTAL_REAL.values()]
        # 23:30 hora oficial del día 1 (22:30 UTC): c acaba a las 22:59 UTC, d empieza a las 23:00 UTC y e 12 h después
        self.assertEqual([a["id"] for a in ac.vigentes(caps, datetime(2027, 1, 1, 22, 30))], ["ori_c", "ori_d", "ori_e"])
        # 00:30 hora oficial del día 2 (23:30 UTC): c ya ha caducado
        self.assertEqual([a["id"] for a in ac.vigentes(caps, datetime(2027, 1, 1, 23, 30))], ["ori_d", "ori_e"])


class Especiales(unittest.TestCase):
    zonas = config_gijon()["avisos_costeros"]

    def test_el_feed_real_con_el_paquete_delante_se_lee_con_los_xml_de_cada_aviso(self):
        mapa = {url(n): b for n, b in CAPS.items()}
        for z, nombres in FEEDS_DEL_DIA.items():
            mapa[ac.URL_FEED.format(zona=z)] = feed_con_paquete(*[url(n) for n in nombres])
        r = ac.avisos_especiales(self.zonas, mapa.__getitem__, AHORA)
        self.assertEqual(r["errores"], [])
        self.assertEqual([a["zona_en"] for a in r["avisos"]], ["WESTERN ASTURIAS COAST", "EASTERN ASTURIAS COAST"])

    def test_si_el_feed_solo_trae_el_paquete_se_abre_el_paquete(self):
        paquetes = {OCC: paquete_tar({"a": CAPS["occ_naranja"], "b": CAPS["occ_amarillo_2ene"], "c": CAPS["occ_caducado"]}),
                    ORI: paquete_tar({"a": CAPS["ori_nuevo"]}, gz=False)}
        mapa = {}
        for z, raw in paquetes.items():
            mapa[ac.URL_FEED.format(zona=z)] = feed_con_paquete(paquete=TAR.replace("633301", z))
            mapa[TAR.replace("633301", z)] = raw
        r = ac.avisos_especiales(self.zonas, mapa.__getitem__, AHORA)
        self.assertEqual(r["errores"], [])
        self.assertEqual([(a["zona_en"], a["nivel"]) for a in r["avisos"]],
                         [("WESTERN ASTURIAS COAST", "NARANJA"), ("EASTERN ASTURIAS COAST", "NARANJA")])

    def test_un_paquete_que_no_se_puede_abrir_es_un_error_de_su_zona(self):
        mapa = {ac.URL_FEED.format(zona=OCC): feed_con_paquete(), TAR: b"esto no es un tar"}
        r = ac.avisos_especiales(self.zonas[:1], mapa.__getitem__, AHORA)
        self.assertEqual([z["id"] for z in r["errores"]], [OCC])
        self.assertIn("Z_CAP_C_LEMM_20261231113200_AFAZ633301.tar.gz", r["errores"][0]["motivo"])

    def test_los_dos_litorales_de_asturias_del_31_12(self):
        r = ac.avisos_especiales(self.zonas, descarga(FEEDS_DEL_DIA, CAPS), AHORA)
        self.assertEqual(r["errores"], [])
        self.assertEqual([(a["zona_en"], a["nivel"], a["texto"]) for a in r["avisos"]],
                         [("WESTERN ASTURIAS COAST", "NARANJA", T_OCC), ("EASTERN ASTURIAS COAST", "NARANJA", T_ORI)])

    def test_un_feed_caido_no_oculta_el_otro_litoral(self):
        fetch = descarga({ORI: ["ori_nuevo"]}, CAPS)                          # el feed del occidental no existe: sin red
        r = ac.avisos_especiales(self.zonas, fetch, AHORA)
        self.assertEqual([z["id"] for z in r["errores"]], [OCC])
        self.assertEqual([a["zona_en"] for a in r["avisos"]], ["EASTERN ASTURIAS COAST"])

    def test_un_cap_que_no_se_descarga_es_un_error_de_su_zona(self):
        fetch = descarga({OCC: ["occ_naranja"], ORI: ["ori_nuevo"]}, {**CAPS, "ori_nuevo": OSError("caída")})
        r = ac.avisos_especiales(self.zonas, fetch, AHORA)
        self.assertEqual([z["id"] for z in r["errores"]], [ORI])

    def test_un_xml_que_no_es_cap_es_un_error_de_su_zona(self):
        fetch = descarga({OCC: ["occ_naranja"], ORI: ["ori_nuevo"]}, {**CAPS, "ori_nuevo": b"<html><body>Error</body></html>"})
        self.assertEqual([z["id"] for z in ac.avisos_especiales(self.zonas, fetch, AHORA)["errores"]], [ORI])


class LineasDeLaHoja(unittest.TestCase):
    def filas(self, nombres_por_zona, **kw):
        esp = ac.avisos_especiales(config_gijon()["avisos_costeros"], descarga(nombres_por_zona, CAPS), AHORA)
        return formato_gijon._filas_especiales(esp, AHORA)

    def test_lineas_en_ingles_y_en_espanol_con_nivel_zona_y_validez(self):
        en, es, pares = self.filas(FEEDS_DEL_DIA)
        self.assertEqual([f[0] for f in en + es], ["G_AVISO"] * 4)
        self.assertTrue(en[0][1].startswith("ORANGE WARNING FOR WESTERN ASTURIAS COAST VALID UNTIL TODAY AT 22:59 HOURS UTC: "), en[0][1])
        self.assertTrue(en[1][1].startswith("ORANGE WARNING FOR EASTERN ASTURIAS COAST VALID UNTIL TOMORROW AT 22:59 HOURS UTC: "), en[1][1])
        self.assertTrue(es[0][2].startswith("AVISO NARANJA PARA EL LITORAL OCCIDENTAL ASTURIANO VÁLIDO HASTA LAS 22:59 HORAS UTC DE HOY: "), es[0][2])
        self.assertTrue(es[1][2].startswith("AVISO NARANJA PARA EL LITORAL ORIENTAL ASTURIANO VÁLIDO HASTA LAS 22:59 HORAS UTC DE MAÑANA: "), es[1][2])

    def test_estilo_del_papel_en_el_texto(self):
        en, es, _ = self.filas(FEEDS_DEL_DIA)
        self.assertIn("MAR COMBINADA DEL NOROESTE DE 5-6 MTS AUMENTANDO A 6-8 MTS.", es[0][2])
        self.assertIn("62-74 KM/H (FUERZA 8)", es[0][2])
        self.assertIn("COMBINED SEA FROM THE NW OF 5-6 MTS INCREASING TO 6-8 MTS", en[0][1])
        self.assertIn("(FUERZA 7), LOCALMENTE DE 62-74 KM/H", es[0][2])        # los avisos conservan comas y puntos
        self.assertIn("OF THE 1ST, WEST OR SW WIND", en[1][1])

    def test_un_aviso_que_aun_no_ha_empezado_dice_desde_cuando(self):
        feeds = {ORI: ["ori_amarillo_2ene"]}
        caps = {"ori_amarillo_2ene": cap_xml("m", "2026-12-31T10:00:00+00:00", "2027-01-01T10:00:00+01:00", "2027-01-01T17:59:59+01:00",
                                             "amarillo", T_AMARILLO)}
        esp = ac.avisos_especiales([config_gijon()["avisos_costeros"][1]], descarga(feeds, caps), AHORA)
        en, es, _ = formato_gijon._filas_especiales(esp, AHORA)
        self.assertTrue(en[0][1].startswith("YELLOW WARNING FOR EASTERN ASTURIAS COAST VALID FROM TOMORROW AT 09:00 HOURS UTC UNTIL TOMORROW AT 16:59 HOURS UTC: "), en[0][1])
        self.assertTrue(es[0][2].startswith("AVISO AMARILLO PARA EL LITORAL ORIENTAL ASTURIANO VÁLIDO DESDE LAS 09:00 HORAS UTC DE MAÑANA HASTA LAS 16:59 HORAS UTC DE MAÑANA: "), es[0][2])

    def test_las_traducciones_van_al_revisor(self):
        _, _, pares = self.filas(FEEDS_DEL_DIA)
        self.assertEqual([p[:2] for p in pares], [("G_PAR", T_OCC.upper()), ("G_PAR", T_ORI.upper())])

    def test_una_zona_sin_datos_lleva_su_aviso_de_no_disponible(self):
        esp = ac.avisos_especiales(config_gijon()["avisos_costeros"], descarga({ORI: ["ori_nuevo"]}, CAPS), AHORA)
        en, es, _ = formato_gijon._filas_especiales(esp, AHORA)
        self.assertEqual(en[1][1], "SPECIAL WARNING NOT AVAILABLE FOR WESTERN ASTURIAS COAST – CHECK WITH AEMET.")
        self.assertEqual(es[1][2], "AVISO ESPECIAL NO DISPONIBLE PARA LITORAL OCCIDENTAL ASTURIANO – CONSULTAR AEMET.")

    def test_sin_consultar_no_hay_filas(self):
        self.assertEqual(formato_gijon._filas_especiales(None, AHORA), ([], [], []))


class HojaCompleta(unittest.TestCase):
    """Todo el recorrido: configuración -> feeds -> hoja -> PDF y Word."""

    def feeds_de_hoy(self):
        """Los mismos avisos, con las horas relativas a ahora para que no dependan del día en que se pasen."""
        ahora = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        ini = (ahora - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        fin = (ahora + timedelta(days=1)).strftime("%Y-%m-%dT22:59:59+00:00")
        env = (ahora - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        caps = {"o": cap_xml("o", env, ini, fin, "naranja", T_OCC, "Litoral occidental asturiano", "633301C"),
                "e": cap_xml("e", env, ini, fin, "amarillo", T_AMARILLO)}
        mapa = {url(n): b for n, b in caps.items()}
        mapa[ac.URL_FEED.format(zona=OCC)] = feed_xml(url("o"))
        mapa[ac.URL_FEED.format(zona=ORI)] = feed_xml(url("e"))
        return mapa

    def hoja(self, avisos):
        return hoja_desde_xml(alta_mar_xml(), costeros=costeros_real_xml(), avisos=avisos)

    def test_los_avisos_salen_bajo_el_titulo_de_cada_idioma(self):
        t = lineas(self.hoja(self.feeds_de_hoy()))
        i_en = t.index("SPECIAL WARNING FOR ASTURIAS COASTAL WATERS:")
        self.assertTrue(t[i_en + 1].startswith("ORANGE WARNING FOR WESTERN ASTURIAS COAST VALID UNTIL "), t[i_en + 1])
        self.assertTrue(t[i_en + 2].startswith("YELLOW WARNING FOR EASTERN ASTURIAS COAST VALID UNTIL "), t[i_en + 2])
        self.assertTrue(t[i_en + 3].startswith("WEATHER FORECAST FOR"), t[i_en + 3])
        i_es = t.index("FENÓMENOS ADVERSOS PARA LAS AGUAS COSTERAS DE ASTURIAS:")
        self.assertTrue(t[i_es + 1].startswith("AVISO NARANJA PARA EL LITORAL OCCIDENTAL ASTURIANO VÁLIDO HASTA LAS "), t[i_es + 1])
        self.assertTrue(t[i_es + 2].startswith("AVISO AMARILLO PARA EL LITORAL ORIENTAL ASTURIANO VÁLIDO HASTA LAS "), t[i_es + 2])

    def test_sin_avisos_vigentes_la_caja_queda_en_blanco_para_escribirla(self):
        b = self.hoja(None)
        i = next(i for i, f in enumerate(b[0]) if f[0] == "G_TIT" and f[1].startswith("SPECIAL WARNING FOR"))
        self.assertEqual([f[0] for f in b[0][i + 1:i + 3]], ["G_VACIA", "G_VACIA"])
        self.assertFalse(boletin_nacional.avisos_especiales_no_disponibles(b))
        self.assertEqual(sum(1 for f in b[0] if f[0] == "G_AVISO"), 2)       # solo los dos avisos de temporal

    def test_si_los_feeds_fallan_se_dice_y_no_se_deja_en_blanco(self):
        b = self.hoja({ac.URL_FEED.format(zona=OCC): OSError("caída"), ac.URL_FEED.format(zona=ORI): OSError("caída")})
        t = lineas(b)
        self.assertIn("SPECIAL WARNING NOT AVAILABLE FOR WESTERN ASTURIAS COAST – CHECK WITH AEMET.", t)
        self.assertIn("AVISO ESPECIAL NO DISPONIBLE PARA LITORAL ORIENTAL ASTURIANO – CONSULTAR AEMET.", t)
        self.assertTrue(boletin_nacional.avisos_especiales_no_disponibles(b))
        self.assertFalse(boletin_nacional.avisos_no_disponibles(b))           # no es el aviso de temporal

    def test_el_motivo_del_fallo_llega_a_la_pantalla_y_no_a_la_hoja(self):
        feeds = {ac.URL_FEED.format(zona=OCC): OSError("HTTP Error 404: Not Found"),
                 ac.URL_FEED.format(zona=ORI): feed_xml("https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_roto.xml")}
        feeds["https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/cap/Z_CAP_roto.xml"] = b"<html>Error</html>"
        b = self.hoja(feeds)
        motivos = boletin_nacional.avisos_especiales_motivos(b)
        self.assertEqual(len(motivos), 2)
        self.assertIn("CAP_AFAZ633301_RSS.xml: HTTP Error 404", motivos[0])
        self.assertIn("Z_CAP_roto.xml", motivos[1])
        pdf, _ = boletin_nacional.generar_pdf_oficial_bytes("CCS_GIJON", b)
        self.assertNotIn("HTTP Error", " ".join(lineas(b)))                    # no sale en el texto de la hoja

    def test_el_revisor_recibe_las_frases_de_los_avisos(self):
        b = self.hoja(self.feeds_de_hoy())
        self.assertIn(T_OCC.upper(), [p[0] for p in boletin_nacional.revisar_traducciones(b)] + [f[1] for f in b[0] if f[0] == "G_PAR"])

    def test_pdf_y_word_con_los_avisos(self):
        b = self.hoja(self.feeds_de_hoy())
        pdf, _ = boletin_nacional.generar_pdf_oficial_bytes("CCS_GIJON", b)
        docx, _ = boletin_nacional.generar_docx_oficial_bytes("CCS_GIJON", b)
        self.assertTrue(pdf.startswith(b"%PDF") and docx[:2] == b"PK")

    def test_el_resto_de_ccs_no_consulta_avisos_costeros(self):
        self.assertIsNone(extractor_ccs.avisos_especiales_ccs({"nombre": "CCS Palma"}))


if __name__ == "__main__":
    unittest.main()
