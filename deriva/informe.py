"""Informes en PDF: al volver una unidad, al cerrar la guardia y al cerrar el día.

Solo cuenta como hecho lo que alguien ha confirmado; lo previsto se enseña aparte y no suma.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import numpy as np

from .despliegue import UTIL, pod
from .geo import a_plano

LOCAL = ZoneInfo("Europe/Madrid")
GUARDIAS = ((8, "Mañana"), (15, "Tarde"), (22, "Noche"))
HORA = timedelta(hours=1)


@dataclass(frozen=True)
class Salida:
    """Una unidad en una búsqueda. Horas UTC sin zona. `plan` y `real`: salida, entrada, fin y regreso (o None)."""
    caso: str
    despliegue: str
    unidad: str
    zona: str
    objetos: tuple
    plan: tuple
    real: tuple
    busqueda_kt: float
    barrido_mn: float
    area_mn2: float
    cobertura: float
    poc: float
    pod: float
    ideal: bool                    # POD de condiciones ideales o normales, como en el plan
    hecho: float | None = None     # parte de su zona que cubrió, 0 a 1
    hallazgo: bool = False
    notas: str = ""
    avisos: tuple = ()
    vertices: tuple = ()
    puntos: tuple = ()
    viene: bool = False            # al actualizar el plan en vuelo: no sale de base, viene de otra zona
    sigue: bool = False            # ... y esta es la zona que deja, sin volver a base

    def __post_init__(self):
        puestas = [t for t in self.real if t]
        if puestas != sorted(puestas):
            raise ValueError(f"{self.unidad}: las horas reales no están en orden (sale, entra, deja la zona, base)")
        if self.hecho is not None and not 0 <= self.hecho <= 1:
            raise ValueError(f"{self.unidad}: la parte hecha va de 0 a 100 %")

    @property
    def completa(self):
        """Hay datos para decir qué se buscó de verdad."""
        return bool(self.real[1] and self.real[2] and self.real[2] > self.real[1] and self.hecho is not None)

    def estado(self, ahora):
        if not any(t and t <= ahora for t in self.real):
            return "sin confirmar"
        if self.real[3] and self.real[3] <= ahora:
            if self.sigue:
                return "cambió de zona"
            return "en base" if self.completa else "en base, faltan datos"
        return "en la mar"

    def tramo(self, i, j, ahora):
        """(desde, hasta) reales entre dos hitos; si el segundo no ha llegado, hasta `ahora`. None si no empezó."""
        desde = self.real[i]
        if not desde or desde >= ahora:
            return None
        # Si falta una hora pero hay otra posterior, no se puede saber cuánto duró.
        if not self.real[j] and any(self.real[j + 1:]):
            return None
        return desde, min(self.real[j] or ahora, ahora)

    def hechos(self):
        """Lo buscado de verdad, con la misma teoría que el plan: Z = V·T·W, C = Z/A."""
        if not self.completa:
            return None
        horas = (self.real[2] - self.real[1]) / HORA
        esfuerzo, area = self.busqueda_kt * UTIL * horas * self.barrido_mn, self.area_mn2 * self.hecho
        cobertura = esfuerzo / area if area else 0.0
        p = pod(cobertura, self.ideal)
        return {"horas": horas, "millas": self.busqueda_kt * UTIL * horas, "area": area, "esfuerzo": esfuerzo,
                "cobertura": cobertura, "pod": p, "pos": self.poc * self.hecho * p}


@dataclass(frozen=True)
class Ventana:
    tipo: str                      # guardia o dia
    nombre: str
    inicio: datetime               # UTC sin zona
    fin: datetime

    @property
    def clave(self):
        return f"{self.tipo}-{self.inicio:%Y%m%dT%H%M}-{self.fin:%Y%m%dT%H%M}"


def local(t):
    return t.replace(tzinfo=timezone.utc).astimezone(LOCAL)


def _utc(dia, hora):
    return datetime(dia.year, dia.month, dia.day, hora, tzinfo=LOCAL).astimezone(timezone.utc).replace(tzinfo=None)


def ventanas(dia, corte=8):
    """Las tres guardias que empiezan ese día (hora local) y el día, cerrado a las 08 o a medianoche."""
    if corte not in (0, 8):
        raise ValueError("El día se cierra a las 08:00 o a medianoche")
    otro = dia + timedelta(days=1)
    cortes = [_utc(dia, h) for h, _ in GUARDIAS] + [_utc(otro, GUARDIAS[0][0])]
    return ([Ventana("guardia", n, a, b) for (_, n), a, b in zip(GUARDIAS, cortes, cortes[1:])]
            + [Ventana("dia", "Día completo", _utc(dia, corte), _utc(otro, corte))])


def _toca(s, v, ahora):
    """La salida estuvo, o estaba prevista, dentro de la ventana."""
    if any(s.real):
        desde = min(t for t in s.real if t)
        hasta = s.real[3] or max(ahora, desde)
    else:
        desde, hasta = s.plan[0], s.plan[3]
    return desde < v.fin and hasta > v.inicio


def cierres(salidas, ahora, corte=8):
    """Ventanas con actividad, la más reciente primero. Las que no han acabado también: el informe sale provisional."""
    dias = set()
    for s in salidas:
        d, fin = local(min([*filter(None, s.real), s.plan[0]])).date(), local(max([*filter(None, s.real), s.plan[3]])).date()
        if (fin - d).days > 31:
            raise ValueError(f"{s.unidad}: hay más de un mes entre sus horas, revísalas")
        dias |= {d + timedelta(days=i) for i in range(-1, (fin - d).days + 1)}
    lista = [v for d in dias for v in ventanas(d, corte) if v.inicio <= ahora and any(_toca(s, v, ahora) for s in salidas)]
    return sorted(lista, key=lambda v: (v.fin, v.tipo == "dia"), reverse=True)


def _dentro(tramo, v):
    return max((min(tramo[1], v.fin) - max(tramo[0], v.inicio)) / HORA, 0.0) if tramo else 0.0


def resumen(salidas, v, ahora):
    """Estadística de una ventana. Lo que cruza un relevo se reparte por tiempo entre las dos guardias."""
    hasta, filas = min(ahora, v.fin), []
    for s in salidas:
        if not _toca(s, v, ahora):
            continue
        fila = {"salida": s, "estado": s.estado(hasta), "fuera_h": _dentro(s.tramo(0, 3, hasta), v),
                "zona_h": _dentro(s.tramo(1, 2, hasta), v), "area": None, "millas": None, "esfuerzo": None}
        if (h := s.hechos()) and s.real[2] <= ahora:
            parte = _dentro((s.real[1], s.real[2]), v) / h["horas"]
            fila |= {k: h[k] * parte for k in ("area", "millas", "esfuerzo")}
        filas.append(fila)
    filas.sort(key=lambda f: min([*filter(None, f["salida"].real), f["salida"].plan[0]]))
    hechas = [f for f in filas if f["estado"] != "sin confirmar"]
    suma = lambda k: sum(f[k] or 0 for f in hechas)
    return {"filas": hechas, "previstas": [f["salida"] for f in filas if f["estado"] == "sin confirmar"],
            "total": {"salidas": sum(not f["salida"].viene for f in hechas), "unidades": len({f["salida"].unidad for f in hechas}),
                      **{k: suma(k) for k in ("fuera_h", "zona_h", "area", "millas", "esfuerzo")}},
            "faltan": [f["salida"].unidad for f in hechas if f["area"] is None],
            "hallazgos": [f["salida"].unidad for f in hechas if f["salida"].hallazgo]}


def por_despliegue(filas):
    """[(caso, zona, POC prevista, POS prevista, POS hecha o None)]. Dentro de un despliegue las zonas no se pisan y la POS suma."""
    grupos = {}
    for f in filas:
        grupos.setdefault((f["salida"].caso, f["salida"].despliegue), []).append(f["salida"])
    salida = []
    for (caso, _), g in grupos.items():
        hechas = [s.hechos() for s in g]
        salida.append((caso, g[0].zona, sum(s.poc for s in g), sum(s.poc * s.pod for s in g),
                       sum(h["pos"] for h in hechas) if all(hechas) else None))
    return salida


# ---------- PDF ----------

def _n(v, d=1):
    return "–" if v is None else f"{v:,.{d}f}".replace(",", " ").replace(".", ",")


def _pct(v):
    return "–" if v is None else "> 99 %" if v > .99 else f"{_n(v * 100)} %"


def _h(t, dia=False):
    return "–" if t is None else f"{local(t):%d/%m %H:%M}" if dia else f"{local(t):%H:%M}"


def _horas(v):
    m = round(v * 60)
    return f"{m // 60} h {m % 60:02d}"


class _Papel:
    """Lo común a los informes: estilos, cabecera, tablas y pie."""

    def __init__(self, titulo, subtitulo, ahora, provisional):
        from reportlab.lib.colors import HexColor
        from reportlab.lib.styles import ParagraphStyle
        self.tinta, self.gris, self.linea = HexColor("#16222b"), HexColor("#55646f"), HexColor("#cfd6da")
        self.azul, self.claro, self.aviso = HexColor("#0f4a96"), HexColor("#f3f5f6"), HexColor("#fff4d6")
        base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, textColor=self.tinta)
        e = lambda n, **k: ParagraphStyle(n, parent=base, **k)
        self.base, self.pequeno = base, e("p", fontSize=8, leading=10.5, textColor=self.gris, spaceBefore=3)
        self.h1, self.h2 = e("h1", fontName="Helvetica-Bold", fontSize=18, leading=23), e("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=12, spaceAfter=4)
        self.celda, self.cab = e("c", fontSize=8.5, leading=11), e("t", fontSize=8, leading=10, textColor=self.gris)
        self.der, self.cab_der = ParagraphStyle("cd", parent=self.celda, alignment=2), ParagraphStyle("td", parent=self.cab, alignment=2)
        self.titulo, self.ahora, self.partes = titulo, ahora, []
        self.texto(titulo, self.h1)
        self.texto(subtitulo, self.pequeno)
        if provisional:
            self.ojo("Provisional: la ventana de este informe no ha terminado.")

    def texto(self, t, estilo=None):
        from reportlab.platypus import Paragraph
        self.partes.append(Paragraph(escape(t).replace("\n", "<br/>"), estilo or self.base))

    def ojo(self, t):
        from reportlab.platypus import Paragraph, Spacer, Table
        caja = Table([[Paragraph(escape(t), self.base)]], colWidths=["100%"])
        caja.setStyle([("BACKGROUND", (0, 0), (-1, -1), self.aviso), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])
        self.partes += [Spacer(1, 5), caja]

    def cifras(self, pares):
        """Las cuentas grandes, en una fila."""
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Paragraph, Spacer, Table
        grande = ParagraphStyle("g", parent=self.base, fontName="Helvetica-Bold", fontSize=15, leading=19)
        t = Table([[[Paragraph(escape(v), grande), Paragraph(escape(n), self.pequeno)] for n, v in pares]], colWidths=[f"{100 / len(pares)}%"] * len(pares))
        t.setStyle([("BACKGROUND", (0, 0), (-1, -1), self.claro), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])
        self.partes += [Spacer(1, 8), t]

    def tabla(self, titulos, filas, anchos, numeros=()):
        from reportlab.platypus import Paragraph, Table
        dos = [[Paragraph(escape(str(x)), (self.cab_der if j in numeros else self.cab) if i == 0 else (self.der if j in numeros else self.celda))
                for j, x in enumerate(f)] for i, f in enumerate([titulos, *filas])]
        t = Table(dos, colWidths=[f"{a}%" for a in anchos], repeatRows=1)
        t.setStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, self.linea), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)])
        self.partes.append(t)

    def bytes(self):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate
        salida = BytesIO()

        def pie(c, d):
            c.setFont("Helvetica", 7.5)
            c.setFillColor(self.gris)
            c.drawString(18 * mm, 10 * mm, f"GARBÍ. Generado el {local(self.ahora):%d/%m/%Y a las %H:%M} (hora local). Apoyo y formación, sin validar: no sustituye a los registros oficiales.")
            c.drawRightString(A4[0] - 18 * mm, 10 * mm, str(d.page))
        SimpleDocTemplate(salida, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                          title=self.titulo, author="", creator="GARBÍ").build(self.partes, onFirstPage=pie, onLaterPages=pie)
        return salida.getvalue()


ANCHO = 481                       # puntos útiles de un A4 con estos márgenes


def _cronologia(papel, filas, v, hasta):
    """Una barra por salida: gris fuera de base, azul buscando. Solo horas reales."""
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    izq, alto = 135, 17
    total = 20 + alto * len(filas)
    d = Drawing(ANCHO, total)
    x = lambda t: izq + (min(max(t, v.inicio), v.fin) - v.inicio) / (v.fin - v.inicio) * (ANCHO - izq - 12)
    horas = (v.fin - v.inicio) / HORA
    paso = 1 if horas <= 10 else 3
    for k in range(0, int(horas) + 1, paso):
        q = v.inicio + k * HORA
        d.add(Line(x(q), 14, x(q), total, strokeColor=papel.linea, strokeWidth=0.4))
        d.add(String(x(q), 3, f"{local(q):%H}", fontName="Helvetica", fontSize=7, fillColor=papel.gris, textAnchor="middle"))
    for i, f in enumerate(filas):
        s, y = f["salida"], total - alto * (i + 1)
        nombre = s.unidad if len(s.unidad) <= 27 else s.unidad[:25] + "..."
        d.add(String(0, y + 5, nombre, fontName="Helvetica", fontSize=8, fillColor=papel.tinta))
        for tramo, color, h in ((s.tramo(0, 3, hasta), papel.linea, 5), (s.tramo(1, 2, hasta), papel.azul, 10)):
            if tramo and tramo[1] > v.inicio and tramo[0] < v.fin:
                d.add(Rect(x(tramo[0]), y + 8 - h / 2, max(x(tramo[1]) - x(tramo[0]), 1), h, fillColor=color, strokeColor=None))
    papel.partes.append(d)
    papel.texto("Barra gris: fuera de base. Barra azul: buscando en zona. Eje en horas locales.", papel.pequeno)


def _croquis(papel, s):
    """La zona y la traza pedidas, con la costa si cae cerca."""
    from reportlab.graphics.shapes import Drawing, Line, Polygon, PolyLine, Rect, String
    from reportlab.lib.colors import HexColor
    from .geo import a_geo
    from .unidades import _tierra
    if len(s.vertices) < 3:
        return
    v = np.array(s.vertices, float)
    lat0, lon0 = v.mean(axis=0)
    plano = lambda p: np.column_stack(a_plano(*np.array(p, float).T, lat0, lon0))
    zona, alto = plano(s.vertices), 230
    medio = np.abs(zona).max(axis=0) * 1.25
    e = min(ANCHO / 2 / medio[0], alto / 2 / medio[1])
    q = lambda p: (np.array(p) * e + (ANCHO / 2, alto / 2)).ravel().tolist()
    d = Drawing(ANCHO, alto)
    d.add(Rect(0, 0, ANCHO, alto, fillColor=HexColor("#e6f0f7"), strokeColor=papel.linea, strokeWidth=0.5))
    lado = 5
    cx, cy = np.meshgrid(np.arange(lado / 2, ANCHO, lado), np.arange(lado / 2, alto, lado))
    la, lo = a_geo((cx.ravel() - ANCHO / 2) / e, (cy.ravel() - alto / 2) / e, lat0, lon0)
    for px, py in np.column_stack([cx.ravel(), cy.ravel()])[np.asarray(_tierra(la, lo), bool)]:
        d.add(Rect(px - lado / 2, py - lado / 2, lado, lado, fillColor=HexColor("#e2dbc8"), strokeColor=None))
    if len(s.puntos) > 1:
        d.add(PolyLine(q(plano(s.puntos)), strokeColor=papel.azul, strokeWidth=0.7))
    d.add(Polygon(q(zona), fillColor=None, strokeColor=papel.tinta, strokeWidth=1.4))
    mn = next(m for m in (50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.01) if m * e <= 110)
    d.add(Line(12, 14, 12 + mn * e, 14, strokeColor=papel.tinta, strokeWidth=1.5))
    d.add(String(12, 18, f"{mn:g} mn".replace(".", ","), fontName="Helvetica", fontSize=8, fillColor=papel.tinta))
    d.add(Line(ANCHO - 16, alto - 34, ANCHO - 16, alto - 16, strokeColor=papel.tinta, strokeWidth=1.2))
    d.add(String(ANCHO - 16, alto - 12, "N", fontName="Helvetica-Bold", fontSize=8, fillColor=papel.tinta, textAnchor="middle"))
    papel.partes.append(d)
    papel.texto("Traza ordenada, sin contrastar con el AIS.", papel.pequeno)


def informe_unidad(s, ahora):
    papel = _Papel(f"Informe de salida · {s.unidad}", f"{s.caso} · {s.zona} · {', '.join(s.objetos)} · {_h(s.plan[0], True)}", ahora, False)
    h = s.hechos()
    if s.hallazgo:
        papel.ojo("Con hallazgo: ver observaciones.")
    if not h:
        papel.ojo("Faltan datos reales (entrada, salida de zona o parte hecha): no es posible calcular la superficie buscada.")
    else:
        papel.cifras([("en zona", _horas(h["horas"])), ("de su zona", f"{_n(s.hecho * 100, 0)} %"), ("área buscada, mn²", _n(h["area"])), ("POD", _pct(h["pod"])), ("POS", _pct(h["pos"]))])
    papel.texto("Previsto y realizado", papel.h2)
    par = lambda t: "–" if t is None else f"{_h(t, True)} ({t:%H:%M} UTC)"
    horas = (s.plan[2] - s.plan[1]) / HORA
    esfuerzo = s.busqueda_kt * UTIL * horas * s.barrido_mn
    hecho = lambda k, d=1: _n(h[k], d) if h else "–"
    papel.tabla(["", "Previsto", "Realizado"], [
        *[[n, par(s.plan[i]), par(s.real[i])] for i, n in enumerate(("Salida de la zona anterior" if s.viene else "Salida de base", "Entrada en zona", "Salida de zona", "Cambio de zona" if s.sigue else "Llegada a base"))],
        ["Tiempo en zona", _horas(horas), _horas(h["horas"]) if h else "–"],
        ["Área, mn²", _n(s.area_mn2), hecho("area")],
        ["Millas de búsqueda", _n(s.busqueda_kt * UTIL * horas, 0), hecho("millas", 0)],
        ["Esfuerzo (Z), mn²", _n(esfuerzo), hecho("esfuerzo")],
        ["Cobertura (C)", _n(s.cobertura), hecho("cobertura")],
        ["POD", _pct(s.pod), _pct(h["pod"]) if h else "–"],
        ["POS", _pct(s.poc * s.pod), _pct(h["pos"]) if h else "–"]], (34, 33, 33))
    papel.texto(f"Búsqueda a {_n(s.busqueda_kt, 0)} kt, ancho de barrido {_n(s.barrido_mn, 2)} mn y 85 % del tiempo en zona aprovechado. "
                "Los valores realizados se calculan con las horas y el porcentaje de zona confirmados, con distribución uniforme de la POC en la zona.", papel.pequeno)
    papel.texto("Zona", papel.h2)
    _croquis(papel, s)
    if s.notas:
        papel.texto("Observaciones", papel.h2)
        papel.texto(s.notas)
    if s.avisos:
        papel.texto("Avisos del despliegue", papel.h2)
        for a in s.avisos:
            papel.texto(f"• {a}")
    return papel.bytes()


def informe_ventana(salidas, v, ahora):
    r, a, b = resumen(salidas, v, ahora), local(v.inicio), local(v.fin)
    titulo = f"Informe diario · {a:%d/%m/%Y}" if v.tipo == "dia" else f"Informe de guardia · {v.nombre} · {a:%d/%m/%Y}"
    papel = _Papel(titulo, f"De {a:%d/%m %H:%M} a {b:%d/%m %H:%M}, hora local ({v.inicio:%H:%M} a {v.fin:%H:%M} UTC)", ahora, ahora < v.fin)
    t, hasta = r["total"], min(ahora, v.fin)
    if r["hallazgos"]:
        papel.ojo(f"Con hallazgo: {', '.join(r['hallazgos'])}.")
    papel.cifras([("salidas", str(t["salidas"])), ("fuera de base, total de unidades", _horas(t["fuera_h"])), ("en zona, total de unidades", _horas(t["zona_h"])),
                  ("millas de búsqueda", _n(t["millas"], 0)), ("área buscada, mn²", _n(t["area"]))])
    if r["faltan"]:
        papel.ojo(f"No computadas en área, millas ni esfuerzo, por búsqueda en curso o falta de datos: {', '.join(r['faltan'])}.")
    if r["filas"]:
        papel.texto("Cronología", papel.h2)
        _cronologia(papel, r["filas"], v, hasta)
        papel.texto("Unidades", papel.h2)
        papel.tabla(["Unidad", "Caso", "Salida", "Base", "En zona", "Área mn²", "Millas", "Z mn²", "Estado al cierre"],
                    [[f["salida"].unidad, f["salida"].caso, _h(f["salida"].real[0]), _h(f["salida"].real[3]) if f["estado"] != "en la mar" else "–", _horas(f["zona_h"]),
                      _n(f["area"]), _n(f["millas"], 0), _n(f["esfuerzo"]), f["estado"]] for f in r["filas"]],
                    (20, 16, 8, 8, 10, 9, 8, 8, 13), range(4, 8))
        papel.texto("Búsquedas", papel.h2)
        papel.tabla(["Caso", "Zona", "POC prevista", "POS prevista", "POS realizada"],
                    [[c, z, _pct(p), _pct(q), _pct(h)] for c, z, p, q, h in por_despliegue(r["filas"])], (28, 30, 14, 14, 14), (2, 3, 4))
        papel.texto("La POS corresponde a la búsqueda completa de las unidades indicadas, incluso si abarca un relevo. No es acumulable entre búsquedas distintas, por la deriva y el posible solape de zonas.", papel.pequeno)
    else:
        papel.texto("Sin salidas confirmadas en esta ventana.")
    if r["previstas"]:
        papel.texto("Salidas previstas sin confirmar", papel.h2)
        papel.tabla(["Unidad", "Caso", "Salida prevista", "Regreso previsto"],
                    [[s.unidad, s.caso, _h(s.plan[0], True), _h(s.plan[3], True)] for s in r["previstas"]], (34, 30, 18, 18))
        papel.texto("No computan en los totales.", papel.pequeno)
    notas = [f["salida"] for f in r["filas"] if f["salida"].notas]
    if notas:
        papel.texto("Observaciones", papel.h2)
        for s in notas:
            papel.texto(f"{s.unidad}: {s.notas}")
    papel.texto("Horas y porcentaje realizado, según registro manual. Millas y esfuerzo estimados con la velocidad de búsqueda y el 85 % del tiempo en zona, sin contrastar con el AIS.", papel.pequeno)
    return papel.bytes()
