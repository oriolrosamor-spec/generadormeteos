"""Pines del mapa de los CCS, dibujados con HTML y SVG dentro de la propia página.

Los pines de folium.Icon cargan imagen e iconos desde servidores externos y, además, st_folium
(streamlit-folium) no traslada al navegador la llamada que pone el icono (setIcon): el marcador se
queda con el pin por defecto de Leaflet, que se ve como una imagen rota («Marker»). Aquí el icono
va dentro de las opciones del propio marcador (L.marker(pos, {icon: L.divIcon(...)})), que es lo
que sí llega, y no necesita ninguna imagen.
"""
from __future__ import annotations

import json

import folium
from jinja2 import Template

PIN_COLORES = {"red": "#D33D2A", "orange": "#F69730", "gray": "#8C8C8C"}
PIN_SIMBOLOS = {
    "aviso": '<svg width="16" height="16" viewBox="0 0 24 24"><path d="M12 2.5 22.5 21h-21z" fill="#fff"/>'
             '<path d="M12 9v5.5" stroke="{c}" stroke-width="2.4" stroke-linecap="round"/>'
             '<circle cx="12" cy="17.6" r="1.4" fill="{c}"/></svg>',
    "ancla": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5" r="2.2"/>'
             '<path d="M12 7.2V21M8 11h8M4.5 15c.4 3.6 3.6 6 7.5 6s7.1-2.4 7.5-6"/></svg>',
}


def pin_html(color: str, simbolo: str) -> str:
    c = PIN_COLORES.get(color, PIN_COLORES["gray"])
    svg = PIN_SIMBOLOS[simbolo].replace("{c}", c)
    return (
        f"<div style='width:30px;height:30px;box-sizing:border-box;border-radius:50% 50% 50% 0;"
        f"background:{c};border:2px solid #fff;box-shadow:0 2px 5px rgba(0,0,0,.55);"
        f"transform:rotate(-45deg);display:flex;align-items:center;justify-content:center;'>"
        f"<div style='transform:rotate(45deg);display:flex;'>{svg}</div></div>"
    )


class PinCCS(folium.Marker):
    """Marcador con pin propio. Se usa como folium.Marker (popup, tooltip) pero sin folium.Icon."""

    _template = Template(
        """
        {% macro script(this, kwargs) %}
        var {{ this.get_name() }} = L.marker(
            {{ this.location|tojson }},
            {"icon": L.divIcon({{ this.pin_opciones|safe }})}
        ).addTo({{ this._parent.get_name() }});
        {% endmacro %}
        """
    )

    def __init__(self, location, color: str, simbolo: str, **kwargs):
        super().__init__(location, **kwargs)
        self.pin_opciones = json.dumps(
            {"html": pin_html(color, simbolo), "iconSize": [30, 30], "iconAnchor": [15, 36], "className": "ccs-pin"})
