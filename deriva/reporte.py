"""SAR REPORT: el informe de un caso, de seguimiento o final, en PDF y en texto para copiar.

Contenido, según el Manual SAR II: condiciones, resultados, medidas y planes en los de seguimiento (cap. 7), y el
análisis de la operación en el final (8.6.7). Solo cuenta como hecho lo confirmado en el registro de guardia.
"""
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .accion import (ANCHO, FALTA, GRIS, LINEA, NAVY, TIPO, _componer, _datos, _donde, _fichas, _fuentes, _grados, _hl, _lienzo, _ojo, _p, _par,
                     _punto_partida, _tabla, _tarjeta, _titulo, NO_ES_BUSQUEDA, datos_frio, supervivencia)
from .geo import texto_posicion
from .informe import _horas, _n, _pct, local

ESTADOS = {"curso": "En curso", "hallado": "Localizado", "suspendido": "Suspendido", "cerrado": "Cerrado sin localizar"}
VERDE, AMBAR, ROJA, PENDIENTE = ("#2b7a4b", "#d9efe1"), ("#b4610b", "#fdebd3"), ("#a8322a", "#f8dcd8"), (GRIS, "#eceef4")


@dataclass(frozen=True)
class Busqueda:
    """Un despliegue: la zona de un horizonte repartida entre unidades. Horas UTC sin zona."""
    salidas: tuple                 # informe.Salida
    tipos: tuple                   # el de cada unidad
    lkp: tuple
    inicio: datetime
    aviso: datetime
    instante: datetime
    zona: dict                     # nombre, vertices, largo, ancho, eje, area
    hasta: tuple | None = None
    ultima: datetime | None = None
    tiempo: tuple = ()             # (hora, viento desde, kt, corriente hacia, kt)
    olas: tuple = ()
    frio: object = None            # supervivencia.Frio a la hora de la zona, si es persona en el agua

    def cuentas(self, ahora):
        """Lo hecho hasta ahora. `faltan`: las que han salido y aún no se pueden calcular."""
        hechas, faltan, sin_salir = [], [], []
        for s in self.salidas:
            h = s.hechos()
            if s.estado(ahora) == "sin confirmar":
                sin_salir.append(s.unidad)
            elif h and s.real[2] <= ahora:
                hechas.append(h)
            else:
                faltan.append(s.unidad)
        suma = lambda k: sum(h[k] for h in hechas)
        return {"area": suma("area"), "horas": suma("horas"), "pos": suma("pos"), "calculadas": len(hechas), "faltan": faltan, "sin_salir": sin_salir,
                "poc": sum(s.poc for s in self.salidas), "pos_plan": sum(s.poc * s.pod for s in self.salidas), "area_plan": sum(s.area_mn2 for s in self.salidas)}


@dataclass(frozen=True)
class Reporte:
    nombre: str
    numero: int
    objeto: str
    estado: str
    busquedas: tuple
    campos: dict = field(default_factory=dict)   # resumen, planes, hipotesis, comunicaciones, positivo, mejorar
    simulacion: bool = True

    def __post_init__(self):
        if self.estado not in ESTADOS:
            raise ValueError("Estado del caso desconocido")
        if not self.busquedas:
            raise ValueError("Ese caso no tiene ninguna búsqueda registrada")
        # Si el caso se ha recalculado, manda la situación más reciente.
        object.__setattr__(self, "busquedas", tuple(sorted(self.busquedas, key=lambda b: b.salidas[0].plan[0])))

    @property
    def final(self):
        return self.estado != "curso"

    @property
    def tipo(self):
        return "Final" if self.final else "Inicial" if self.numero == 1 else "De seguimiento"

    def campo(self, clave):
        return str(self.campos.get(clave) or "").strip() or FALTA


# ---------- Lo que se cuenta, igual en el PDF y en el texto ----------

def _dia(t):
    return f"{local(t):%d/%m} {_hl(t)}"


def _rango(valores, d, unidad):
    a, b = _n(min(valores), d), _n(max(valores), d)
    return f"{a} {unidad}" if a == b else f"de {a} a {b} {unidad}"


def _condiciones(b):
    """[(etiqueta, texto)] de lo que se usó para el cálculo, no de lo observado."""
    filas = []
    if b.tiempo:
        filas.append(("Viento", " · ".join(f"{local(t):%H:%M}, {_grados(vd)} {_n(vk, 0)} kt" for t, vd, vk, *_ in b.tiempo)))
        if corrientes := [f"{local(t):%H:%M}, {_grados(cd)} {_n(ck)} kt" for t, _, _, cd, ck in b.tiempo if ck is not None]:
            filas.append(("Corriente", " · ".join(corrientes)))
    filas.append(("Ola", _rango(b.olas, 1, "m") if b.olas else "Sin dato"))
    return filas


def _buscado(c):
    return f"{_n(c['area']) if c['calculadas'] else '–'} de {_n(c['area_plan'])}"


def _pos_hecha(c):
    if not c["calculadas"]:
        return "–"
    return _pct(c["pos"]) + ("*" if c["faltan"] else "")


def _sucesos(r, ahora):
    """[(hora, qué)] por orden. Solo horas ya pasadas y confirmadas."""
    ultima, lista = r.busquedas[-1], []
    lista.append((ultima.inicio, "Inicio de la derrota" if ultima.hasta else "Última posición conocida"))
    if ultima.hasta and ultima.ultima:
        lista.append((ultima.ultima, "Última noticia"))
    for i, b in enumerate(r.busquedas, 1):
        lista.append((b.aviso, f"Movilización para la búsqueda {i}"))
        for s in b.salidas:
            lista += [(t, f"{s.unidad}: {que}") for t, que in zip(s.real, (None if s.viene else "salida de base", "entrada en zona", "cambio de zona por actualización del plan" if s.sigue else "salida de zona",
                                                                              None if s.sigue else "llegada a base")) if t and que]
    return sorted((x for x in lista if x[0] <= ahora), key=lambda x: x[0])


def _pegas(r, ahora):
    """Lo que hay que saber antes de fiarse del informe."""
    cuentas, lista = [b.cuentas(ahora) for b in r.busquedas], []
    if con := [s.unidad for b in r.busquedas for s in b.salidas if s.hallazgo]:
        lista.append(f"Con hallazgo: {', '.join(con)}")
    if faltan := [f"{u} (búsqueda {i})" for i, c in enumerate(cuentas, 1) for u in c["faltan"]]:
        lista.append(f"No computadas en lo realizado, por búsqueda en curso o falta de datos: {', '.join(faltan)}")
    if sin := [f"{u} (búsqueda {i})" for i, c in enumerate(cuentas, 1) for u in c["sin_salir"]]:
        lista.append(f"Previstas, con salida sin confirmar: {', '.join(sin)}")
    if r.final and (fuera := [s.unidad for b in r.busquedas for s in b.salidas if s.estado(ahora) == "en la mar"]):
        lista.append(f"El informe es final, pero no consta en base: {', '.join(fuera)}")
    if r.estado == "hallado" and not con:
        lista.append("El caso consta como localizado, pero ninguna unidad tiene marcado el hallazgo")
    return lista


def _total(r, ahora):
    c = [b.cuentas(ahora) for b in r.busquedas]
    return sum(x["horas"] for x in c), sum(x["area"] for x in c)


NO_SUMA = "La POS no es acumulable entre búsquedas, por la deriva y el posible solape de zonas."


def texto(r, ahora):
    """El mismo informe en texto llano, para pegarlo donde haga falta."""
    ultima, (horas, area) = r.busquedas[-1], _total(r, ahora)
    lineas = [*(["SIMULACIÓN, NO OPERATIVO"] if r.simulacion else []), f"SITREP N.º {r.numero} · {r.tipo.upper()} · {r.nombre}", f"Emitido: {_dia(ahora)}", f"Estado: {ESTADOS[r.estado]}", "",
              "SITUACIÓN", f"Objeto: {r.objeto}", *(f"{a}: {b}" for a, b in _donde(ultima)), r.campo("resumen"), "",
              "TIEMPO Y MAR (previsión usada en el cálculo, horas locales)", *(f"{a}: {b}" for a, b in _condiciones(ultima)), "",
              *(["SUPERVIVENCIA EN EL AGUA", *(f"{a}: {b}" for a, b in datos_frio(ultima.frio)), NO_ES_BUSQUEDA, ""] if ultima.frio else []),
              "RESULTADOS PROVISIONALES", f"{_horas(horas)} en zona, total de unidades; {_n(area)} mn² buscadas, total de búsquedas."]
    for i, b in enumerate(r.busquedas, 1):
        c = b.cuentas(ahora)
        lineas.append(f"Búsqueda {i}, {b.zona['nombre']}, válida {_dia(b.instante)}: {_buscado(c)} mn²; POS prevista {_pct(c['pos_plan'])}, hecha {_pos_hecha(c).rstrip('*')}"
                      + (" (parcial)" if c["faltan"] and c["calculadas"] else ""))
        for s in b.salidas:
            parte = f", {_n(s.hecho * 100, 0)} % de su zona" if s.hecho is not None else ""
            lineas.append(f"  - {s.unidad}: {s.estado(ahora)}{parte}" + (f". {s.notas}" if s.notas else ""))
    if len(r.busquedas) > 1:
        lineas.append(NO_SUMA)
    lineas += [f"AVISO: {x}" for x in _pegas(r, ahora)]
    if r.final:
        lineas += ["", "ANÁLISIS", *(f"{a}: {b}" for a, b in _analisis(r))]
    else:
        lineas += ["", "ACTUACIONES PREVISTAS", r.campo("planes")]
    return "\n".join(lineas)


def _analisis(r):
    return [("Hipótesis", r.campo("hipotesis")), ("Comunicaciones", r.campo("comunicaciones")), ("Aspectos positivos", r.campo("positivo")), ("Aspectos de mejora", r.campo("mejorar"))]


# ---------- PDF ----------

def _color(s, ahora):
    if s.hecho is None or s.estado(ahora) in ("sin confirmar", "en la mar"):
        return PENDIENTE
    return VERDE if s.hecho > 0.995 else AMBAR if s.hecho > 0.005 else ROJA


def _mapa(ancho, alto, b, ahora):
    """La zona pedida a cada unidad, del color de lo que cubrió."""
    from reportlab.graphics.shapes import Polygon, PolyLine
    from reportlab.lib.colors import HexColor
    con_zona = [(i, s) for i, s in enumerate(b.salidas, 1) if len(s.vertices) > 2]
    d, q, rotulo, cerrar = _lienzo(ancho, alto, [*b.zona["vertices"], b.lkp, *(v for _, s in con_zona for v in s.vertices)])
    for _, s in con_zona:
        borde, fondo = _color(s, ahora)
        d.add(Polygon(q(s.vertices), fillColor=HexColor(fondo), strokeColor=HexColor(borde), strokeWidth=1.5))
        if len(s.puntos) > 1:
            d.add(PolyLine(q(s.puntos), strokeColor=HexColor(borde), strokeWidth=0.35))
    d.add(Polygon(q(b.zona["vertices"]), fillColor=None, strokeColor=HexColor(NAVY[0]), strokeWidth=1, strokeDashArray=(5, 3)))
    for i, s in con_zona:
        x, y = q([np.mean(s.vertices, axis=0)])
        rotulo(x, y - 3, str(i), _color(s, ahora)[0], "middle", 9)
    _punto_partida(d, q, rotulo, b)
    return cerrar()


def _cabecera(titulos):
    return [_p(x, 6.8, None, "#ffffff", "Inter-Bold") for x in titulos]


def _rayada(cab, filas, partes, estilo=()):
    from reportlab.lib.colors import HexColor
    t = _tabla([_cabecera(cab), *filas], [ANCHO * a for a in partes],
               [("BACKGROUND", (0, 0), (-1, 0), HexColor(NAVY[0])), ("LINEBELOW", (0, 1), (-1, -1), 0.5, HexColor(LINEA)), *estilo])
    t.repeatRows = 1
    return t


def _hoja_busqueda(numero, i, b, ahora):
    """Título, mapa, condiciones y unidades de una búsqueda."""
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import KeepTogether, Spacer
    c, z = b.cuentas(ahora), b.zona
    datos = _datos([("Zona", z["nombre"]), ("Válida a las", _dia(b.instante)), ("Centro", texto_posicion(*np.mean(z["vertices"], axis=0).tolist())),
                    ("Buscado", f"{_buscado(c)} mn²"), ("POC de la zona asignada", _pct(c["poc"])), ("POS prevista", _pct(c["pos_plan"])), ("POS realizada", _pos_hecha(c))],
                   NAVY, ANCHO - 280, 0.42)
    filas, estilo = [], []
    for k, s in enumerate(b.salidas):
        h = s.hechos() if s.real[2] and s.real[2] <= ahora else None
        filas.append([_p(k + 1, 9, None, "#ffffff", "Inter-Bold"), _p(s.unidad, 8.4, None, TIPO[b.tipos[k]][0][0], "Inter-Bold"), *[_p(f"{local(t):%H:%M}" if t and t <= ahora else "–") for t in s.real],
                      _p(_horas(h["horas"]) if h else "–"), _p("–" if s.hecho is None else f"{_n(s.hecho * 100, 0)} %"), _p(_pct(h["pod"]) if h else "–"), _p(_pct(h["pos"]) if h else "–")])
        estilo.append(("BACKGROUND", (0, k + 1), (0, k + 1), HexColor(_color(s, ahora)[0])))
    partes = [KeepTogether([_titulo(numero, f"Búsqueda {i} · {z['nombre']}", f"Search {i}", NAVY), _par(_mapa(270, 172, b, ahora), datos, 270), Spacer(1, 3),
                            _p("Verde: zona cubierta. Naranja: cobertura parcial. Rojo: sin cubrir. Gris: sin confirmar. Trazas ordenadas, sin contrastar con el AIS.", 7, 9.5, GRIS, "Inter-Italic"), Spacer(1, 4),
                            _rayada(("N.º", "UNIDAD", "SALIDA", "ENTRADA", "FIN ZONA", "BASE", "EN ZONA", "CUBIERTO", "POD", "POS"), filas, (0.06, 0.2, 0.08, 0.1, 0.1, 0.08, 0.1, 0.12, 0.08, 0.08), estilo)]),
              Spacer(1, 4), _datos(_condiciones(b), NAVY, parte=0.16)]
    for s in b.salidas:
        if s.notas:
            partes.append(_p(f"{s.unidad}: {s.notas}", 8.2, 11, spaceBefore=3))
    return partes


def _hoja(r, ahora):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import CondPageBreak, KeepTogether, Spacer
    ultima, (horas, area) = r.busquedas[-1], _total(r, ahora)
    entradas = [s.real[1] for b in r.busquedas for s in b.salidas if s.real[1] and s.real[1] <= ahora]
    inicio = ("Inicio de la derrota", "Start of track") if ultima.hasta else ("Última posición", "Last known position")
    partes = [_fichas([(f"{local(ultima.inicio):%H:%M}", *inicio), (f"{local(min(entradas)):%H:%M}" if entradas else "–", "Primera unidad en zona", "First on scene"),
                       (_horas(horas), "Tiempo total en zona", "Total time on scene"), (f"{_n(area)} mn²", "Superficie buscada", "Area searched")]),
              _titulo(1, "Situación", "Situation", NAVY),
              _datos([("Estado del caso", ESTADOS[r.estado]), ("Objeto de búsqueda", r.objeto), *_donde(ultima),
                      ("Movilización", _dia(min(b.aviso for b in r.busquedas))), ("Resumen de los hechos", r.campo("resumen"))], NAVY, parte=0.24)]
    if pegas := _pegas(r, ahora):
        partes += [Spacer(1, 7), _ojo(pegas)]
    filas = []
    for i, b in enumerate(r.busquedas, 1):
        c = b.cuentas(ahora)
        filas.append([_p(i, 9, None, NAVY[0], "Inter-Bold"), _p(b.zona["nombre"]), _p(_dia(b.instante)), _p(len(b.salidas)), _p(_buscado(c)), _p(_pct(c["pos_plan"])), _p(_pos_hecha(c))])
    nota = " ".join(([NO_SUMA] if len(filas) > 1 else []) + (["* Parcial: falta alguna unidad."] if any("*" in _pos_hecha(b.cuentas(ahora)) for b in r.busquedas) else []))
    partes += [KeepTogether([_titulo(2, "Resultado provisional" if not r.final else "Resultado", "Results", NAVY),
                             _rayada(("N.º", "ZONA", "VÁLIDA A LAS", "UNIDADES", "BUSCADO, MN²", "POS PREVISTA", "POS REALIZADA"), filas, (0.06, 0.2, 0.22, 0.1, 0.14, 0.13, 0.15)),
                             *([_p(nota, 7, 9.5, GRIS, "Inter-Italic", spaceBefore=3)] if nota else [])])]
    n = 3
    if not r.final:
        partes += [Spacer(1, 7), _tarjeta("Actuaciones previstas", "NEXT STEPS", r.campo("planes"), NAVY, ANCHO)]
    if ultima.frio:
        partes += supervivencia(n, ultima.frio)
        n += 1
    for i, b in enumerate(r.busquedas, 1):
        partes += _hoja_busqueda(n, i, b, ahora)
        n += 1
    sucesos = [[_p(_dia(t), 8, None, NAVY[0], "Inter-Bold"), _p(que)] for t, que in _sucesos(r, ahora)]
    partes += [CondPageBreak(110), _titulo(n, "Cronología", "Timeline", NAVY), _rayada(("HORA LOCAL (UTC)", "SUCESO"), sucesos, (0.28, 0.72)),
               _p("Horas anotadas en el registro de guardia. No sustituye al registro de SIGO.", 7, 9.5, GRIS, "Inter-Italic", spaceBefore=3)]
    if r.final:
        media = (ANCHO - 10) / 2
        tarjeta = lambda a, b, k: _tarjeta(a, b, r.campo(k), NAVY, media)
        partes.append(KeepTogether([_titulo(n + 1, "Análisis de la operación", "Debriefing", NAVY),
                                    _p("Análisis orientado a la mejora, sin atribución de responsabilidades (Manual SAR II, 8.6). La meteorología y el método de cada búsqueda figuran en su apartado.", 7.6, 10, GRIS, "Inter-Italic"), Spacer(1, 5),
                                    _par(tarjeta("Hipótesis", "GRADO DE CUMPLIMIENTO", "hipotesis"), tarjeta("Comunicaciones", "FUNCIONAMIENTO", "comunicaciones"), media), Spacer(1, 7),
                                    _par(tarjeta("Aspectos positivos", "BUENAS PRÁCTICAS", "positivo"), tarjeta("Aspectos de mejora", "PROPUESTAS", "mejorar"), media)]))
    return {"color": NAVY, "tipo": None, "serie": "SAR REPORT", "antetitulo": f"SITREP n.º {r.numero} · {r.tipo}", "titulo": "SAR Report", "ingles": f"Situation report no. {r.numero}",
            "lema": f"{ESTADOS[r.estado]} · {r.objeto} · {len(r.busquedas)} {'búsquedas' if len(r.busquedas) > 1 else 'búsqueda'}", "partes": partes}


def sar_report(r, ahora):
    _fuentes()
    return _componer([_hoja(r, ahora)], r, np.mean(r.busquedas[-1].zona["vertices"], axis=0), ahora, f"SAR Report {r.numero} · {r.nombre}")
