"""La hoja de Gijón con XML de AEMET simulados: python -m unittest discover tests

La estructura del XML de alta mar (FQNT42MM) es la real: <origen> con elaborado/inicio/fin,
<prediccion> con inicio/fin y una <zona id nombre> con su <texto> por zona. El texto de
Cantábrico (id 9109) es el del 31/12/2026.
"""
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from services import boletin_nacional, extractor_ccs
from services.formato_gijon import construir_hoja_gijon

CANTABRICO = ("W o NW 6 o 7, localmente 8 en el sur, arreciando a W 8 o 9 de madrugada. Gruesa o muy gruesa, "
              "aumentando a arbolada de madrugada. Mar de fondo del NW de 4 a 5 m aumentando a 5 a 7 m. Aguaceros.")
ASTURIAS = ("Componente W 5 o 6, arreciando pronto a 6 o 7, localmente 8 mar adentro, amainando a W 5 o 6 por la tarde. "
            "Aguaceros. Ocasionalmente regular. Fuerte marejada o gruesa, aumentando a muy gruesa mar adentro. "
            "Mar de fondo del NW de 2 a 3 m, aumentando a 3 a 4 m de madrugada y a 5 a 6 m por la mañana.")
TARIFA_2 = "Tarifa 2 (Avisos + Alta Mar + Costero)"
TARIFA_1 = "Tarifa 1 (Avisos + Costero)"


def alta_mar_xml(inicio="2026-12-31T08:00:00", fin="2027-01-01T08:00:00", con_fin=True, fin_en_origen=True):
    tag = lambda n, v: f"<{n}>{v}</{n}>" if con_fin else ""
    return f"""<root xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" id="FQNT42" nombre="Zonas del Atlántico al norte de 30N">
<origen><productor>Agencia Estatal de Meteorología - AEMET - Gobierno de España</productor>
<elaborado>{inicio}</elaborado><inicio>{inicio}</inicio>{tag("fin", fin) if fin_en_origen else ""}</origen>
<situacion id="S901"><inicio>{inicio}</inicio>{tag("fin", fin)}<texto>Borrasca en el norte de Gran Bretaña 980.</texto></situacion>
<prediccion><inicio>{inicio}</inicio>{tag("fin", fin)}
<zona id="9101" nombre="Gran Sol"><texto>W o NW 7 o 8, amainando a 6 o 7 por la tarde. Muy gruesa o arbolada. Aguaceros.</texto></zona>
<zona id="9109" nombre="Cantábrico"><texto>{CANTABRICO}</texto></zona>
<zona id="9110" nombre="Azores"><texto>E o SE 3 a 5, rolando a Componente S. Marejadilla o marejada. Lluvias.</texto></zona>
</prediccion></root>"""


COSTEROS_XML = f"""<root id="FQXX41"><origen><elaborado>2026-12-31T08:00:00</elaborado></origen>
<prediccion><zona id="8001" nombre="Aguas costeras de Asturias"><texto>{ASTURIAS}</texto></zona></prediccion></root>"""
AVISOS_XML = '<root id="WONT40"><origen><elaborado>2026-12-31T08:00:00</elaborado></origen></root>'


ASTURIAS_REAL = ("Oeste de Lastres: Componente W 5 o 6 arreciando a SW 6 o 7, principalmente mar adentro, al avanzar la "
                 "noche. Marejada o fuerte marejada aumentando a gruesa mar adentro a partir de la madrugada. Este de "
                 "Lastres: Componente W 5 o 6 arreciando a 7 mar adentro. Fuerte marejada o gruesa. Ambas zonas: Mar de "
                 "fondo del NW de 5 a 6 m aumentando ocasionalmente a 6 a 7 m mar adentro durante la tarde y noche pero "
                 "disminuyendo a 4 o 5 al avanzar la madrugada. Aguaceros.")
TENDENCIA_REAL = ("Se esperan condiciones de aviso en: Aguas costeras de Asturias, Aguas costeras de Bizkaia, "
                  "Aguas costeras de Cantabria, Aguas costeras de Gipuzkoa")


def costeros_real_xml(fin="2027-01-01T12:00:00", tendencia=TENDENCIA_REAL):
    """FQXX41MM con la estructura real del 31/12/2026: avisos, situación, cuatro zonas con subzona y tendencia."""
    zona = lambda zid, nombre, texto: (f'<zona id="{zid}" nombre="{nombre}"><subzona id="{zid}" nombre="{nombre}">'
                                       f"<texto>{texto}</texto></subzona></zona>")
    tend = f"<tendencia><inicio>{fin}</inicio><fin>{fin}</fin><texto>{tendencia}</texto></tendencia>" if tendencia else ""
    return f"""<root id="FQXX41" nombre="Boletín meteorológico y marino para las zonas costeras de las Comunidades Autónomas de Asturias, Cantabria y País Vasco.">
<origen><elaborado>2026-12-31T12:00:00</elaborado><inicio>2026-12-31T12:00:00</inicio><fin>{fin}</fin></origen>
<aviso id="A801" nombre="Avisos para Asturias, Cantabria y País Vasco"><inicio>2026-12-31T12:00:00</inicio><fin>{fin}</fin>
<texto>Mar combinada del noroeste de 5 a 6 m aumentando temporalmente a 6 a 7 m, principalmente mar adentro.</texto></aviso>
<situacion id="S801"><texto>Borrasca al N de Escocia, 980.</texto></situacion>
<prediccion><inicio>2026-12-31T12:00:00</inicio><fin>{fin}</fin>
{zona("8033010", "Aguas costeras de Asturias", ASTURIAS_REAL)}
{zona("8063910", "Aguas costeras de Cantabria", "W o NW 6 o 7, ocasionalmente 8. Principalmente gruesa o muy gruesa. Aguaceros.")}
{zona("8154810", "Aguas costeras de Bizkaia", "W o NW 6 o 7. Principalmente gruesa o muy gruesa. Aguaceros.")}
{zona("8152010", "Aguas costeras de Gipuzkoa", "W o NW 6 o 7. Principalmente gruesa o muy gruesa. Aguaceros.")}
</prediccion>{tend}</root>"""


def falso_fetch(alta_mar, costeros=None):
    def fetch(nombre):
        if nombre.startswith("FQNT"):
            if alta_mar is None:
                raise OSError("sin red")
            return ET.fromstring(alta_mar)
        if nombre.startswith("FQXX"):
            return ET.fromstring(costeros or COSTEROS_XML)
        return ET.fromstring(AVISOS_XML)
    return fetch


def config_gijon():
    with open(AQUI.parent / "data" / "ccs_config.json", encoding="utf-8") as f:
        return json.load(f)["CCS_GIJON"]


def lineas(boletin):
    return [f"{a} {b}".strip() if t == "G_CAMPO" else (a or b) for t, a, b, _ in boletin[0]
            if t in ("G_TIT", "G_CAMPO", "G_LINEA", "G_AVISO", "G_NOTA")]


FEED_VACIO = (b'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Avisos</title></channel></rss>')


def falso_fetch_bytes(avisos=None):
    """Descarga de los feeds y XML CAP de avisos costeros. Por defecto, feeds sin avisos (así
    ningún test sale a la red); avisos: {url: bytes | Exception} para cambiarlo."""
    from services.avisos_costeros import URL_FEED
    respuestas = {URL_FEED.format(zona=z["id"]): FEED_VACIO for z in config_gijon()["avisos_costeros"]}
    respuestas.update(avisos or {})

    def fetch(url):
        r = respuestas.get(url, OSError("sin red"))
        if isinstance(r, Exception):
            raise r
        return r
    return fetch


def hoja_desde_xml(alta_mar, tarifa=TARIFA_2, costeros=None, avisos=None):
    with mock.patch.object(extractor_ccs, "fetch_parsed_xml", falso_fetch(alta_mar, costeros)), \
            mock.patch.object(extractor_ccs, "fetch_bytes", falso_fetch_bytes(avisos)):
        return boletin_nacional.construir_boletin("CCS_GIJON", config_gijon(), ["09:00", "21:00"], tarifa)


class FinDeLaPrediccion(unittest.TestCase):
    def fin(self, xml):
        with mock.patch.object(extractor_ccs, "fetch_parsed_xml", falso_fetch(xml)):
            return extractor_ccs.fin_prediccion("FQNT42MM.xml")

    def test_lee_prediccion_fin(self):
        self.assertEqual(self.fin(alta_mar_xml()), datetime(2027, 1, 1, 8, 0))

    def test_sin_prediccion_fin_usa_origen_fin(self):
        xml = alta_mar_xml().replace("<fin>2027-01-01T08:00:00</fin>", "<fin>2027-01-01T20:00:00</fin>", 1)
        xml = xml.replace('<prediccion><inicio>2026-12-31T08:00:00</inicio><fin>2027-01-01T08:00:00</fin>',
                          "<prediccion><inicio>2026-12-31T08:00:00</inicio>")
        self.assertEqual(self.fin(xml), datetime(2027, 1, 1, 20, 0))

    def test_sin_etiqueta_o_sin_xml_no_inventa(self):
        self.assertIsNone(self.fin(alta_mar_xml(con_fin=False)))
        self.assertIsNone(self.fin(None))
        self.assertIsNone(self.fin(alta_mar_xml(fin="no es una fecha")))


class HojaConXml(unittest.TestCase):
    def setUp(self):
        manana = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
        self.xml = alta_mar_xml(fin=f"{manana}T08:00:00")

    def test_la_validez_sale_del_xml(self):
        textos = lineas(hoja_desde_xml(self.xml))
        self.assertIn("WEATHER FORECAST FOR CANTÁBRICO VALID UNTIL TOMORROW AT 08:00 HOURS UTC", textos)
        self.assertIn("PREDICCIÓN METEOROLÓGICA PARA EL CANTÁBRICO VÁLIDA HASTA LAS 08:00 HORAS UTC DE MAÑANA", textos)

    def test_cantabrico_con_su_texto_real(self):
        textos = lineas(hoja_desde_xml(self.xml))
        i = textos.index("WEATHER FORECAST FOR CANTÁBRICO VALID UNTIL TOMORROW AT 08:00 HOURS UTC")
        self.assertEqual(textos[i + 1], "WIND: W OR NW 6-7 LOCALLY 8 IN THE SOUTH INCREASING TO W 8-9 IN THE EARLY MORNING")
        self.assertEqual(textos[i + 2], "WEATHER: SHOWERS")
        self.assertEqual(textos[i + 3], "VISIBILITY:")  # el texto no habla de visibilidad: queda en blanco
        self.assertEqual(textos[i + 4], "SEA STATE: ROUGH OR VERY ROUGH INCREASING TO HIGH IN THE EARLY MORNING")
        self.assertEqual(textos[i + 5], "SWELL FROM: NW 4-5 MTS INCREASING TO 5-7 MTS")
        j = textos.index("PREDICCIÓN METEOROLÓGICA PARA EL CANTÁBRICO VÁLIDA HASTA LAS 08:00 HORAS UTC DE MAÑANA")
        self.assertEqual(textos[j + 1], "VIENTO: W O NW 6-7 LOCALMENTE 8 EN EL SUR ARRECIANDO A W 8-9 DE MADRUGADA")
        self.assertEqual(textos[j + 2], "ESTADO DEL TIEMPO: AGUACEROS")
        self.assertEqual(textos[j + 4], "ESTADO DE LA MAR: GRUESA O MUY GRUESA AUMENTANDO A ARBOLADA DE MADRUGADA")
        self.assertEqual(textos[j + 5], "MAR TENDIDA DEL: NW 4-5 MTS AUMENTANDO A 5-7 MTS")

    def test_la_costera_sigue_con_su_hora_de_la_configuracion(self):
        textos = lineas(hoja_desde_xml(self.xml))
        self.assertIn("WEATHER FORECAST FOR ASTURIAS COASTAL WATERS VALID UNTIL TOMORROW AT 19:00 HOURS UTC", textos)
        self.assertIn("WIND: W'LY 5-6 INCREASING SOON TO 6-7 LOCALLY 8 OFFSHORE DECREASING TO W 5-6 IN THE AFTERNOON", textos)

    def test_xml_sin_fin_deja_el_titulo_sin_hora(self):
        textos = lineas(hoja_desde_xml(alta_mar_xml(con_fin=False)))
        self.assertIn("WEATHER FORECAST FOR CANTÁBRICO", textos)
        self.assertFalse([t for t in textos if "CANTÁBRICO VALID" in t or "CANTÁBRICO VÁLIDA" in t])

    def test_xml_de_alta_mar_caido(self):
        textos = lineas(hoja_desde_xml(None))
        self.assertIn("HIGH SEA FORECAST NOT AVAILABLE – CHECK WITH AEMET.", textos)

    def test_tarifa_1_no_lleva_alta_mar(self):
        textos = lineas(hoja_desde_xml(self.xml, tarifa=TARIFA_1))
        self.assertFalse([t for t in textos if "CANTÁBRICO" in t])

    def test_los_documentos_salen_con_la_validez(self):
        b = hoja_desde_xml(self.xml)
        pdf, _ = boletin_nacional.generar_pdf_oficial_bytes("CCS_GIJON", b)
        docx, _ = boletin_nacional.generar_docx_oficial_bytes("CCS_GIJON", b)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertTrue(docx.startswith(b"PK"))
        self.assertEqual(boletin_nacional.revisar_traducciones(b), [])


class CosterosReales(unittest.TestCase):
    """El XML costero real: cuatro zonas, subzonas dentro del texto de Asturias y tendencia de varias zonas."""

    def hoja(self, **kw):
        return hoja_desde_xml(alta_mar_xml(), costeros=costeros_real_xml(**kw))

    def test_solo_asturias(self):
        textos = " | ".join(lineas(self.hoja()))
        self.assertIn("ASTURIAS", textos)
        for otra in ("CANTABRIA", "BIZKAIA", "GIPUZKOA"):
            self.assertNotIn(otra, textos)

    def test_las_subzonas_se_conservan_en_cada_campo(self):
        textos = lineas(self.hoja())
        self.assertIn("VIENTO: OESTE DE LASTRES: COMP. W 5-6 ARRECIANDO A SW 6-7 PRINCIPALMENTE MAR ADENTRO AL AVANZAR LA NOCHE\n"
                      "ESTE DE LASTRES: COMP. W 5-6 ARRECIANDO A 7 MAR ADENTRO", textos)
        self.assertIn("WIND: W OF LASTRES: W'LY 5-6 INCREASING TO SW 6-7 MAINLY OFFSHORE DURING THE NIGHT\n"
                      "E OF LASTRES: W'LY 5-6 INCREASING TO 7 OFFSHORE", textos)
        self.assertIn("ESTADO DE LA MAR: OESTE DE LASTRES: MAREJADA O F. MAREJADA AUMENTANDO A GRUESA MAR ADENTRO A PARTIR DE LA "
                      "MADRUGADA\nESTE DE LASTRES: F. MAREJADA O GRUESA", textos)

    def test_ambas_zonas_no_se_rotula(self):
        textos = lineas(self.hoja())
        self.assertIn("ESTADO DEL TIEMPO: AGUACEROS", textos)
        self.assertTrue(any(t.startswith("MAR TENDIDA DEL: NW 5-6 MTS AUMENTANDO OCASIONALMENTE A 6-7 MTS") for t in textos))
        self.assertFalse([t for t in textos if "AMBAS ZONAS" in t])

    def test_ninguna_frase_sin_colocar(self):
        b = self.hoja()
        self.assertEqual([f for f in b[0] if f[0] == "G_PAR" and not f[2]], [])

    def test_validez_costera_del_xml_en_utc(self):
        # 12:00 hora oficial: 11:00 UTC en invierno y 10:00 UTC en verano
        with mock.patch.object(extractor_ccs, "fetch_parsed_xml", falso_fetch(None, costeros_real_xml("2027-01-01T12:00:00"))):
            self.assertEqual(extractor_ccs.fin_prediccion("FQXX41MM.xml", "Europe/Madrid"), datetime(2027, 1, 1, 11, 0))
            self.assertEqual(extractor_ccs.fin_prediccion("FQXX41MM.xml"), datetime(2027, 1, 1, 12, 0))
        with mock.patch.object(extractor_ccs, "fetch_parsed_xml", falso_fetch(None, costeros_real_xml("2027-07-01T12:00:00"))):
            self.assertEqual(extractor_ccs.fin_prediccion("FQXX41MM.xml", "Europe/Madrid"), datetime(2027, 7, 1, 10, 0))

    def test_titulo_con_la_validez_de_la_hoja_a_las_19_utc(self):
        textos = lineas(self.hoja())
        self.assertTrue(any(t.startswith("WEATHER FORECAST FOR ASTURIAS COASTAL WATERS VALID UNTIL") and t.endswith("AT 19:00 HOURS UTC")
                            for t in textos), textos)
        self.assertTrue(any(t.startswith("PREDICCIÓN PARA AGUAS COSTERAS DE ASTURIAS VÁLIDA HASTA LAS 19:00 HORAS UTC")
                            for t in textos), textos)
        self.assertFalse([t for t in textos if "11:00 HOURS UTC" in t or "11:00 HORAS UTC" in t])

    def test_sin_hora_fija_en_la_configuracion_se_usa_la_del_xml(self):
        info = {k: v for k, v in config_gijon().items() if k != "validez_costeros_utc"}
        with mock.patch.object(extractor_ccs, "fetch_parsed_xml", falso_fetch(alta_mar_xml(), costeros_real_xml())), \
                mock.patch.object(extractor_ccs, "fetch_bytes", falso_fetch_bytes(None)):
            b = boletin_nacional.construir_boletin("CCS_GIJON", info, ["09:00", "21:00"], TARIFA_2)
        self.assertTrue(any(t.startswith("WEATHER FORECAST FOR ASTURIAS COASTAL WATERS VALID UNTIL") and t.endswith("AT 11:00 HOURS UTC")
                            for t in lineas(b)))

    def test_tendencia_solo_de_asturias(self):
        textos = lineas(self.hoja())
        i = textos.index("TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS")
        self.assertEqual(textos[i + 1], "SE ESPERAN CONDICIONES DE AVISO EN: AGUAS COSTERAS DE ASTURIAS")

    def test_tendencia_sin_asturias(self):
        t = "Se esperan condiciones de aviso en: Aguas costeras de Bizkaia, Aguas costeras de Gipuzkoa"
        textos = lineas(self.hoja(tendencia=t))
        i = textos.index("TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS")
        self.assertEqual(textos[i + 1], "NO SE ESPERAN CONDICIONES DE AVISO EN AGUAS COSTERAS DE ASTURIAS")

    def test_tendencia_de_otra_formula_va_tal_cual(self):
        textos = lineas(self.hoja(tendencia="No se esperan condiciones de aviso en ninguna zona."))
        i = textos.index("TENDENCIA DE LOS AVISOS PARA LAS SIGUIENTES 24 HORAS")
        self.assertEqual(textos[i + 1], "NO SE ESPERAN CONDICIONES DE AVISO EN NINGUNA ZONA")

    def test_sin_tendencia_queda_la_caja_en_blanco(self):
        from services.formato_gijon import _filas_palma
        con = sum(1 for f in _filas_palma(self.hoja()[0]) if f[0] == "hueco")
        sin = sum(1 for f in _filas_palma(self.hoja(tendencia="")[0]) if f[0] == "hueco")
        self.assertEqual((con, sin), (2, 3))  # los dos avisos especiales y, sin XML, también la tendencia

    def test_los_documentos_salen(self):
        b = self.hoja()
        self.assertTrue(boletin_nacional.generar_pdf_oficial_bytes("CCS_GIJON", b)[0].startswith(b"%PDF"))
        self.assertTrue(boletin_nacional.generar_docx_oficial_bytes("CCS_GIJON", b)[0].startswith(b"PK"))


class DiaDeLaValidez(unittest.TestCase):
    """«hoy», «mañana» o la fecha, según el día en que se emite."""

    def titulo(self, fin, ahora):
        b = construir_hoja_gijon(config_gijon(), ["09:00", "21:00"], TARIFA_2, "261231", "METEO1", "09:00",
                                 "TODAY AT 21:00 HOURS UTC", "HOY A LAS 21:00 HORAS UTC", [], [],
                                 [("9109", "CANTÁBRICO HSA", "AM CANTÁBRICO:")], {"9109": {"raw": CANTABRICO.upper()}},
                                 [], {}, fin_altamar=fin, ahora_utc=ahora)
        return [t for t in lineas((b[0], "", "")) if "CANTÁBRICO" in t][:2]

    def test_manana(self):
        en, es = self.titulo(datetime(2027, 1, 1, 8, 0), datetime(2026, 12, 31, 9, 0))
        self.assertTrue(en.endswith("VALID UNTIL TOMORROW AT 08:00 HOURS UTC"), en)
        self.assertTrue(es.endswith("VÁLIDA HASTA LAS 08:00 HORAS UTC DE MAÑANA"), es)

    def test_hoy(self):
        en, es = self.titulo(datetime(2026, 12, 31, 20, 0), datetime(2026, 12, 31, 9, 0))
        self.assertTrue(en.endswith("VALID UNTIL TODAY AT 20:00 HOURS UTC"), en)
        self.assertTrue(es.endswith("VÁLIDA HASTA LAS 20:00 HORAS UTC DE HOY"), es)

    def test_otra_fecha(self):
        en, es = self.titulo(datetime(2027, 1, 2, 8, 0), datetime(2026, 12, 31, 9, 0))
        self.assertTrue(en.endswith("VALID UNTIL 02/01 AT 08:00 HOURS UTC"), en)
        self.assertTrue(es.endswith("VÁLIDA HASTA LAS 08:00 HORAS UTC DEL 02/01"), es)


if __name__ == "__main__":
    unittest.main()
