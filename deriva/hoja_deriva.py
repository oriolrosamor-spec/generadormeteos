"""Informe de una deriva en PDF: hacia atrás, de dónde pudo venir; hacia delante, dónde estará. Aún sin despliegue."""
from dataclasses import dataclass, field
from datetime import datetime
from itertools import zip_longest

import numpy as np

from .accion import ANCHO, GRIS, NARANJA, NAVY, TEAL, _componer, _datos, _fichas, _fuentes, _lienzo, _ojo, _p, _par, _punto_partida, _tarjeta, _titulo
from .despliegue import pod
from .geo import a_plano, rumbo, texto_posicion
from .informe import _n, local
from .reporte import _rayada

RUMBOS = "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO".split()
RUMBO = dict(zip("N NE E SE S SO O NO".split(), "norte,noreste,este,sureste,sur,suroeste,oeste,noroeste".split(",")))
# Boyas reales y las tres corrientes combinadas (validacion/README.md): horas -> fallo del centro, el de suponer que no se mueve, acierto de la zona amplia.
MEDIDO = {True: (63, {6: (1.3, 2.3, 100), 12: (2.5, 3.4, 98), 24: (4.6, 6.6, 97), 48: (8.7, 11.1, 95), 72: (13.6, 18.3, 95)}),
          False: (62, {6: (1.8, 2.1, 100), 12: (2.8, 3.7, 98), 24: (4.9, 5.5, 100), 48: (8.1, 11.0, 95)})}


@dataclass(frozen=True)
class Paso:
    """Un horizonte. `prioritaria` y `amplia`: (lat, lon, mn², vértices); hacia atrás, solo de lo que venía de mar abierto."""
    horas: float
    instante: datetime
    costa: float
    viento: tuple
    corriente: tuple
    prioritaria: tuple | None = None
    amplia: tuple | None = None
    relieve: dict | None = None
    puntos: tuple = ()             # muestra de lo que está en la costa
    pocs: tuple = (0.5, 0.9)       # lo que encierra de verdad cada recuadro


@dataclass(frozen=True)
class Aceptada:
    """La búsqueda que ha aceptado quien coordina. `unidades`: (nombre, entrada, fin, mn², POC, POD, POS)."""
    horas: float
    hora: datetime
    propia: bool
    elegida: bool
    vertices: tuple
    area: float
    poc: float
    pos: float
    optima: float | None
    unidades: tuple


@dataclass(frozen=True)
class Trafico:
    """El cruce con AIS. `barcos`: (id, nombre, tipo, instante, hace_h, lat, lon, nivel, relativa, con huecos)."""
    ventana: tuple
    total: int
    inventado: bool
    barcos: tuple
    avisos: tuple = ()


@dataclass(frozen=True)
class Viaje:
    """Salió hacia un sitio y no llegó. No hay hora ni punto de partida de la deriva: el informe va por horas de reloj."""
    salida: tuple                  # (primera, última) hora posible
    nudos: tuple
    origen: str
    destino: str
    destinos: tuple                # (lat, lon)

    @property
    def margen_h(self):
        return (self.salida[1] - self.salida[0]).total_seconds() / 3600


@dataclass(frozen=True)
class Deriva:
    nombre: str
    objeto: str
    atras: bool
    lkp: tuple
    inicio: datetime
    ultima: datetime
    pasos: tuple
    fuentes: dict
    avisos: tuple = ()
    simulacion: bool = True
    hasta: tuple | None = None
    busqueda: Aceptada | None = None
    ais: Trafico | None = None
    viaje: Viaje | None = None
    version: int = field(default=1, init=False)

    def __post_init__(self):
        if not self.pasos:
            raise ValueError("No hay ningún horizonte calculado")
        if not any(p.amplia for p in self.pasos) and not any(p.costa for p in self.pasos):
            raise ValueError("El informe necesita el método Monte Carlo")

    @property
    def rotulo(self):
        return "Hallazgo" if self.atras else "Salida" if self.viaje else None


def _pct(v):
    return f"{v * 100:.0f} %"


def _area(v):
    return f"{v:,.0f}".replace(",", ".") if v >= 10 else _n(v)


def _h(p):
    return f"{p.horas:g}".replace(".", ",") + " h"


def _lejos(d, zona):
    """(millas, rumbo) desde la posición de partida."""
    x, y = (float(v) for v in a_plano(*zona[:2], *(d.hasta or d.lkp)))
    return float(np.hypot(x, y)), float(rumbo(x, y)) if x or y else 0.0


def _al(r):
    return RUMBOS[int((r + 11.25) // 22.5) % 16]


def curvas(densidad, partes=(0.5, 0.75, 0.9)):
    """{parte: altura} de la curva que encierra esa parte de la probabilidad en la menor superficie."""
    v = np.sort(np.asarray(densidad, float).ravel())[::-1]
    suma = np.cumsum(v)
    return {q: float(v[min(int(np.searchsorted(suma, q * suma[-1])), len(v) - 1)]) for q in partes}


def sitio(linea, ocupados, hueco):
    """El punto más bajo de la curva que no pisa a otro rótulo; si no hay, el más alejado de todos."""
    lejos = np.min([np.maximum(abs(linea[:, 0] - a) / 2.2, abs(linea[:, 1] - b)) for a, b in ocupados], axis=0) if ocupados else np.full(len(linea), np.inf)
    libres = np.flatnonzero(lejos >= hueco)
    return tuple(float(x) for x in linea[libres[linea[libres, 1].argmin()] if len(libres) else lejos.argmax()])


def _en_blanco(lienzo, q, r, centro, lkp, ancho, alto):
    """Curvas con su porcentaje y centro del datum, en blanco. Un filo azul las separa del mar claro."""
    from contourpy import contour_generator
    from reportlab.graphics.shapes import Circle, PolyLine, String
    from reportlab.lib.colors import HexColor
    blanco, filo = HexColor("#ffffff"), HexColor("#0d2f5e")

    def rotulo(x, y, t, tam, ancla="middle"):
        for a, b in ((-0.6, 0), (0.6, 0), (0, -0.6), (0, 0.6), (-0.4, -0.4), (0.4, 0.4), (-0.4, 0.4), (0.4, -0.4)):
            lienzo.add(String(x + a, y + b, t, fontName="Inter-Bold", fontSize=tam, fillColor=filo, textAnchor=ancla))
        lienzo.add(String(x, y, t, fontName="Inter-Bold", fontSize=tam, fillColor=blanco, textAnchor=ancla))
    v = np.array(r["valores"], float).reshape(r["filas"], r["columnas"])
    lats = r["sur"] + (np.arange(r["filas"]) + 0.5) * (r["norte"] - r["sur"]) / r["filas"]
    lons = r["oeste"] + (np.arange(r["columnas"]) + 0.5) * (r["este"] - r["oeste"]) / r["columnas"]
    trazos, rotulos, ocupados = contour_generator(lons, lats, v), [], [tuple(x) for x in np.array(q([lkp, *([centro] if centro else [])])).reshape(-1, 2)]
    x, y = ocupados[0]
    ocupados += [(x + 30, y + 8), (x + 62, y + 8)]      # el rótulo de la partida, a su derecha
    for parte, altura in curvas(v).items():
        lineas = [np.array(q(l[:, ::-1])).reshape(-1, 2) for l in trazos.lines(altura) if len(l) > 8]
        for l in lineas:
            for color, grueso, opaco in ((filo, 1.5, 0.35), (blanco, 0.8, 1)):
                lienzo.add(PolyLine(l.ravel().tolist(), strokeColor=color, strokeWidth=grueso, strokeOpacity=opaco))
        if lineas:
            l = max(lineas, key=len)
            dentro = l[(l[:, 0] > 14) & (l[:, 0] < ancho - 14) & (l[:, 1] > 12) & (l[:, 1] < alto - 16)]
            if len(dentro):
                x, y = sitio(dentro, ocupados, 10)
                ocupados.append((x, y))
                rotulos.append((x, y - 2.5, f"{parte * 100:.0f} %"))
    for x, y, t in rotulos:
        rotulo(x, y, t, 6.8)
    if centro:
        x, y = q([centro])
        lienzo.add(Circle(x, y, 3.2, fillColor=blanco, strokeColor=filo, strokeWidth=0.8))
        rotulo(x, y + 6, "Centro", 7)


def _mapa(ancho, alto, d, p):
    from PIL import Image as Foto
    from reportlab.graphics.shapes import Circle, Image, Polygon
    from reportlab.lib.colors import HexColor
    zonas = [z for z in (p.amplia, p.prioritaria) if z]
    lejos = [v for z in zonas for v in z[3]] or list(p.puntos)
    lienzo, q, texto, cerrar = _lienzo(ancho, alto, [*lejos, d.lkp, *(d.viaje.destinos if d.viaje else [d.hasta] if d.hasta else [])])
    if p.relieve:
        r = p.relieve
        v = np.array(r["valores"], float).reshape(r["filas"], r["columnas"])[::-1] / 1000
        mar, claro, medio, fuerte = (np.array(c, float) for c in ((231, 240, 247), (160, 200, 240), (57, 135, 229), (13, 47, 94)))
        color = np.stack([np.interp(v, (0, 0.05, 0.15, 0.5, 1), (mar[k], mar[k], claro[k], medio[k], fuerte[k])) for k in range(3)], axis=-1)
        foto = Foto.fromarray(color.astype("uint8")).resize((r["columnas"] * 4, r["filas"] * 4), Foto.BICUBIC)
        x0, y0, x1, y1 = q([(r["sur"], r["oeste"]), (r["norte"], r["este"])])
        lienzo.contents.insert(1, Image(x0, y0, x1 - x0, y1 - y0, foto))
    for x, y in np.array(q(p.puntos)).reshape(-1, 2) if len(p.puntos) else ():
        lienzo.add(Circle(float(x), float(y), 1.3, fillColor=HexColor("#e8731a"), fillOpacity=0.5, strokeColor=None))
    for z, grosor in zip((p.amplia, p.prioritaria), (0.8, 1.8)):
        if z:
            lienzo.add(Polygon(q(z[3]), fillColor=None, strokeColor=HexColor(NAVY[0]), strokeWidth=grosor))
    if d.busqueda and d.busqueda.horas == p.horas:
        lienzo.add(Polygon(q(d.busqueda.vertices), fillColor=None, strokeColor=HexColor(NARANJA), strokeWidth=2))
    if p.relieve:
        _en_blanco(lienzo, q, p.relieve, p.prioritaria and p.prioritaria[:2], d.lkp, ancho, alto)
    for x, y in np.array(q(d.viaje.destinos)).reshape(-1, 2) if d.viaje else ():
        lienzo.add(Circle(float(x), float(y), 3, fillColor=HexColor("#17636a"), strokeColor=HexColor("#ffffff"), strokeWidth=1))
    _punto_partida(lienzo, q, texto, d)
    return cerrar()


def _por_milla(p):
    """Con una zona enorme, lo poco que se gana al barrer: el POC por milla es bajo, y el POS no puede pasar del POC de lo barrido."""
    z = p.prioritaria
    if not z or z[2] < 500:
        return None
    una = p.pocs[0] / z[2] * 100
    return (f"Probabilidad muy repartida: dentro del 50 %, cada mn² tiene un POC de alrededor del {_n(una, 3 if una < 0.1 else 2)} %. Barrer 100 mn² da un POC de alrededor del {_n(una * 100, 1)} %, "
            "y el POS no pasa de ahí por alto que sea el POD. Repartir los medios por toda la zona baja también el POD.")


def _cuando(d, p):
    return f"{local(p.instante):%d/%m %H:%M}" if d.viaje else ("" if d.atras else "+") + _h(p)


def _conclusion(d):
    """[(cuándo, texto)] de cada horizonte."""
    filas = []
    for p in d.pasos:
        z, partes = p.prioritaria, []
        if z:
            mn, r = _lejos(d, z)
            sitio = f"a unas {_n(mn, 0 if mn >= 10 else 1)} mn al {_al(r)} ({texto_posicion(*z[:2])})"
        if d.viaje:          # una línea por hora, para que quepa todo en la primera página
            if z:
                partes.append(f"Centro {texto_posicion(*z[:2])}. 50 %: {_area(z[2])} mn² · 90 %: {_area(p.amplia[2])} mn².")
            if p.costa >= 0.05:
                partes.append(f"Costa: {_pct(p.costa)}, buscar por tierra.")
        elif d.atras:
            if p.costa >= 0.5:
                partes.append(f"Sobre todo la propia costa: el {_pct(p.costa)} estaba pegado a ella." + (f" El resto, en mar abierto, con centro {sitio}." if z else ""))
            else:
                partes.append(f"Mar abierto, con centro {sitio}." if z else "Sin zona de mar abierto.")
                if p.costa >= 0.1:
                    partes.append(f"O la misma costa: el {_pct(p.costa)} estaba pegado a ella.")
            if p.horas > 24:
                partes.append("Orientativo." if p.horas <= 48 else "Solo vale la dirección general.")
        else:
            if z:
                partes.append(f"Centro {sitio}. Para buscar: {_area(z[2])} mn² (50 %) o {_area(p.amplia[2])} mn² (90 %).")
            if p.costa >= 0.05:
                partes.append(f"El {_pct(p.costa)} habrá llegado a la costa: incluir búsqueda por tierra.")
        filas.append((_cuando(d, p), " ".join(partes)))
    return filas


def _cuatro(pasos):
    """Los que caben en una página de mapas. Los lejanos son los menos fiables: se quedan en la tabla."""
    return pasos[:4]


def _aceptada(b, color, fuerte, nota):
    de = "Personalizada" if b.propia else "La elegida por GARBÍ para sacar el máximo a estas unidades" if b.elegida else "Con la cobertura puesta a mano"
    hl = lambda t: f"{local(t):%d/%m %H:%M}"
    p1 = lambda v: f"{_n(v * 100)} %"
    pos = p1(b.pos) + (f". La de GARBÍ daba {p1(b.optima)}" if b.optima is not None else "")
    return [_titulo(8, "Búsqueda aceptada", "Accepted search plan", color),
            _datos([("Zona", f"{de}. Para +{b.horas:g} h. {_n(b.area)} mn²".replace(f"{b.horas:g}", f"{b.horas:g}".replace(".", ","), 1)), ("Vértices", " · ".join(texto_posicion(*v) for v in b.vertices)),
                    ("Probabilidad de éxito", pos), ("Aceptada", f"{hl(b.hora)} local")], color, parte=0.22), _p("", 4),
            _rayada(("UNIDAD", "ENTRA, LOCAL", "TERMINA, LOCAL", "MN²", "POC", "POD", "POS"),
                    [[fuerte(n), _p(hl(e)), _p(hl(f)), _p(_n(a)), _p(p1(c)), _p(p1(dd)), _p(p1(s))] for n, e, f, a, c, dd, s in b.unidades], (0.25, 0.16, 0.17, 0.1, 0.1, 0.11, 0.11)),
            nota("Horas de llegada y de dejar la zona. El detalle de cada unidad, en su SAR Action.")]


COBERTURAS = 0.25, 0.5, 1, 1.5


def _probabilidades(d, color, fuerte, nota):
    """POC de cada zona y, sin unidades todavía, lo que daría la primera según cuánto se barra. Con búsqueda aceptada, manda la suya."""
    con = [p for p in d.pasos if p.prioritaria and p.amplia]
    if not con:
        return []
    milla = lambda p: _n(p.pocs[0] / p.prioritaria[2] * 100, 3 if p.prioritaria[2] > 500 else 1 if p.prioritaria[2] < 20 else 2) + " %"
    partes = [_titulo(6, "POC, POD y POS", "Probability of containment, detection and success", color),
              _rayada(("HORA LOCAL" if d.viaje else "DESDE LA PARTIDA", "POC RECUADRO DEL 50 %", "POC RECUADRO DEL 90 %", "POC POR MN², EN EL DEL 50 %"),
                      [[fuerte(_cuando(d, p)), _p(_pct(p.pocs[0])), _p(_pct(p.pocs[1])), _p(milla(p))] for p in con], (0.2, 0.25, 0.25, 0.3)),
              nota("POC: que esté dentro de la zona. POD: que se le vea si está. POS = POC × POD: encontrarlo.")]
    if d.busqueda:
        b = d.busqueda
        return [*partes, _p(f"Con la búsqueda aceptada: POC {_n(b.poc * 100)} %, POD {_n(b.pos / b.poc * 100 if b.poc else 0)} %, POS {_n(b.pos * 100)} %. Por unidades, en el apartado 8.", 8.4, 11.4)]
    p, (poc, _) = con[0], con[0].pocs
    return [*partes, _p(f"Orientativo, aún sin unidades: barriendo entero el recuadro del 50 % de {_cuando(d, p)}, de {_area(p.prioritaria[2])} mn².", 8.4, 11.4, spaceBefore=6, spaceAfter=3),
            _rayada(("COBERTURA", "HAY QUE BARRER", "POC", "POD", "POS"), [[fuerte(_n(c, 2)), _p(f"{_area(c * p.prioritaria[2])} mn²"), _p(_pct(poc)), _p(_pct(pod(c, False))), _p(_pct(poc * pod(c, False)))] for c in COBERTURAS], (0.2, 0.26, 0.18, 0.18, 0.18)),
            nota("Mn² que barren entre todas las unidades: anchura de barrido × velocidad × horas. POD de una sola búsqueda en condiciones normales. Al desplegar, GARBÍ pone los de cada unidad.")]


def _trafico(a, color, fuerte, nota):
    from reportlab.platypus import Spacer
    donde = lambda n: "Zona más probable" if n <= 0.5 else "Zona amplia" if n <= 0.9 else "Rozando la amplia"
    h = lambda v: _n(v, 1 if 0 < v < 10 else 0)
    partes = [_titulo(7, "Barcos con AIS por la zona", "AIS traffic match", color)]
    if a.inventado:
        partes += [_ojo(["Estos barcos son inventados, para probar. No existen."], "SIMULACIÓN"), Spacer(1, 5)]
    texto = f"Suponiendo que llevaba en el agua entre {h(a.ventana[0])} y {h(a.ventana[1])} horas. " + (
        f"De {a.total} barcos con señal, los que coinciden en sitio y hora, de más a menos." if a.barcos else f"Ninguno de los {a.total} barcos con señal coincide en sitio y hora.")
    partes += [_p(texto, 8.4, 11.4), Spacer(1, 4)]
    if a.barcos:
        partes.append(_rayada(("BARCO", "TIPO", "HORA LOCAL", "HACE", "POSICIÓN", "PASÓ POR", "FRENTE AL 1.º"),
                              [[fuerte(n or f"MMSI {i}"), _p(t or "–"), _p(f"{local(c):%d/%m %H:%M}"), _p(f"{h(k)} h"), _p(texto_posicion(la, lo)), _p(donde(v) + (". Con huecos de señal" if q else "")), _p(_pct(r))]
                               for i, n, t, c, k, la, lo, v, r, q in a.barcos], (0.18, 0.12, 0.12, 0.08, 0.19, 0.19, 0.12)))
    partes.append(nota(" ".join(["Dice a quién preguntar, no quién fue. Muchas embarcaciones pequeñas no llevan AIS y no salen aquí.", *(f"{x}." for x in a.avisos if not a.inventado)])))
    return partes


def informe_deriva(d, ahora):
    from reportlab.platypus import KeepTogether, PageBreak, Spacer
    _fuentes()
    color, atras = NAVY if d.atras else TEAL, d.atras
    fuerte = lambda t: _p(t, 8.4, None, color[0], "Inter-Bold")
    nota = lambda t: _p(t, 7.4, 10, GRIS, "Inter-Italic", spaceBefore=3)
    # Hacia delante se cuenta desde la última posición, no desde ahora: «dentro de» engañaría.
    cuando, mas = ("HACE", "") if atras else ("DESDE LA PARTIDA", "+")
    w = d.viaje
    if w:
        cuando = "HORA LOCAL"
    base = d.lkp if d.viaje else d.hasta or d.lkp
    cerca = min(d.pasos, key=lambda p: abs(p.horas - 24))
    hacia = "–"
    if cerca.prioritaria:
        mn, r = _lejos(d, cerca.prioritaria)
        hacia = RUMBO["N NE E SE S SO O NO".split()[int((r + 22.5) // 45) % 8]].capitalize() if mn >= 0.5 else "Sin moverse"
    persona = "ersona" in d.objeto
    ola = lambda v, de: "nulo" if v[1] < 0.05 else f"{round(v[0]) % 360:03d}° · {_n(v[1], de)} kt"
    ancho = (ANCHO - 10) / 2
    cartas = [("Tiempo en el agua", "LO QUE MÁS AYUDA", "El que estime el forense o el último contacto. Con él se elige una sola fila de la tabla."),
              ("Hora y posición exactas", "DEL HALLAZGO", "Y si flotaba o estaba varado: si llevaba horas en la roca, el reloj empieza antes."),
              ("Lo que llevaba", "MODELO, MARCAS, ESTADO", "Chaleco, ropa o equipo: dicen de qué embarcación viene y cómo flotaba."),
              ("Avisos y restos", "ÚLTIMOS DÍAS", "Desaparecidos, embarcaciones sin noticias, objetos en la costa y trazas AIS.")] if atras else [
              ("Posición y hora", "LO QUE MÁS AYUDA", "Cada milla y cada minuto de error al principio se arrastra durante todo el cálculo."),
              ("Qué se busca", "OBJETO Y FLOTACIÓN", "Con o sin chaleco, balsa con o sin ancla: cambia cuánto lo empuja el viento."),
              ("Unidades", "SIGUIENTE PASO", "Desplegar en GARBÍ reparte la zona y saca el SAR Action de cada unidad."),
              ("Lo ya buscado", "SI NO APARECE", "Con «Actualizar plan de acción» se descuenta lo buscado y la zona cambia.")]
    if w:
        cartas[:2] = [("Hora y punto de salida", "LO QUE MÁS AYUDA", "Cada hora de margen en la salida y cada milla de costa agrandan la zona."),
                      ("Último contacto", "LLAMADA, MÓVIL, AVISTAMIENTO", "Una sola posición y hora en el mar vale más que toda la derrota supuesta.")]
    t = [_tarjeta(*c, color, ancho) for c in cartas]
    cierre = KeepTogether([_titulo(3, "Qué cerraría el origen" if atras else "Qué lo mejora", "What would narrow it down", color), _par(t[0], t[1], ancho), Spacer(1, 7), _par(t[2], t[3], ancho)])
    partes = [
        _fichas([(f"{local(w.salida[0]):%H:%M}", "Primera salida posible" if w.margen_h else "Hora de salida", f"{local(w.salida[0]):%d/%m}, hora local"),
                 (f"{local(cerca.instante):%H:%M}", "Hora de esta zona", f"{local(cerca.instante):%d/%m}, hora local"),
                 (f"{_area(cerca.amplia[2])} mn²" if cerca.amplia else "–", "Zona del 90 %", "Area with 90 % of the probability"),
                 (_pct(cerca.costa), "En la costa", "Along the shore")]) if w else
        _fichas([(f"{local(d.ultima):%H:%M}", "Hora de partida", f"{local(d.ultima):%d/%m}, hora local"),
                 (hacia, "De dónde pudo venir" if atras else "Hacia dónde va", f"{'Likely origin' if atras else 'Drifting to'}, {mas}{_h(cerca)}"),
                 (_h(cerca) if not cerca.amplia else f"{_area(cerca.amplia[2])} mn²", f"Zona del 90 %, {mas}{_h(cerca)}", "Area with 90 % of the probability"),
                 (_pct(cerca.costa), f"En la costa, {mas}{_h(cerca)}", "Along the shore")]),
        Spacer(1, 7),
        _ojo(["Si hubo naufragio, puede haber más personas en el agua o en la costa, y con vida. Este informe mira hacia atrás: no sustituye a una búsqueda.",
              "Dice de dónde pudo venir. No dice qué pasó, ni a qué hora cayó al agua."] if atras else
             [*([f"No se sabe dónde se paró{f', y la hora de salida tiene {_n(w.margen_h, 0)} h de margen' if w.margen_h else ''}: por eso la zona es tan grande."] if w else []),
              "Dice dónde puede estar, no dónde está. Usa la zona entera y no el centro.", *([_por_milla(cerca)] if _por_milla(cerca) else []),
              "Con datos nuevos de viento y corriente, vuelve a calcular antes de salir."], "ANTES DE NADA"),
        _titulo(1, "Conclusión", "Conclusion", color),
        _rayada(("SI LLEVABA A LA DERIVA" if atras else cuando, "POSIBLE ZONA DE ORIGEN" if atras else "DÓNDE PUEDE ESTAR"), [[fuerte(a), _p(b)] for a, b in _conclusion(d)], (0.16, 0.84) if w else (0.22, 0.78)),
        _titulo(2, "Punto de partida", "Starting point", color),
        _datos([("Objeto", d.objeto), ("Salida", w.origen), ("Destino", w.destino),
                ("Hora de salida", " a ".join(f"{local(t):%d/%m/%Y %H:%M}" for t in dict.fromkeys(w.salida)) + " local"),
                ("Velocidad", " a ".join(_n(v, 0 if v == int(v) else 1) for v in dict.fromkeys(w.nudos)) + " kt"),
                ("A la deriva", f"Desde una hora que no se sabe, como tarde el {local(d.ultima):%d/%m %H:%M} local"), *d.fuentes.items()] if w else
               [("Objeto", d.objeto), ("Hallazgo" if atras else "Inicio de la derrota" if d.hasta else "Última posición", texto_posicion(*d.lkp)),
                *([("Fin de la derrota", texto_posicion(*d.hasta))] if d.hasta else []),
                ("Hora", f"{local(d.inicio):%d/%m/%Y %H:%M} local ({d.inicio:%H:%M} UTC)" + (f" a {local(d.ultima):%d/%m %H:%M}" if d.hasta else "")),
                *((k, v) for k, v in d.fuentes.items())], color, parte=0.22),
        cierre, PageBreak(), _titulo(4, "Dónde pudo estar" if atras else "Dónde estará", "Possible positions", color),
        _p("Azul: más oscuro, más probable. Curvas blancas: la menor superficie que encierra ese porcentaje. " + ("Naranja: pegado a la costa. " if any(len(p.puntos) for p in d.pasos) else "")
           + f"Recuadro grueso, el 50 %; fino, el 90 %{' de lo que venía de mar abierto' if atras else ''}. Lo que pisa tierra no cuenta." + (" Punto verde: destino." if w else "")
           + (" Recuadro naranja: la búsqueda aceptada." if d.busqueda and any(p.horas == d.busqueda.horas for p in _cuatro(d.pasos)) else "")
           + (" Las demás horas, en la tabla." if len(d.pasos) > 4 else ""), 8.2, 11), Spacer(1, 5)]
    mapas = []
    for p in _cuatro(d.pasos):
        cab = _p(("" if w else f"{'Hace ' if atras else '+'}{_h(p)} · ") + f"{local(p.instante):%d/%m, %H:%M} local", 9.5, 12, color[0], "Inter-Bold")
        mapas.append([cab, _p(f"{_pct(p.costa)} en la costa" + (f" · 50 %: {_area(p.prioritaria[2])} mn² · 90 %: {_area(p.amplia[2])} mn²" if p.prioritaria and p.amplia else ""), 7.6, 11, GRIS), _mapa(ancho, 285, d, p)])
    for izq, der in zip_longest(mapas[::2], mapas[1::2], fillvalue=""):
        partes += [_par(izq, der, ancho), Spacer(1, 9)]
    con = [p for p in d.pasos if p.prioritaria and p.amplia]
    partes += [PageBreak(), _titulo(5, "Zonas con coordenadas", "Areas and coordinates", color)]
    filas = []
    for p in d.pasos:
        z = p.prioritaria
        lejos = f"{_n(_lejos(d, z)[0], 0 if _lejos(d, z)[0] >= 10 else 1)} mn al {_al(_lejos(d, z)[1])}" if z else "–"
        filas.append([fuerte(_cuando(d, p)), *([] if w else [_p(f"{local(p.instante):%d/%m %H:%M}")]), _p(_pct(p.costa)), _p(texto_posicion(*z[:2]) if z else "–"), *([] if w else [_p(lejos)]),
                      _p(_area(z[2]) if z else "–"), _p(_area(p.amplia[2]) if p.amplia else "–")])
    partes.append(_rayada((cuando, "EN LA COSTA", "CENTRO", "50 %, MN²", "90 %, MN²"), filas, (0.2, 0.17, 0.29, 0.17, 0.17)) if w else _rayada((cuando, "HORA LOCAL", "EN LA COSTA", "CENTRO", "DISTANCIA", "50 %, MN²", "90 %, MN²"), filas, (0.1, 0.14, 0.14, 0.23, 0.17, 0.11, 0.11) if atras else (0.17, 0.12, 0.13, 0.22, 0.14, 0.11, 0.11)))
    if atras:
        partes.append(nota("El centro y la superficie son solo de lo que venía de mar abierto. En pantalla, las zonas cuentan también lo pegado a la costa."))
    if con:
        partes += [Spacer(1, 7), _rayada(("RECUADRO DEL 50 %", "VÉRTICES"), [[fuerte(_cuando(d, p)), _p(" · ".join(texto_posicion(*v) for v in p.prioritaria[3]))] for p in ([p for p in con if p.horas <= 48] if len(con) > 3 and not w else []) or con[:4]], (0.2, 0.8))]
    if not atras:
        partes.append(KeepTogether(_probabilidades(d, color, fuerte, nota)))
    partes += [KeepTogether([_titulo(6 if atras else 7, "Viento y corriente", "Wind and current", color),
                             _rayada((cuando, "VIENTO, DESDE", "CORRIENTE, HACIA"), [[fuerte(_cuando(d, p)), _p(ola(p.viento, 0)), _p(ola(p.corriente, 1))] for p in d.pasos], (0.2, 0.4, 0.4)),
                             nota("En el centro de la zona, a esa hora.")])]
    if d.busqueda:
        partes.append(KeepTogether(_aceptada(d.busqueda, color, fuerte, nota)))
    if d.ais:
        partes.append(KeepTogether(_trafico(d.ais, color, fuerte, nota)))
    cuantas, medido = MEDIDO[atras]
    fiarse = [_titulo((7 if atras else 8) + bool(d.busqueda or d.ais), "Cuánto fiarse", "Reliability", color),
                             _p(f"Medido con {cuantas} derivas reales de boyas en aguas de Baleares, con tres corrientes combinadas. La zona acierta; el centro, no tanto.", 8.4, 11.4), Spacer(1, 4),
                             _rayada(("HACE" if atras else "A LA DERIVA" if w else cuando, "FALLO DEL CENTRO", "SUPONIENDO QUE NO SE MUEVE", "ZONA DEL 90 %: ACIERTOS"),
                                     [[fuerte(f"{mas}{h} h"), _p(f"{_n(a)} mn"), _p(f"{_n(b)} mn"), _p(f"{c} %")] for h, (a, b, c) in medido.items()], (0.16, 0.24, 0.32, 0.28)),
                             nota("Fallo mediano. Una boya no deriva como una persona ni como un barco; con una sola corriente, o muy cerca de la costa, se falla más. "
                                  "No está validado con casos reales." + (" Aquí puede llevar más tiempo a la deriva que lo medido, y la ruta es supuesta: fíate menos." if w else ""))]
    avisos = [Spacer(1, 7), _ojo(list(d.avisos), "AVISOS DEL CÁLCULO")] if d.avisos else []
    # Con la búsqueda aceptada no caben los dos en la misma hoja: que no queden los avisos solos en la siguiente.
    partes += [KeepTogether([*fiarse, *avisos])] if d.busqueda or d.ais else [KeepTogether(fiarse), *([KeepTogether(avisos)] if avisos else [])]
    hoja = {"color": color, "tipo": None, "serie": "BACKTRACK" if atras else "FORWARD", "antetitulo": "Cálculo hacia atrás" if atras else "Cálculo hacia delante",
            "titulo": ("Posible zona de naufragio" if persona else "Posible zona de origen") if atras else "Dónde puede estar",
            "ingles": "Backtrack report · possible origin" if atras else "Forward drift report · possible positions",
            "lema": f"{d.objeto[:60]} · " + (f"de {w.origen} a {w.destino}"[:90] if w else f"{local(d.ultima):%d/%m/%Y}, {local(d.ultima):%H:%M} local"), "partes": partes}
    return _componer([hoja], d, base, ahora, f"{'Backtrack' if atras else 'Forward'} · {d.nombre}")
