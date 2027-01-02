"""Mímico del FMS del AW139 para el plan de acción: qué se teclea y en qué tecla.

Solo lleva teclas vistas en el manual del FMS (fabricante, sección 6, búsquedas). Lo que no se ha visto sale como «por confirmar»: no se supone.
Hoy está completa la página del cuadro expansivo; de las otras tres se sabe con qué tecla se entra.
"""
import re
from dataclasses import dataclass

import numpy as np

from .geo import a_plano

MENU = {"SS": ("1L", "SQUARE"), "VS": ("2L", "SECTOR"), "CS": ("3L", "LADDER"), "PS": ("4L", "PARALLEL")}
PASO_MN = 0.1          # la pantalla enseña décimas de milla y de minuto


def lo_lleva(unidad):
    return unidad.tipo == "helicoptero" and bool(re.search(r"\bA[WB] ?-?139\b", unidad.nombre, re.I))


def en_plan(unidad):
    return lo_lleva(unidad) and unidad.patron in MENU


@dataclass(frozen=True)
class Pagina:
    titulo: str
    teclas: dict           # {"1L": (rótulo, valor)}
    elegida: str = ""      # la que se pulsa


def _posicion(lat, lon):
    def uno(v, letras, cifras):
        d = round(abs(v) * 600)
        return f"{letras[int(v < 0)]}{d // 600:0{cifras}d}°{d % 600 / 10:04.1f}"
    return f"{uno(lat, 'NS', 2)} {uno(lon, 'EW', 3)}"


def _mn(v):
    return max(PASO_MN, round(v, 1))


def pagina(u):
    """La página del patrón, rellena; None si aún no se sabe cómo es."""
    if u.patron != "SS":
        return None
    p = np.array(u.puntos, float)
    x, y = a_plano(p[:, 0], p[:, 1], *p[0])
    primero = float(np.hypot(x[1], y[1]))
    r = np.arctan2(x[1], y[1])
    lado = max(np.abs(x * np.sin(r) + y * np.cos(r)).max(), np.abs(x * np.cos(r) - y * np.sin(r)).max())     # del comienzo al borde, en los ejes del cuadro
    return Pagina("SQUARE SEARCH", {
        "1L": ("START POS", _posicion(*p[0])), "2L": ("TURN DIR", "RIGHT"), "2R": ("INIT TRK", f"{round(np.degrees(r)) % 360:03d}°"),
        "3L": ("SPACE", f"{_mn(u.separacion_mn):.1f}NM"), "3R": ("INIT LEN", f"{_mn(primero):.1f}NM"),
        "4L": ("SPEED", f"{u.busqueda_kt:.0f}"), "4R": ("MAX RADIUS", f"{_mn(lado):.1f}NM"),
        "6L": ("", "◁CLEAR"), "6R": ("", "ACTIVATE▷")}, "6R")


def avisos(u):
    """Lo que cambia al teclear décimas; va con los demás avisos de la unidad."""
    coma = lambda v, d=2: f"{v:.{d}f}".replace(".", ",")
    x = []
    s = _mn(u.separacion_mn)
    if abs(s - u.separacion_mn) > 0.05 * u.separacion_mn:
        x.append(f"FMS: separación calculada de {coma(u.separacion_mn, 3 if u.separacion_mn < 0.1 else 2)} mn; con las décimas de la pantalla, {coma(s, 1)} mn: la cobertura pasa de {coma(u.cobertura, 1)} a {coma(u.barrido_mn / s, 1)}")
    return x
