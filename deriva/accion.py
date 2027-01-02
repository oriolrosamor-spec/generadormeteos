"""SAR Action en PDF: una hoja general y un plan de acción por unidad, con el estilo del Libro de Tareas del CCS Palma.

Lo que el motor no sabe (canales, coordinación, alturas...) lo escribe quien coordina; si falta, sale «Por rellenar».
"""
import os
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from . import fms
from . import supervivencia as frio_
from .geo import a_geo, a_plano, rumbo, texto_posicion
from .informe import HORA, _horas, _n, _pct, local
from .patrones import DE_AREA, NOMBRES
from .sol import aviso_de_frente, de_frente, orto_ocaso, sol
from .unidades import AEREAS, TIPOS, _tierra

NAVY, TEAL, MORADO, ROJO = ("#1f2a6b", "#131a4c", "#e9ebf7"), ("#17636a", "#0a393f", "#e4f1f2"), ("#4b3a86", "#2a1f55", "#ece9f6"), ("#8e2c20", "#59160e", "#fbece8")
NARANJA, MELOCOTON, LINEA, GRIS, HUECO = "#e8731a", "#ffb27a", "#c9cdd9", "#5b6273", "#fff0dc"
TIPO = {"helicoptero": (ROJO, "Helicopter"), "avion": (ROJO, "Aircraft"), "salvamar": (TEAL, "Rescue craft"), "guardamar": (MORADO, "Patrol vessel"),
        "remolcador": (MORADO, "Rescue vessel"), "lancha": (TEAL, "Inshore rescue craft")}
A4, MARGEN, BANDA = (595.28, 841.89), 45, 128
ANCHO = A4[0] - 2 * MARGEN
FALTA = "Por rellenar"
VERDE = "#3df07a"           # las letras del mímico del FMS


@dataclass(frozen=True)
class Caso:
    """Horas UTC sin zona. `campos`: lo que escribe quien coordina."""
    nombre: str
    objeto: str
    lkp: tuple
    inicio: datetime
    aviso: datetime
    instante: datetime
    zona: dict                     # nombre, vertices, largo, ancho, eje, area, poc
    poc: float
    pos: float
    campos: dict = field(default_factory=dict)
    simulacion: bool = True
    hasta: tuple | None = None     # si es una derrota: final y hora de la última noticia
    ultima: datetime | None = None
    frio: object = None            # supervivencia.Frio, si es persona en el agua
    version: int = 1
    actualizado: datetime | None = None
    cambios: tuple = ()            # respecto a la versión anterior


@dataclass(frozen=True)
class Unidad:
    nombre: str
    tipo: str
    base: str
    altura_m: float
    horas: tuple                   # salida, entrada, fin y regreso
    puntos: tuple
    vertices: tuple
    busqueda_kt: float
    separacion_mn: float
    barrido_mn: float
    cobertura: float
    area_mn2: float
    poc: float
    pod: float
    pos: float
    avisos: tuple = ()
    sol: tuple = ()                # (altura, azimut) a media búsqueda
    tiempo: tuple = ()             # (hora, viento desde, kt, corriente hacia, kt)
    deriva: tuple | None = None    # (mn, hacia) del centro de la probabilidad mientras busca
    en_curso: bool = False         # ya estaba fuera de base al actualizar: la primera hora es la del cambio de zona
    cambios: tuple = ()
    patron: str = "PS"
    medida: str = ""               # lo que define la traza, si no son tramos de una zona
    equipo: str = ""               # sistemas operativos y los que no

    def __post_init__(self):
        if self.tipo not in TIPOS:
            raise ValueError(f"{self.nombre}: tipo de unidad desconocido")
        if len(self.puntos) < 2 or len(self.vertices) < 3 or list(self.horas) != sorted(self.horas):
            raise ValueError(f"{self.nombre}: el plan de esa unidad está incompleto, vuelve a desplegar")

    @property
    def aerea(self):
        return self.tipo in AEREAS

    @property
    def tramos(self):
        """(cuántos, millas de cada uno, rumbo del primero)."""
        p = np.array(self.puntos[:2], float)
        x, y = a_plano(p[:, 0], p[:, 1], *p[0])
        return len(self.puntos) // 2, float(np.hypot(x[1] - x[0], y[1] - y[0])), float(rumbo(x[1] - x[0], y[1] - y[0]))


# ---------- Costa y curvas ----------

def _costa(lat0, lon0, ancho_mn, alto_mn, paso, curvas=()):
    """(contornos de tierra, [contornos a cada distancia de `curvas`]) en millas desde el centro."""
    from contourpy import contour_generator
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    x, y = np.arange(-ancho_mn / 2 - 3 * paso, ancho_mn / 2 + 4 * paso, paso), np.arange(-alto_mn / 2 - 3 * paso, alto_mn / 2 + 4 * paso, paso)
    xx, yy = np.meshgrid(x, y)
    la, lo = a_geo(xx.ravel(), yy.ravel(), lat0, lon0)
    t = _tierra(la, lo).reshape(xx.shape)
    suave = gaussian_filter(t.astype(float), 0.8)
    # Un marco de agua cierra los contornos que se salen; el recorte lo pone el dibujo.
    suave[[0, -1]] = suave[:, [0, -1]] = 0
    tierra = contour_generator(x, y, suave).lines(0.5)
    if not t.any():
        return [], [[] for _ in curvas]
    lejos = gaussian_filter(distance_transform_edt(~t) * paso, 2)
    g = contour_generator(x, y, lejos)
    return tierra, [g.lines(c) for c in curvas]


# ---------- Papel ----------

def _fuentes():
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if "Inter" in pdfmetrics.getRegisteredFontNames():
        return
    for nombre, fichero in (("Inter", "Regular"), ("Inter-Bold", "Bold"), ("Inter-Italic", "Italic")):
        pdfmetrics.registerFont(TTFont(nombre, str(Path(__file__).parent / "fuentes" / f"Inter-{fichero}.ttf")))
    for negrita, cursiva, nombre in ((0, 0, "Inter"), (1, 0, "Inter-Bold"), (0, 1, "Inter-Italic"), (1, 1, "Inter-Bold")):
        addMapping("Inter", negrita, cursiva, nombre)


def _est(tam=8.6, alto=None, color="#1c1c1c", fuente="Inter", **k):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    return ParagraphStyle("x", fontName=fuente, fontSize=tam, leading=alto or tam * 1.32, textColor=HexColor(color), **k)


def _p(texto, *a, **k):
    from reportlab.platypus import Paragraph
    return Paragraph(escape(str(texto)).replace("\n", "<br/>"), _est(*a, **k))


def _tabla(filas, anchos, estilo=()):
    from reportlab.platypus import Table
    t = Table(filas, colWidths=anchos)
    t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4), *estilo])
    return t


def _sin_margen(filas, anchos):
    return _tabla(filas, anchos, [(f"{x}PADDING", (0, 0), (-1, -1), 0) for x in ("LEFT", "RIGHT", "TOP", "BOTTOM")])


def _titulo(numero, texto, ingles, color, ancho=ANCHO):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Spacer
    t = _tabla([["", _p(numero, 12 if numero < 10 else 8.4, 14, MELOCOTON, "Inter-Bold"), _p(texto, 10, 14, "#ffffff", "Inter-Bold")]], [5, 22, ancho - 27],
               [("BACKGROUND", (0, 0), (0, 0), HexColor(NARANJA)), ("BACKGROUND", (1, 0), (-1, 0), HexColor(color[0])), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])
    return _sin_margen([[[Spacer(1, 6), t, _p(ingles, 7.2, 10, GRIS, "Inter-Italic"), Spacer(1, 2)]]], [ancho])


def _datos(filas, color, ancho=ANCHO, parte=0.34):
    """Etiqueta en color y valor. Lo que falta, resaltado."""
    from reportlab.lib.colors import HexColor
    falta = [i for i, (_, v) in enumerate(filas) if v.startswith(FALTA)]
    return _tabla([[_p(a, 8.2, None, color[0], "Inter-Bold"), _p(b)] for a, b in filas], [ancho * parte, ancho * (1 - parte)],
                  [("LINEBELOW", (0, 0), (-1, -1), 0.5, HexColor(LINEA)), ("BACKGROUND", (0, 0), (0, -1), HexColor(color[2])),
                   *[("BACKGROUND", (1, i), (1, i), HexColor(HUECO)) for i in falta]])


def _fichas(cuatro):
    """Las cuatro fichas de colores: hora en grande y qué pasa."""
    from reportlab.lib.colors import HexColor
    hueco = 6
    a = (ANCHO - 3 * hueco) / 4
    fila, anchos, estilo = [], [], []
    for i, ((grande, nombre, ingles), color) in enumerate(zip(cuatro, (NAVY, TEAL, MORADO, ROJO))):
        if i:
            fila.append("")
            anchos.append(hueco)
        fila.append([_p(grande, 18, 23, MELOCOTON, "Inter-Bold"), _p(nombre, 9, 12, "#ffffff", "Inter-Bold"), _p(ingles, 7, 9.5, "#e3e6f2", "Inter-Italic")])
        anchos.append(a)
        estilo += [("BACKGROUND", (2 * i, 0), (2 * i, 0), HexColor(color[0])), ("LEFTPADDING", (2 * i, 0), (2 * i, 0), 8), ("BOTTOMPADDING", (2 * i, 0), (2 * i, 0), 6)]
    return _tabla([fila], anchos, estilo)


def _ojo(lineas, titulo="AVISOS"):
    from reportlab.lib.colors import HexColor
    return _tabla([["", [_p(titulo, 8.4, 12, "#b4470b", "Inter-Bold"), *[_p("›  " + x, 8.2, 11, leftIndent=9, firstLineIndent=-9) for x in lineas]]]], [4, ANCHO - 4],
                  [("BACKGROUND", (0, 0), (0, 0), HexColor(NARANJA)), ("BACKGROUND", (1, 0), (1, 0), HexColor("#f1f3f9"))])


def _tarjeta(titulo, sub, texto, color, ancho):
    from reportlab.lib.colors import HexColor
    falta = texto.startswith(FALTA)
    return _tabla([[[_p(titulo, 10.5, 14, color[0], "Inter-Bold"), _p(sub, 7.2, 10, "#b4470b", "Inter-Bold"), _p(texto, 8.2, 11)]]], [ancho],
                  [("BOX", (0, 0), (-1, -1), 0.8, HexColor(color[0])), ("LINEABOVE", (0, 0), (-1, 0), 4, HexColor(NARANJA)), ("TOPPADDING", (0, 0), (-1, -1), 5),
                   ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 7), *([("BACKGROUND", (0, 0), (-1, -1), HexColor(HUECO))] if falta else [])])


def _par(izquierda, derecha, ancho, hueco=10):
    return _sin_margen([[izquierda, "", derecha]], [ancho, hueco, ANCHO - ancho - hueco])


# ---------- Dibujos ----------

def _silueta(c, tipo, x, y, k):
    """La unidad vista desde arriba, proa arriba. `k`, puntos por unidad de dibujo."""
    from reportlab.lib.colors import Color, HexColor
    c.saveState()
    c.translate(x, y)
    c.rotate(-35)
    c.scale(k, k)
    blanco, naranja = HexColor("#ffffff"), HexColor(NARANJA)
    c.setLineJoin(1)

    def forma(puntos, relleno):
        q = c.beginPath()
        q.moveTo(*puntos[0])
        for a in puntos[1:]:
            (q.lineTo if len(a) == 2 else q.curveTo)(*a)
        q.close()
        c.setFillColor(relleno)
        c.setStrokeColor(blanco)
        c.setLineWidth(0.5)
        c.drawPath(q, fill=1, stroke=1)
    if tipo == "helicoptero":
        forma([(-1.2, -6), (-0.7, -20), (0.7, -20), (1.2, -6)], blanco)
        forma([(-4.5, -17), (4.5, -17), (4, -19), (-4, -19)], blanco)
        forma([(0, 11), (3.6, 9, 3.6, -3, 1.6, -7), (-1.6, -7), (-3.6, -3, -3.6, 9, 0, 11)], blanco)
        for y0, y1 in ((-0.5, 3.5), (-2.8, -1.6)):   # las franjas
            forma([(-3.1, y0), (3.1, y0), (3.1, y1), (-3.1, y1)], naranja)
        forma([(0, 10), (2, 9, 2.4, 7, 2.4, 6), (-2.4, 6), (-2.4, 7, -2, 9, 0, 10)], HexColor("#1f2a6b"))
        c.setFillColor(Color(1, 1, 1, 0.12))
        c.circle(0, 1, 17, fill=1, stroke=0)
        c.setLineWidth(0.9)
        for g in range(5):
            a = np.radians(18 + 72 * g)
            c.line(0, 1, 17 * np.cos(a), 1 + 17 * np.sin(a))
    elif tipo == "avion":
        forma([(-20, 1), (20, 1), (20, -2), (-20, -3)], blanco)
        forma([(0, 15), (2.2, 12, 2, 4, 1, -14), (-1, -14), (-2, 4, -2.2, 12, 0, 15)], blanco)
        forma([(-1.7, -3), (1.7, -3), (1.5, -7), (-1.5, -7)], naranja)
        for k in (-1, 1):
            forma([(k * 15.5, 1), (k * 20, 1), (k * 20, -2.5), (k * 15.5, -2.3)], naranja)
        forma([(-7, -12), (7, -12), (7, -14.5), (-7, -14.5)], blanco)
    else:
        largo = {"salvamar": 14, "lancha": 11}.get(tipo, 19)
        forma([(0, largo), (6, largo * 0.45, 6, 0, 5.4, -largo), (-5.4, -largo), (-6, 0, -6, largo * 0.45, 0, largo)], naranja)
        forma([(-3.6, largo * 0.3), (3.6, largo * 0.3), (3.6, -largo * 0.35), (-3.6, -largo * 0.35)], blanco)
        forma([(-3, largo * 0.24), (3, largo * 0.24), (3, largo * 0.1), (-3, largo * 0.1)], HexColor("#1f2a6b"))
        if largo == 19:
            forma([(-2.4, -largo * 0.55), (2.4, -largo * 0.55), (2.4, -largo * 0.8), (-2.4, -largo * 0.8)], HexColor("#1f2a6b"))
    c.restoreState()


def _banda(c, hoja, caso, ahora):
    """Cabecera a sangre: la costa de verdad alrededor de la zona, con curvas cada pocas millas."""
    from reportlab.lib.colors import Color, HexColor
    color, y0 = hoja["color"], A4[1] - BANDA
    c.saveState()
    q = c.beginPath()
    q.rect(0, y0, A4[0], BANDA)
    c.clipPath(q, stroke=0)
    c.setFillColor(HexColor(color[1]))
    c.rect(0, y0, A4[0], BANDA, fill=1, stroke=0)
    # La zona cae a la derecha del título.
    e, cx, cy = hoja["escala"], A4[0] * 0.6, y0 + BANDA * 0.42
    tierra, curvas = hoja["costa"]

    def traza(linea, cerrar=False):
        p = c.beginPath()
        p.moveTo(cx + linea[0][0] * e, cy + linea[0][1] * e)
        for a, b in linea[1:]:
            p.lineTo(cx + a * e, cy + b * e)
        if cerrar:
            p.close()
        return p
    c.setLineWidth(0.5)
    for i, lineas in enumerate(curvas):
        c.setStrokeColor(Color(1, 1, 1, 0.2 if i % 3 else 0.32))
        for l in lineas:
            c.drawPath(traza(l), stroke=1, fill=0)
    c.setFillColor(HexColor(color[0]))
    c.setStrokeColor(HexColor(MELOCOTON))
    c.setLineWidth(0.7)
    for l in tierra:
        c.drawPath(traza(l, True), stroke=1, fill=1)
    c.setStrokeColor(HexColor(NARANJA))
    c.setDash(3, 3)
    for r in (22, 44, 78):
        c.circle(cx, cy, r, stroke=1, fill=0)
    c.setDash()
    c.setFillColor(HexColor(NARANJA))
    c.circle(cx, cy, 3, stroke=0, fill=1)
    for a, b in ((0, 24), (30, 7)):
        p = c.beginPath()
        for k, (x, y) in enumerate(((490 + a, A4[1]), (490 + a + b, A4[1]), (490 + a + b + 52, y0), (490 + a + 52, y0))):
            (p.lineTo if k else p.moveTo)(x, y)
        p.close()
        c.drawPath(p, fill=1, stroke=0)
    if hoja["tipo"]:
        _silueta(c, hoja["tipo"], 462, y0 + 78, 1.45)
    x = MARGEN
    emblema = os.environ.get("DERIVA_EMBLEMA")
    if emblema:
        c.drawImage(emblema, MARGEN, A4[1] - 48, 32, 32, mask="auto")
        x += 40
    c.setFillColor(HexColor("#ffffff"))
    c.setFont("Inter-Bold", 7.5)
    c.drawString(x, A4[1] - 34, f"{hoja.get('serie', 'SAR ACTION')} · {caso.nombre.upper()}")
    c.setFillColor(HexColor(MELOCOTON))
    c.setFont("Inter-Bold", 8.5)
    c.drawString(MARGEN, y0 + 62, hoja["antetitulo"].upper())
    c.setFillColor(HexColor("#ffffff"))
    c.setFont("Inter-Bold", 22 if len(hoja["titulo"]) < 26 else 17)
    c.drawString(MARGEN, y0 + 39, hoja["titulo"])
    c.setFont("Inter-Italic", 8.5)
    c.drawString(MARGEN, y0 + 25, hoja["ingles"])
    c.setFont("Inter", 8.8)
    c.drawString(MARGEN, y0 + 10, hoja["lema"])
    c.restoreState()


def _pie(c, caso, ahora, numero):
    from reportlab.lib.colors import HexColor
    if caso.simulacion:
        c.setFillColor(HexColor("#b4470b"))
        c.setFont("Inter-Bold", 8)
        c.drawCentredString(A4[0] / 2, 32, "SIMULACIÓN · NO OPERATIVO · EXERCISE ONLY")
        c.rect(0, A4[1] - 18, A4[0], 18, fill=1, stroke=0)
        c.setFillColor(HexColor("#ffffff"))
        c.setFont("Inter-Bold", 9.5)
        c.drawCentredString(A4[0] / 2, A4[1] - 12.5, "SIMULACIÓN · NO OPERATIVO · EXERCISE ONLY")
    c.setFillColor(HexColor(GRIS))
    c.setFont("Inter", 6.8)
    c.drawString(MARGEN, 20, f"GARBÍ. Emitido el {local(ahora):%d/%m/%Y a las %H:%M} (hora local). Apoyo a la planificación, sin validar. No sustituye a los procedimientos en vigor.")
    c.setFont("Inter-Bold", 8)
    c.drawRightString(A4[0] - MARGEN, 20, str(numero))


def _recortado(dibujo):
    """El dibujo sin lo que se sale de su marco."""
    from reportlab.platypus import Flowable

    class Recorte(Flowable):
        def wrap(self, *_):
            return dibujo.width, dibujo.height

        def draw(self):
            q = self.canv.beginPath()
            q.rect(0, 0, dibujo.width, dibujo.height)
            self.canv.saveState()
            self.canv.clipPath(q, stroke=0)
            dibujo.drawOn(self.canv, 0, 0)
            self.canv.restoreState()
    return Recorte()


def _lienzo(ancho, alto, puntos):
    """Mar, costa, malla, escala y norte alrededor de `puntos`. Devuelve (dibujo, de lat-lon a papel, rotular, cerrar)."""
    from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
    from reportlab.lib.colors import HexColor
    lat0, lon0 = np.mean(puntos, axis=0)
    plano = lambda p: np.column_stack(a_plano(*np.array(p, float).reshape(-1, 2).T, lat0, lon0))
    extremos = plano(puntos)
    bajo, sobre = extremos.min(axis=0), extremos.max(axis=0)
    centro, e = (bajo + sobre) / 2, min((ancho - 60) / max(sobre[0] - bajo[0], 0.2), (alto - 46) / max(sobre[1] - bajo[1], 0.2))
    q = lambda p: ((plano(p) - centro) * e + (ancho / 2, alto / 2)).ravel().tolist()
    d = Drawing(ancho, alto)
    d.add(Rect(0, 0, ancho, alto, fillColor=HexColor("#e7f0f7"), strokeColor=None))
    la0, lo0 = (float(v) for v in a_geo(*centro, lat0, lon0))
    tierra, _ = _costa(la0, lo0, ancho / e, alto / e, ancho / e / 160)
    for l in tierra:
        m = np.clip(l * e + (ancho / 2, alto / 2), (0, 0), (ancho, alto))
        if len(m) > 2:
            d.add(Polygon(m.ravel().tolist(), fillColor=HexColor("#f3ead3"), strokeColor=HexColor("#a99a76"), strokeWidth=0.5))
    # Meridianos y paralelos en minutos redondos.
    paso = next(m for m in (1, 2, 5, 10, 20, 60) if m * e >= 42 or m == 60)
    for eje, (v0, tam) in enumerate(((la0, alto), (lo0, ancho))):
        mn = 1 if eje == 0 else np.cos(np.radians(la0))
        m0, medio = v0 * 60, tam / 2 / e / mn
        for m in range(int(np.ceil((m0 - medio) / paso)) * paso, int(m0 + medio) + 1, paso):
            t = tam / 2 + (m - m0) * mn * e
            if not 14 < t < tam - 14:
                continue
            letra = ("N" if m >= 0 else "S") if eje == 0 else ("E" if m >= 0 else "W")
            marca = f"{abs(m) // 60}°{abs(m) % 60:02d}'{letra}"
            d.add(Line(0, t, ancho, t, strokeColor=HexColor("#c3d3e2"), strokeWidth=0.4) if eje == 0 else Line(t, 0, t, alto, strokeColor=HexColor("#c3d3e2"), strokeWidth=0.4))
            d.add(String(3, t + 2, marca, fontName="Inter", fontSize=5.8, fillColor=HexColor(GRIS)) if eje == 0
                  else String(t + 2, 3, marca, fontName="Inter", fontSize=5.8, fillColor=HexColor(GRIS)))

    def texto(x, y, t, color, ancla="start", tam=7.5):
        w = 0.56 * tam * len(t)
        x0 = {"start": x, "end": x - w, "middle": x - w / 2}[ancla]
        d.add(Rect(x0 - 2, y - 2.5, w + 4, tam + 3, fillColor=HexColor("#ffffff"), fillOpacity=0.82, strokeColor=None))
        d.add(String(x, y, t, fontName="Inter-Bold", fontSize=tam, fillColor=HexColor(color), textAnchor=ancla))

    def cerrar():
        mn = next(m for m in (50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1) if m * e <= ancho / 4 or m == 0.1)
        x = ancho - 10 - mn * e
        d.add(Line(x, 16, ancho - 10, 16, strokeColor=HexColor("#1f2a6b"), strokeWidth=2.2))
        d.add(String(ancho - 10, 20, f"{mn:g} mn".replace(".", ","), fontName="Inter-Bold", fontSize=6.5, fillColor=HexColor("#1f2a6b"), textAnchor="end"))
        d.add(Line(ancho - 14, alto - 32, ancho - 14, alto - 18, strokeColor=HexColor("#1f2a6b"), strokeWidth=1.2))
        d.add(String(ancho - 14, alto - 14, "N", fontName="Inter-Bold", fontSize=8, fillColor=HexColor("#1f2a6b"), textAnchor="middle"))
        d.add(Rect(0, 0, ancho, alto, fillColor=None, strokeColor=HexColor(LINEA), strokeWidth=0.6))
        return _recortado(d)
    return d, q, texto, cerrar


def _punto_partida(d, q, texto, caso):
    from reportlab.graphics.shapes import Circle
    from reportlab.lib.colors import HexColor
    x, y = q([caso.lkp])
    d.add(Circle(x, y, 4.5, fillColor=HexColor("#dc3c3d"), strokeColor=HexColor("#ffffff"), strokeWidth=1.4))
    texto(x + 8, y + 5, getattr(caso, "rotulo", None) or ("Inicio de la derrota" if caso.hasta else "Última posición"), "#8e2c20")


def _mapa(ancho, alto, caso, unidades, una=None):
    """Zonas y trazas sobre la costa. Con `una`, la suya en grande y las demás en gris; sin ella, cada una en su color."""
    from reportlab.graphics.shapes import Circle, Line, Polygon, PolyLine, String
    from reportlab.lib.colors import HexColor
    d, q, texto, cerrar = _lienzo(ancho, alto, [*una.vertices, una.puntos[0]] if una else [*caso.zona["vertices"], caso.lkp])
    for u in unidades:
        color = TIPO[u.tipo][0]
        ajena = una is not None and u is not una
        if not ajena:
            d.add(Polygon(q(u.vertices), fillColor=HexColor(color[2]), strokeColor=None))
            d.add(PolyLine(q(u.puntos), strokeColor=HexColor(color[0]), strokeWidth=0.8 if una else 0.5))
        d.add(Polygon(q(u.vertices), fillColor=None, strokeColor=HexColor("#9aa1b3" if ajena else color[0]), strokeWidth=0.8 if ajena else 1.6, strokeDashArray=(3, 2) if ajena else None))
    if una:
        vs = np.array(q(una.vertices)).reshape(-1, 2)
        medio = vs.mean(axis=0)
        for letra, v in zip("ABCD", vs if una.patron in DE_AREA | {"SS"} else ()):
            f = (v - medio) / (np.hypot(*(v - medio)) or 1) * 11
            d.add(String(v[0] + f[0], v[1] + f[1] - 3, letra, fontName="Inter-Bold", fontSize=8, fillColor=HexColor(TIPO[una.tipo][0][0]), textAnchor="middle"))
        frente, (entra, fin) = de_frente(una.puntos, *una.horas[1:3]), una.horas[1:3]
        for a, b, *_ in frente if aviso_de_frente(frente) else ():
            d.add(Line(*q([a, b]), strokeColor=HexColor(NARANJA), strokeWidth=1.8))
        # El sol en su dirección, a la hora más cercana a media búsqueda en la que no tapa un vértice ni la entrada.
        tapa, sitios = np.vstack([vs, q([una.puntos[0]])]), []
        for g in sorted(np.linspace(0, 1, 13), key=lambda g: abs(g - .5)):
            hora_sol = entra + (fin - entra) * float(g)
            alto_sol, az = sol(hora_sol, *una.puntos[0])
            if alto_sol > 0:
                s, k = np.sin(np.radians(az)), np.cos(np.radians(az))
                e = min((ancho / 2 - 20) / max(abs(s), 1e-6), (alto / 2 - 24) / max(abs(k), 1e-6))
                x, y = ancho / 2 + s * e, alto / 2 + k * e
                sitios.append((x, y, hora_sol, np.hypot(*(tapa - (x, y - 6)).T).min()))
        if sitios:
            x, y, hora_sol, _ = next((p for p in sitios if p[3] > 30), sitios[0])
            for g in np.radians(np.arange(0, 360, 45)):
                d.add(Line(x + 6.5 * np.cos(g), y + 6.5 * np.sin(g), x + 9 * np.cos(g), y + 9 * np.sin(g), strokeColor=HexColor(NARANJA), strokeWidth=1.2))
            d.add(Circle(x, y, 4.6, fillColor=HexColor("#ffc94d"), strokeColor=HexColor(NARANJA), strokeWidth=1))
            texto(x, y - 17, f"{local(hora_sol):%H:%M}", "#b4470b", "middle", 6.5)
        x, y = q([una.puntos[0]])
        d.add(Circle(x, y, 4.5, fillColor=HexColor(NARANJA), strokeColor=HexColor("#ffffff"), strokeWidth=1.4))
        # Por fuera de la zona, para no tapar la traza.
        derecha = x > medio[0]
        texto(min(x + 9, ancho - 36) if derecha else max(x - 9, 36), y - 13, "ENTRADA", "#b4470b", "start" if derecha else "end")
    else:
        d.add(Polygon(q(caso.zona["vertices"]), fillColor=None, strokeColor=HexColor("#1f2a6b"), strokeWidth=1, strokeDashArray=(5, 3)))
        for i, u in enumerate(unidades):
            x, y = q([np.mean(u.vertices, axis=0)])
            texto(x, y - 3, str(i + 1), TIPO[u.tipo][0][0], "middle", 9)
        _punto_partida(d, q, texto, caso)
    # Viento y corriente a la entrada, los dos hacia donde empujan.
    t = (una or unidades[0]).tiempo
    if t:
        _, vd, vk, cd, ck = t[0]
        for i, (hacia, color, rot) in enumerate((((vd + 180) % 360, "#16222b", f"{_n(vk, 0)} kt"), *(((cd, "#0f5fc4", f"{_n(ck)} kt"),) if ck is not None else ()))):
            x, y, s, k = 24 + 46 * i, alto - 22, np.sin(np.radians(hacia)), np.cos(np.radians(hacia))
            d.add(Line(x - 11 * s, y - 11 * k, x + 6 * s, y + 6 * k, strokeColor=HexColor(color), strokeWidth=2))
            d.add(Polygon([x + 12 * s, y + 12 * k, x + 4 * s + 4 * k, y + 4 * k - 4 * s, x + 4 * s - 4 * k, y + 4 * k + 4 * s], fillColor=HexColor(color), strokeColor=None))
            texto(x, y - 22, rot, color, "middle", 6.5)
    return cerrar()


def _crono(unidades):
    """Barra por unidad: gris fuera de base, color en zona."""
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib.colors import HexColor
    a, b = min(u.horas[0] for u in unidades), max(u.horas[3] for u in unidades)
    izq, fila = 128, 15
    d = Drawing(ANCHO, 14 + fila * len(unidades))
    x = lambda t: izq + (t - a) / (b - a) * (ANCHO - izq - 16)
    t = a.replace(minute=0, second=0, microsecond=0)
    paso = max(1, round((b - a) / HORA / 9))
    while t <= b:
        if t >= a:
            d.add(Line(x(t), 11, x(t), d.height, strokeColor=HexColor(LINEA), strokeWidth=0.4))
            d.add(String(x(t), 2, f"{local(t):%H:%M}", fontName="Inter", fontSize=6.3, fillColor=HexColor(GRIS), textAnchor="middle"))
        t += paso * HORA
    for i, u in enumerate(unidades):
        y, color = d.height - fila * (i + 1), TIPO[u.tipo][0]
        d.add(String(0, y + 4, f"{i + 1}  {u.nombre}"[:27], fontName="Inter-Bold", fontSize=7.6, fillColor=HexColor(color[0])))
        d.add(Rect(x(u.horas[0]), y + 4, x(u.horas[3]) - x(u.horas[0]), 5, fillColor=HexColor("#b9bfd0"), strokeColor=None))
        d.add(Rect(x(u.horas[1]), y + 1.5, x(u.horas[2]) - x(u.horas[1]), 10, fillColor=HexColor(color[0]), strokeColor=None))
    return d


# ---------- Supervivencia ----------

def _curva(ancho, alto, f):
    """La curva de supervivencia con el caso encima: su temperatura y las horas que lleva."""
    from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
    from reportlab.lib.colors import HexColor
    izq, abajo, der, arriba = 26, 26, 10, 8
    d, (temps, horas) = Drawing(ancho, alto), frio_.curva()
    x = lambda t: izq + min(max(t, 0), 20) / 20 * (ancho - izq - der)
    y = lambda h: abajo + min(max(h, 0), 40) / 40 * (alto - abajo - arriba)
    letra = lambda a, b, t, ancla="middle", tam=6.6, color=GRIS, f="Inter": d.add(String(a, b, t, fontName=f, fontSize=tam, fillColor=HexColor(color), textAnchor=ancla))
    for h in range(0, 41, 10):
        d.add(Line(izq, y(h), ancho - der, y(h), strokeColor=HexColor(LINEA), strokeWidth=0.5))
        letra(izq - 4, y(h) - 2.3, str(h), "end")
    for t in range(0, 21, 5):
        letra(x(t), abajo - 9, str(t))
    letra(ancho - der, 6, "Temperatura del agua, °C", "end")
    letra(izq, 6, "Horas en el agua", "start")
    d.add(PolyLine([c for p in zip(temps, horas) for c in (x(p[0]), y(p[1]))], strokeColor=HexColor(NAVY[0]), strokeWidth=2))
    letra(x(temps[8]) - 5, y(horas[8]) + 7, "Límite realista", "end", 7.2, NAVY[0], "Inter-Bold")
    tope, _ = frio_.limite(f.agua_c)
    px, (h0, h1) = x(f.agua_c), f.horas
    d.add(Line(px, abajo, px, y(tope), strokeColor=HexColor(NARANJA), strokeWidth=0.8, strokeDashArray=(2, 2)))
    if h1 - h0 > 0.5:                              # no se sabe cuándo cayó
        d.add(Rect(px - 2, y(h0), 4, y(h1) - y(h0), fillColor=HexColor(MELOCOTON), strokeColor=None))
    d.add(Circle(px, y(h1), 4, fillColor=HexColor(NARANJA), strokeColor=HexColor("#ffffff"), strokeWidth=1.2))
    lado = px < izq + 80
    rotulo, ry = f"Caso: {_n(f.agua_c)} °C, {_horas(h1)}", y(h1) + (-9 if h1 > 36 else 3)
    from reportlab.pdfbase.pdfmetrics import stringWidth
    largo = stringWidth(rotulo, "Inter-Bold", 7.4)
    d.add(Rect(px + 6 if lado else px - 10 - largo, ry - 2.5, largo + 4, 10, fillColor=HexColor("#ffffff"), strokeColor=None))  # la curva puede pasar por detrás
    letra(px + (8 if lado else -8), ry, rotulo, "start" if lado else "end", 7.4, "#b4470b", "Inter-Bold")
    return d


def _tabla_frio(ancho, f):
    """Frío por viento: la tabla coloreada por peligro y la casilla del caso recuadrada."""
    from reportlab.lib.colors import HexColor
    d, (i, j, _) = frio_.tablas.leer()["frio"], frio_.casilla(f.aire_c, f.viento_kt)
    tonos, corto = ("#e9ebf7", "#a9b2dc", NAVY[0]), ("Poco", "Peligro", "Grande")
    filas = [[_p("VIENTO, KT", 6, 8, "#ffffff", "Inter-Bold"), *[_p(f"{t} °C", 6.8, 9, "#ffffff", "Inter-Bold") for t in d["aire_c"]]]]
    for a, v in enumerate(d["viento_kt"]):
        filas.append([_p(f"{v}{' o más' if a == len(d['viento_kt']) - 1 else ''}", 6.8, 9, NAVY[0], "Inter-Bold"), *[_p(corto[p], 6.6, 9, "#ffffff" if p == 2 else "#1c1c1c") for p in d["peligro"][a]]])
    return _tabla(filas, [ancho * 0.19] + [ancho * 0.135] * 6,
                  [("BACKGROUND", (0, 0), (-1, 0), HexColor(NAVY[0])), ("GRID", (0, 0), (-1, -1), 0.7, HexColor("#ffffff")), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                   *[("BACKGROUND", (b + 1, a + 1), (b + 1, a + 1), HexColor(tonos[p])) for a, fila in enumerate(d["peligro"]) for b, p in enumerate(fila)],
                   ("BOX", (j + 1, i + 1), (j + 1, i + 1), 2.2, HexColor(NARANJA))])


def horas_agua(f):
    """Las que puede llevar: hay margen si no se sabe cuándo cayó."""
    a, b = f.horas
    return f"Hasta {_horas(b)}" if b - a <= 0.5 else f"Entre {_horas(a)} y {_horas(b)}"


def datos_frio(f):
    """[(etiqueta, texto)], igual en el PDF y en el texto."""
    filas = [("Agua", f"{_n(f.agua_c)} °C ({f.fuente})" + (f". {f.boya}" if f.boya else "")), ("En el agua", f"{horas_agua(f)}, a las {local(f.hora):%d/%m} {_hl(f.hora)}"),
             ("Límite realista", frio_.texto_limite(f.agua_c) + ", con ropa normal" * bool(frio_.curva()))]
    if m := frio_.texto_margen(f.agua_c, f.horas):
        filas.append(("Margen a esa hora", m))
    if f.aire_c is not None and f.viento_kt is not None:
        s = frio_.sensacion(f.aire_c, f.viento_kt)
        filas += [("Aire y viento", f"{_n(f.aire_c)} °C y {_n(f.viento_kt, 0)} kt"),
                  ("Sensación térmica", f"{_n(s, 0)} °C" if s is not None else "No aplicable: requiere 10 °C o menos y viento")]
        if c := frio_.casilla(f.aire_c, f.viento_kt):
            filas.append(("Frío por viento", f"{frio_.PELIGROS[c[2]]}, para una persona seca y abrigada"))
    return filas


NO_ES_BUSQUEDA = "El límite es orientativo: la supervivencia individual puede ser menor y, en algunos casos, mayor. No es un tiempo de búsqueda recomendado ni motivo por sí solo para dejar de buscar (IAMSAR II, 3.8.8)."


def supervivencia(numero, f):
    """El apartado de un informe para una persona en el agua."""
    from reportlab.platypus import KeepTogether, Spacer
    media = (ANCHO - 10) / 2
    hay_tabla = f.aire_c is not None and f.viento_kt is not None and frio_.casilla(f.aire_c, f.viento_kt)
    partes = [_titulo(numero, "Supervivencia en el agua", "Survival in the water", NAVY)]
    datos_ = _datos(datos_frio(f), NAVY, media if frio_.curva() else ANCHO, 0.32 if frio_.curva() else 0.2)
    partes.append(_par(_curva(media, 168, f), datos_, media) if frio_.curva() else datos_)
    partes += [Spacer(1, 5), _p(NO_ES_BUSQUEDA, 8.2, 11, "#b4470b", "Inter-Bold")]
    if hay_tabla:
        partes += [Spacer(1, 7), _p("Frío por viento: riesgo de congelación de la piel expuesta. Recuadro naranja: condiciones del caso.", 8.2, 11, NAVY[0], "Inter-Bold"), Spacer(1, 3), _tabla_frio(ANCHO, f)]
        if f.aire_c > 10:
            partes.append(_p("Temperatura del aire superior al rango de la tabla: se representa en la primera columna.", 7, 9.5, GRIS, "Inter-Italic", spaceBefore=2))
    if frio_.curva():
        partes.append(_p("Elaborado por GARBÍ con los valores del IAMSAR II (ed. 2025), figuras N-13 y N-14.", 7, 9.5, GRIS, "Inter-Italic", spaceBefore=2))
    return [KeepTogether(partes)]


# ---------- Hojas ----------

def _hl(t):
    return f"{local(t):%H:%M} ({t:%H:%M} UTC)"


def _grados(v):
    return f"{round(v) % 360:03d}°"


def _fino(v):
    """Millas pequeñas, con los mismos decimales que la pantalla."""
    return _n(v, 3 if v < 0.1 else 2)


def _sol(caso):
    orto, ocaso = orto_ocaso(caso.instante, *np.mean(caso.zona["vertices"], axis=0))
    return " · ".join(f"{n} {_hl(t)}" for n, t in (("Orto", orto), ("Ocaso", ocaso)) if t)


def _luz(u):
    """Orto y ocaso, y cuánto de la búsqueda se hace con luz y con el sol de cara."""
    entra, fin = u.horas[1:3]
    orto, ocaso = orto_ocaso(entra + (fin - entra) / 2, *u.puntos[0])
    x = [" · ".join(f"{n} {_hl(t)}" for n, t in (("Orto", orto), ("Ocaso", ocaso)) if t)]
    dura = lambda d: f"{round(d.total_seconds() / 60)} min" if d.total_seconds() < 5400 else f"{_n(d.total_seconds() / 3600)} h"
    if orto and ocaso:
        if entra < orto:
            x.append("Búsqueda nocturna" if fin <= orto else f"Entrada en zona {dura(orto - entra)} antes del orto")
        if fin > ocaso:
            x.append("Búsqueda nocturna" if entra >= ocaso else f"Últimos {dura(fin - ocaso)} sin luz")
        elif fin > orto:
            x.append(f"Fin de la búsqueda {dura(ocaso - fin)} antes del ocaso")
    if aviso_de_frente(de_frente(u.puntos, entra, fin)):
        x.append("En naranja en el mapa, los tramos con el sol bajo de frente")
    return ". ".join(t for t in x if t) + "."


def _tiempo(filas, color, ancho, donde):
    if not filas:
        return _p("Sin previsión calculada a esas horas.", 8.2)
    from reportlab.lib.colors import HexColor
    cab = [_p(x, 7, None, "#ffffff", "Inter-Bold") for x in ("LOCAL", "VIENTO DE", "CORRIENTE A", "SOL · ALTURA")]

    def astro(t):
        alto, az = sol(t, *donde)
        return f"{_grados(az)} · {_n(alto, 0)}°" if alto > -0.833 else "Noche"
    return _tabla([cab, *[[_p(f"{local(t):%H:%M}", 7.8, None, color[0], "Inter-Bold"), _p(f"{_grados(vd)} · {_n(vk, 0)} kt", 7.8), _p("–" if ck is None else f"{_grados(cd)} · {_n(ck)} kt", 7.8), _p(astro(t), 7.8)]
                          for t, vd, vk, cd, ck in filas]], [ancho * 0.17, ancho * 0.27, ancho * 0.3, ancho * 0.26],
                  [("BACKGROUND", (0, 0), (-1, 0), HexColor(color[0])), ("BACKGROUND", (0, 1), (0, -1), HexColor(color[2])), ("LINEBELOW", (0, 1), (-1, -1), 0.5, HexColor(LINEA))])


def _donde(caso):
    if caso.hasta:
        donde = [("Derrota", f"De {texto_posicion(*caso.lkp)} a {texto_posicion(*caso.hasta)}"),
                 ("Horas", f"{local(caso.inicio):%d/%m} {_hl(caso.inicio)} a {local(caso.ultima):%d/%m} {_hl(caso.ultima)}")]
    else:
        donde = [("Última posición", f"{texto_posicion(*caso.lkp)} · {local(caso.inicio):%d/%m} {_hl(caso.inicio)}")]
    return donde


def _v(caso):
    return f" · versión {caso.version}" if caso.version > 1 else ""


def _version(caso, cambios):
    """Arriba del todo, para que nadie siga la hoja vieja."""
    if caso.version < 2:
        return []
    from reportlab.platypus import Spacer
    return [Spacer(1, 7), _ojo(cambios or ("Sin cambios para esta unidad",), f"VERSIÓN {caso.version}, DE LAS {_hl(caso.actualizado)}. SUSTITUYE A LA {caso.version - 1}. MODIFICACIONES:")]


def _general(caso, unidades):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Spacer
    f, z = lambda k: str(caso.campos.get(k) or "").strip() or FALTA, caso.zona
    media = (ANCHO - 10) / 2
    donde = _donde(caso)
    inicio = ("Inicio de la derrota", "Start of track") if caso.hasta else ("Última posición", "Last known position")
    partes = [_fichas([(f"{local(caso.inicio):%H:%M}", *inicio), (f"{local(caso.aviso):%H:%M}", "Movilización", "Alert"),
                       (f"{local(min(u.horas[1] for u in unidades)):%H:%M}", "Primera unidad en zona", "First on scene"), (_pct(caso.pos), "POS prevista", "Planned POS")]), *_version(caso, caso.cambios),
              _titulo(1, "Situación", "Situation", NAVY),
              _datos([("Objeto de búsqueda", caso.objeto), ("Descripción", f("descripcion")), *donde,
                      ("Sol en la zona", _sol(caso)), ("Mar y visibilidad", f("mar"))], NAVY, parte=0.26),
              _titulo(2, "Zona y asignación", "Search area and allocation", NAVY)]
    derecha = [_datos([("Zona", z["nombre"]), ("Válida a las", _hl(caso.instante)), ("Centro", texto_posicion(*np.mean(z["vertices"], axis=0).tolist())),
                       ("Tamaño", f"{_n(z['largo'])} × {_n(z['ancho'])} mn"), ("Eje", _grados(z["eje"] % 180)), ("Superficie", f"{_n(z['area'])} mn²"),
                       ("POC cubierta", _pct(caso.poc)), ("POS prevista", _pct(caso.pos))], NAVY, ANCHO - 300, 0.42)]
    partes += [_par(_mapa(290, 178, caso, unidades), derecha, 290),
               _titulo(3, "Unidades y horarios", "Units and timings", NAVY)]
    cab = [_p(x, 6.8, None, "#ffffff", "Inter-Bold") for x in ("N.º", "UNIDAD", "ANTELACIÓN", "SALIDA", "ENTRADA", "FIN ZONA", "BASE", "POD", "POS")]
    filas = [[_p(i + 1, 9, None, "#ffffff", "Inter-Bold"), _p(u.nombre, 8.4, None, TIPO[u.tipo][0][0], "Inter-Bold"), _p("En curso" if u.en_curso else _horas(max((u.horas[0] - caso.aviso) / HORA, 0))),
              *[_p(f"{local(t):%H:%M}") for t in u.horas], _p(_pct(u.pod)), _p(_pct(u.pos))] for i, u in enumerate(unidades)]
    partes += [_tabla([cab, *filas], [ANCHO * a for a in (0.06, 0.26, 0.13, 0.09, 0.09, 0.11, 0.08, 0.09, 0.09)],
                      [("BACKGROUND", (0, 0), (-1, 0), HexColor(NAVY[0])), ("LINEBELOW", (0, 1), (-1, -1), 0.5, HexColor(LINEA)), ("VALIGN", (0, 1), (-1, -1), "MIDDLE"),
                       *[("BACKGROUND", (0, i + 1), (0, i + 1), HexColor(TIPO[u.tipo][0][0])) for i, u in enumerate(unidades)]]),
               Spacer(1, 5), _crono(unidades),
               _p("Horas locales. Gris: fuera de base. Color: en búsqueda. La POS prevista considera la zona estacionaria.", 7, 9.5, GRIS, "Inter-Italic")]
    partes += [_par([_titulo(4, "Viento, corriente y sol", "Wind, current and sun", NAVY, media), _tiempo(unidades[0].tiempo, NAVY, media, unidades[0].puntos[0])],
                    [_titulo(5, "Coordinación y comunicaciones", "Coordination and communications", NAVY, media),
                     _datos([("Coordina", f("coordina")), ("En el lugar (OSC)", f("osc")), ("Canal de trabajo", f("canal")), ("Alternativo", f("canal2")), ("Partes", f("partes")),
                             ("Separación aérea", f("separacion"))], NAVY, media, 0.38)], media)]
    if caso.frio:
        partes += supervivencia(6, caso.frio)
    return {"color": NAVY, "tipo": None, "antetitulo": "Caso SAR" + _v(caso), "titulo": "SAR Action", "ingles": "Search action plan",
            "lema": f"{caso.objeto} · {len(unidades)} {'unidades' if len(unidades) > 1 else 'unidad'}", "partes": partes}


RUMBOS = {**dict.fromkeys(("PS", "CS"), "{r} / {vuelta} verdadero\nEl primero, al {r}"), "SS": "El primero, al {r} verdadero\nVirajes de 90° a estribor",
          "VS": "El primero, al {r} verdadero\nVirajes siempre a estribor", **dict.fromkeys(("TSR", "TSN"), "El primero, al {r} verdadero\nSegún la derrota"), "OS": "Siguiendo la costa"}


def _de_unidad(caso, u, unidades):
    color, ingles = TIPO[u.tipo]
    f = lambda k: str(caso.campos.get(k) or "").strip() or FALTA
    n, largo, r = u.tramos
    media = (ANCHO - 10) / 2
    alturas = caso.campos.get("alturas") or {}
    altura = str(alturas.get(u.nombre) or "").strip()
    instrucciones = [("Waypoint de entrada", f"{texto_posicion(*u.puntos[0])}\n{_hl(u.horas[1])}"), ("Patrón", f"{NOMBRES[u.patron]} ({u.patron})\n" + (f"{n} tramos de {_n(largo)} mn" if u.patron in DE_AREA else u.medida)),
                     ("Rumbos", RUMBOS[u.patron].format(r=_grados(r), vuelta=_grados(r + 180))), ("Separación", f"{_fino(u.separacion_mn)} mn"), ("Velocidad", f"{_n(u.busqueda_kt, 0)} kt")]
    if u.aerea:
        altura = altura or f"{_n(u.altura_m, 0)} m ({_n(round(u.altura_m / 30.48) * 100, 0)} ft)"
        instrucciones.append(("Altura", altura))
    if u.equipo:
        instrucciones.append(("Equipo", u.equipo))
    partes = [_fichas([(f"{local(t):%H:%M}", a, b) for t, a, b in zip(u.horas, ("Cambia de zona" if u.en_curso else "Sale de base", "Entra en zona", "Deja la zona", "En base"), ("Diverted" if u.en_curso else "Departure", "On scene", "Off scene", "Back at base"))]), *_version(caso, u.cambios),
              _titulo(1, "Entrada y traza", "Entry point and search pattern", color),
              _par(_mapa(290, 172, caso, unidades, u), _datos(instrucciones, color, ANCHO - 300, 0.4), 290)]
    avisos = [*u.avisos, *(fms.avisos(u) if fms.en_plan(u) else [])]
    if u.deriva and u.deriva[0] >= 0.05:
        avisos.append(f"Desplazamiento del centro de probabilidad durante la búsqueda: {_n(u.deriva[0])} mn hacia el {_grados(u.deriva[1])}")
    from reportlab.platypus import Spacer
    if avisos:
        partes += [Spacer(1, 7), _ojo(avisos)]
    if u.patron in DE_AREA | {"SS"}:
        vertices = [(f"Vértice {a}", texto_posicion(*v)) for a, v in zip("ABCD", u.vertices)]
    elif u.patron == "VS":
        vertices = [("Dátum", texto_posicion(*u.puntos[0])), ("Radio", f"{_n(u.tramos[1])} mn")]
    else:
        vertices = [("Comienzo", texto_posicion(*u.puntos[0]))]
    partes += [_par([_titulo(2, "Zona asignada", "Assigned area", color, media), _datos([*vertices, ("Fin de la traza", texto_posicion(*u.puntos[-1]))], color, media, 0.36)],
                    [_titulo(3, "Resultado esperado", "Expected result", color, media),
                     _datos([("Superficie", f"{_n(u.area_mn2)} mn²"), ("Ancho de barrido", f"{_fino(u.barrido_mn)} mn"), ("Cobertura", _n(u.cobertura)), ("POD", _pct(u.pod)), ("POC · POS", f"{_pct(u.poc)} · {_pct(u.pos)}")], color, media, 0.42)], media)]
    otras = ", ".join(o.nombre for o in unidades if o is not u) or "Ninguna"
    partes += [_par([_titulo(4, "Viento, corriente y sol", "Wind, current and sun", color, media), _tiempo(u.tiempo, color, media, u.puntos[0]), Spacer(1, 3), _p(_luz(u), 7.4, 10, GRIS)],
                    [_titulo(5, "Comunicaciones", "Communications", color, media),
                     _datos([("Canal de trabajo", f("canal")), ("Alternativo", f("canal2")), ("En el lugar (OSC)", f("osc")), ("Partes", f("partes")), ("Otras unidades en zona", otras)], color, media, 0.38)], media),
               Spacer(1, 7), _par(_tarjeta("En caso de hallazgo", "IF SOMETHING IS SIGHTED", f("hallazgo"), color, media), _tarjeta("Al abandonar la zona", "BEFORE LEAVING THE AREA", f("al_salir"), color, media), media)]
    partes += _fms(u, altura, color)
    return {"color": color, "tipo": u.tipo, "antetitulo": f"Plan de acción · {TIPOS[u.tipo]}{_v(caso)}", "titulo": u.nombre, "ingles": f"Action plan · {ingles}",
            "lema": f"Objeto: {caso.objeto}. Base {u.base}." if u.base else f"Objeto: {caso.objeto}.", "partes": partes}


def _mcdu(pag, ancho):
    """La pantalla del FMS con sus teclas de línea, en verde sobre negro; la que se pulsa, en naranja."""
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Flowable

    class Pantalla(Flowable):
        def wrap(self, *_):
            return ancho, ancho * 0.84

        def draw(self):
            c, k = self.canv, ancho / 260
            alto = ancho * 0.84
            c.setFillColor(HexColor("#3a3f4a")); c.roundRect(0, 0, ancho, alto, 9 * k, 0, 1)
            x0, x1 = 38 * k, ancho - 38 * k
            c.setFillColor(HexColor("#0b0d12")); c.roundRect(x0, 9 * k, x1 - x0, alto - 18 * k, 7 * k, 0, 1)

            def letra(x, y, t, tam, color=VERDE, fin=False, negrita=True):
                # Las flechas no están en la letra de ancho fijo: se dibujan.
                solo, a = t.strip("◁▷"), 0.6 * tam
                largo = a * len(t)
                x = x - largo if fin else x
                c.setFillColor(HexColor(color)); c.setFont("Courier-Bold" if negrita else "Courier", tam)
                c.drawString(x + a * t.startswith("◁"), y, solo)
                for lado, px, s in (("◁", x, 1), ("▷", x + largo, -1)):
                    if lado in t:
                        f = c.beginPath(); f.moveTo(px, y + .3 * tam); f.lineTo(px + s * .45 * tam, y + .62 * tam); f.lineTo(px + s * .45 * tam, y - .02 * tam); f.close()
                        c.setStrokeColor(HexColor(color)); c.setLineWidth(.7 * k); c.drawPath(f, 1, 0)
            letra(ancho / 2 - 0.3 * 11.5 * k * len(pag.titulo), alto - 27 * k, pag.titulo, 11.5 * k)
            letra(x1 - 6 * k, alto - 27 * k, "1/1", 8 * k, fin=True)
            for i in range(6):
                y = alto - (56 + 27.5 * i) * k
                for lado in "LR":
                    t, der = f"{i + 1}{lado}", lado == "R"
                    pulsa = t == pag.elegida
                    bx = ancho - 33 * k if der else 17 * k
                    c.setFillColor(HexColor(NARANJA if pulsa else "#c9cdd9")); c.roundRect(bx, y - 2 * k, 16 * k, 10 * k, 2 * k, 0, 1)
                    c.setFillColor(HexColor("#ffffff")); c.setFont("Inter-Bold", 7 * k); c.drawCentredString(ancho - 9 * k if der else 9 * k, y + .5 * k, t)
                    if t in pag.teclas:
                        rotulo, valor = pag.teclas[t]
                        x = x1 - 7 * k if der else x0 + 7 * k
                        letra(x + (-8 if der else 8) * k * bool(rotulo), y + 10.5 * k, rotulo, 7.2 * k, VERDE, der, False)
                        if t == "2L" and rotulo == "TURN DIR":       # como en la pantalla: los dos, y en grande el que manda
                            letra(x, y, "LEFT", 7.2 * k, negrita=False)
                            x += 22 * k
                        letra(x, y, valor, 10.5 * k, fin=der)
    return Pantalla()


def _fms(u, altura, color):
    """La pantalla del FMS como tiene que quedar antes de activarla. La altura no está en la página del patrón: va aparte y bien visible."""
    from reportlab.platypus import KeepTogether
    from reportlab.lib.colors import HexColor
    if not fms.en_plan(u):
        return []
    media, tecla, pag = (ANCHO - 10) / 2, fms.MENU[u.patron], fms.pagina(u)
    n, largo, r = u.tramos
    datos = [("Página", f"{tecla[1]} ({tecla[0]})"), ("Comienzo", texto_posicion(*u.puntos[0])), ("Rumbo inicial", f"{_grados(r)} verdadero"), ("Longitud de tramo" if u.patron in DE_AREA else "Radio", f"{_n(largo)} mn"),
             *([("Separación", f"{_fino(u.separacion_mn)} mn"), ("Tramos", str(n))] if u.patron in DE_AREA else []), ("Velocidad", f"{_n(u.busqueda_kt, 0)} kt"), ("Tecla de cada dato", "Por confirmar con el manual del FMS")]
    alto = _tabla([[[_p("ALTURA DE BÚSQUEDA", 8.4, 12, "#ffffff", "Inter-Bold"), _p(altura, 17, 22, MELOCOTON, "Inter-Bold"), _p("No va en la página del patrón: ponerla aparte", 7.6, 10, "#e3e6f2")]]], [media],
                  [("BACKGROUND", (0, 0), (-1, -1), HexColor(color[0])), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)])
    return [KeepTogether([_titulo(6, "Datos para el FMS (AW139)", "FMS search pattern entry", color),
                          _par([_mcdu(pag, media) if pag else _datos(datos, color, media, 0.4)], [alto], media)])]


def _componer(hojas, caso, centro, ahora, titulo):
    from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageBreak, PageTemplate
    lat, lon = centro
    escala = 3.6                                   # puntos por milla en la banda
    costa = _costa(lat, lon, A4[0] * 1.3 / escala, BANDA * 1.4 / escala, 0.5, (2, 4, 6, 9, 12, 16, 20, 25, 30))
    plantillas, cuerpo, salida = [], [], BytesIO()
    for i, h in enumerate(hojas):
        h |= {"costa": costa, "escala": escala}

        def primera(c, d, h=h):
            _banda(c, h, caso, ahora)
            _pie(c, caso, ahora, d.page)
        marco = lambda alto: [Frame(MARGEN, 40, ANCHO, alto - 40, 0, 0, 0, 0)]
        plantillas += [PageTemplate(f"h{i}", marco(A4[1] - BANDA - 12), onPage=primera), PageTemplate(f"s{i}", marco(A4[1] - 40), onPage=lambda c, d: _pie(c, caso, ahora, d.page))]
        cuerpo += ([NextPageTemplate(f"h{i}"), PageBreak()] if i else []) + [NextPageTemplate(f"s{i}"), *h["partes"]]
    BaseDocTemplate(salida, pagesize=A4, pageTemplates=plantillas, title=titulo, author="", creator="GARBÍ").build(cuerpo)
    return salida.getvalue()


def sar_action(caso, unidades, ahora, solo=None):
    """El PDF completo; con `solo` (nombre de unidad), únicamente su hoja."""
    if not unidades:
        raise ValueError("No hay ninguna unidad desplegada")
    if caso.version > 1 and caso.actualizado is None:
        raise ValueError("Falta la hora de la actualización")
    unidades = sorted(unidades, key=lambda u: (u.horas[1], u.nombre))
    if solo is not None and solo not in [u.nombre for u in unidades]:
        raise ValueError(f"{solo} no está en el despliegue")
    _fuentes()
    hojas = ([] if solo else [_general(caso, unidades)]) + [_de_unidad(caso, u, unidades) for u in unidades if solo in (None, u.nombre)]
    return _componer(hojas, caso, np.mean(caso.zona["vertices"], axis=0), ahora, f"SAR Action · {caso.nombre}{_v(caso)}")
