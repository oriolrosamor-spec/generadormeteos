"""Pines del mapa: python -m unittest discover tests

La app dibuja el mapa con st_folium, que genera su propio script de Leaflet a partir de folium y
no incluye la llamada setIcon: un folium.Marker(icon=...) acaba con el pin por defecto de Leaflet,
que se ve como una imagen rota. Estos tests miran el script que genera st_folium, no el HTML de folium.
"""
import re
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

import folium
from streamlit_folium import generate_leaflet_string

from services.pines_mapa import PIN_COLORES, PIN_SIMBOLOS, PinCCS, pin_html


def script_de(*pines):
    m = folium.Map(location=[36.0, -5.5], zoom_start=5, tiles="OpenStreetMap")
    for i, (color, simbolo) in enumerate(pines):
        PinCCS([36 + i, -5.5], color, simbolo, popup=folium.Popup(f"<b>CCS {i}</b>", max_width=270), tooltip=f"CCS {i}").add_to(m)
    return generate_leaflet_string(m)


class PinesDelMapa(unittest.TestCase):
    def test_el_icono_va_dentro_del_marcador_en_el_script_de_st_folium(self):
        s = script_de(("red", "aviso"), ("orange", "ancla"), ("gray", "ancla"))
        self.assertEqual(s.count("= L.marker("), 3)
        self.assertEqual(s.count('"icon": L.divIcon('), 3)        # sin esto, el pin queda como el de Leaflet por defecto

    def test_conserva_popup_y_tooltip(self):
        s = script_de(("red", "aviso"), ("gray", "ancla"))
        self.assertEqual((s.count(".bindPopup("), s.count(".bindTooltip(")), (2, 2))

    def test_los_pines_no_cargan_nada_de_fuera(self):
        for color in PIN_COLORES:
            for simbolo in PIN_SIMBOLOS:
                h = pin_html(color, simbolo)
                self.assertNotRegex(h, r"<img|https?://|url\(")
                self.assertIn(PIN_COLORES[color], h)

    def test_el_aviso_es_rojo_con_triangulo_y_el_resto_lleva_ancla(self):
        self.assertIn("M12 2.5 22.5 21h-21z", pin_html("red", "aviso"))
        self.assertIn("M12 7.2V21", pin_html("orange", "ancla"))

    def test_la_app_usa_PinCCS_y_no_los_iconos_de_folium(self):
        codigo = "\n".join(l.split("#")[0] for l in (AQUI.parent / "app.py").read_text(encoding="utf-8").splitlines())
        self.assertIn("PinCCS(", codigo)
        self.assertNotRegex(codigo, r"folium\.Icon\(|folium\.Marker\(|folium\.DivIcon\(|folium\.CustomIcon\(")


if __name__ == "__main__":
    unittest.main()
