"""Reparto de una zona entre unidades: esfuerzo, tramos, horas y POC, POD y POS.

W = Wu·fw·ff·fv;  Z = V·T·W con T = 85 % del tiempo en zona;  C = Z/A = W/S;  POS = POC·POD  (Manual SAR II, cap. 4).
"""
from dataclasses import dataclass, field, replace
from datetime import timedelta
from math import erf, exp, pi, sqrt

import numpy as np

from . import patrones, tablas
from .areas import Zona
from .geo import a_geo, a_plano, componentes, desgirar, girar
from .sol import DESLUMBRA_ALTURA, DESLUMBRA_ANGULO, aviso_de_frente, de_frente, orto_ocaso, sol
from .tamano import optima
from .unidades import _libre, _tierra, distancia, horizonte_mn, llegadas, rutas_por_mar

DE_NOCHE = "Parte de la búsqueda en horario nocturno"          # la pantalla lo busca en los avisos
SOBRE_TIERRA = "Parte del área queda sobre tierra: sin hueco cercano solo de agua, ajustar manualmente"
COBERTURA_MAX = 3.0      # a partir de ahí la POD no sube: 95 % al azar, más del 99 % en condiciones ideales
UTIL = 0.85              # el resto se va en giros y en investigar avistamientos
HORAS_EN_ZONA = 4        # por defecto; editable
OLA_DUDA_M = 0.12        # error mediano del modelo frente a las boyas: ver validacion/README.md


class FueraDeLimite(ValueError):
    """No queda probabilidad que buscar donde se permite."""


@dataclass(frozen=True)
class Encargo:
    """Lo que se le pide a una unidad. Lo que falte se calcula."""
    unidad: object
    entrada: object = None        # UTC
    horas: float | None = None    # en zona
    barrido_mn: float | None = None  # Wu, sin corregir
    # Al actualizar un plan:
    listo: object = None          # lo antes que puede salir; si falta, el aviso más el alistamiento
    no_antes: object = None       # entrada que ya tenía, si llega a tiempo
    posicion: tuple | None = None # si ya está fuera de base
    restan_h: float | None = None # autonomía que le queda, contando la vuelta
    hasta: object = None          # cuándo tenía que dejar la zona
    patron: str | None = None     # clave de `patrones.NOMBRES`; sin él, paralelos
    se_ve: dict | None = None     # fila de las tablas del apéndice N, de `objetos.se_ve`; sin ella, persona en el agua o a mano
    altura_auto: bool = False     # aeronave sin altura puesta a mano: se elige con `_altura`
    chaleco: bool = False         # se sabe que la persona lleva chaleco: a 150 m o menos se ve mucho más (N-5 y N-6, nota)


@dataclass
class Busqueda:
    unidad: object
    aviso: str = ""               # si no puede ir, por qué
    ruta: list = field(default_factory=list)
    vuelta: list = field(default_factory=list)     # hasta la base, si no es la ida al revés
    en_curso: bool = False        # ya estaba fuera de base: `salida` es cuando cambia de zona
    millas: float = 0
    transito_h: float = 0
    llegada: object = None        # lo antes que puede estar
    salida: object = None         # de la base
    entrada: object = None
    fin: object = None
    regreso: object = None
    barrido_mn: float = 0
    factores: tuple = (1, 1, 1)   # fw, ff, fv
    ola_m: float | None = None    # altura significante, media mientras busca
    cielo: object = None          # visibilidad y techo mientras busca (`visibilidad.Cielo`)
    barrido_de: str = ""          # de dónde sale Wu
    altura_de: str = ""           # por qué va a esa altura
    esfuerzo_mn2: float = 0
    zona: Zona | None = None
    entera: Zona | None = None    # la que se reparten entre todas
    separacion_mn: float = 0
    cobertura: float = 0
    pod: float = 0
    poc: float = 0
    puntos: list = field(default_factory=list)     # vértices de la traza
    primer_giro: str = ""
    patron: str = "PS"
    medida: str = ""              # lo que define la traza, si no son tramos de una zona
    porque: str = ""              # por qué ese patrón
    descartados: list = field(default_factory=list)   # [(patrón, por qué no)]
    contorno: list = field(default_factory=list)      # lo que barre, para dibujarlo
    visto: object = None          # función (lat, lon) -> POD
    sol: list = field(default_factory=list)        # [(instante, altura, azimut)]
    avisos: list = field(default_factory=list)

    @property
    def pos(self):
        return self.poc * self.pod

    def instantes(self):
        """[(instante, lat, lon, fase)] de la salida al regreso, para mover la unidad en el mapa."""
        def reparte(puntos, t0, t1, fase):
            total, hecho, salida = distancia(puntos) or 1, 0.0, []
            for i, p in enumerate(puntos):
                hecho += distancia(puntos[i - 1:i + 1]) if i else 0
                salida.append((t0 + (t1 - t0) * (hecho / total), float(p[0]), float(p[1]), fase))
            return salida
        return (reparte(self.ruta, self.salida, self.entrada, "ida") + reparte(self.puntos, self.entrada, self.fin, "busca")
                + reparte([self.puntos[-1], *(self.vuelta or self.ruta[::-1])], self.fin, self.regreso, "vuelta"))


def pod(cobertura, ideal=True):
    """Ideal: ley del cubo inverso con barridos paralelos. Si no, búsqueda al azar (condiciones normales)."""
    return erf(sqrt(pi) / 2 * cobertura) if ideal else 1 - exp(-cobertura)


def factor_meteo(viento_kt, pequeno, ola_m=None):
    """Tabla 4-4 del Manual SAR II: por viento u ola, lo peor. `pequeno`: persona, balsa o bote de menos de 10 m."""
    ola = ola_m or 0
    if viento_kt <= 15 and ola <= 1:
        return 1.0
    return (0.5 if viento_kt <= 25 and ola <= 1.5 else 0.25) if pequeno else 0.9


def _techo(ola_m):
    return "1" if ola_m <= 1 else "1,5"


def barrido_defecto(unidad, es_persona):
    """Wu de una persona en el agua, de los ejemplos del Manual SAR II (5.4.41 y 5.4.46). Para lo demás hay que darlo."""
    if not es_persona:
        return None
    return 0.1 if unidad.aerea else 0.3


PERSONA = "persona"  # su fila en las tablas del apéndice N
CHALECO, CHALECO_M = 4, 150
ALTURA_RECOMENDADA = {"una persona en el agua": (60, 150), "una balsa": (300, 900)}      # metros (N-11 y tabla 5-1)


def _mn(v):
    return f"{v:.1f}".replace(".", ",")


def _wu(encargo, es_persona, cielo):
    """(Wu, de dónde sale). Lo escrito a mano manda; las tablas, de momento, solo para persona en el agua."""
    u = encargo.unidad
    if encargo.barrido_mn:
        return encargo.barrido_mn, "a mano"
    if encargo.se_ve and not es_persona:
        v = encargo.se_ve
        w = tablas.barrido(u, v["aerea" if u.aerea else "buque"], cielo.mn if cielo else 10)
        return w, w and f"{tablas.leer()['fuente']}, {v['texto']}" + ("" if cielo else ", con 10 mn de visibilidad supuesta")
    ejemplo = barrido_defecto(u, es_persona)
    if not ejemplo or not cielo:
        return ejemplo, "ejemplos del Manual SAR II"
    tabla = tablas.barrido(u, PERSONA, cielo.mn)
    if tabla is None:
        return ejemplo, "ejemplos del Manual SAR II, sin contar la visibilidad"
    # La tabla de superficie es de buques mercantes, con los ojos mucho más altos que en una salvamar: nunca más que el ejemplo.
    if u.aerea and encargo.chaleco and u.altura_m <= CHALECO_M:
        return tabla * CHALECO, tablas.leer()["fuente"] + f", ×{CHALECO} por llevar chaleco"
    return (tabla if u.aerea else min(tabla, ejemplo)), tablas.leer()["fuente"]


BALSAS = ("balsa4", "balsa6", "balsa8", "balsa10", "balsa15", "balsa20", "balsa25")
ALTURAS = (150, 300, 600)        # metros, las de las tablas del apéndice N
BAJO_NUBES_M = 30                # margen bajo el techo; valor propio


ALTURA_SS = 150          # m, 500 ft: el cuadro es pequeño y se vuela cerca del dátum (criterio de quien lo vuela)


def _altura(e, es_persona, cielo):
    """(metros, por qué) para una aeronave: de las alturas recomendadas para ese objeto, la más baja que llega al 95 % del mejor ancho de barrido, y bajo las nubes."""
    persona, balsa = es_persona, bool(e.se_ve and e.se_ve["aerea"] in BALSAS)
    techo = cielo.techo_ft * 0.3048 - BAJO_NUBES_M if cielo and cielo.techo_ft else np.inf
    if e.patron == "SS" and not persona and techo >= ALTURA_SS:
        return ALTURA_SS, "para cuadro expansivo"
    opciones = (150, 120, 90, 60) if persona else tuple(a for a in ALTURAS if not balsa or a >= ALTURA_RECOMENDADA["una balsa"][0]) + (150,) * balsa
    caben = [a for a in opciones if a <= techo]
    que = "persona en el agua" if persona else e.se_ve["texto"].split(",")[0] if e.se_ve else "objeto sin fila en las tablas"
    if not caben:
        return min(opciones), f"la mínima prevista para {que}: el techo de nubes queda por debajo"
    if persona:
        return caben[0], f"recomendada para {que}" + (", bajada por el techo de nubes" if caben[0] < 150 else "")
    buenas = [a for a in caben if not balsa or a >= ALTURA_RECOMENDADA["una balsa"][0]] or caben
    w = {a: e.se_ve and tablas.barrido(replace(e.unidad, altura_m=a), e.se_ve["aerea"], cielo.mn if cielo else 10) or 0 for a in buenas}
    a = min(a for a in buenas if w[a] >= 0.95 * max(w.values()))
    return a, f"para {que}" + (", bajada por el techo de nubes" if balsa and a < ALTURA_RECOMENDADA["una balsa"][0] else ", la más baja con prácticamente el mejor ancho de barrido" if max(w.values()) else "")


def _mirar_altura(b, es_persona, se_ve):
    """Aviso si la aeronave va a una altura que no es la recomendada para lo que busca."""
    que = "una persona en el agua" if es_persona else "una balsa" if se_ve and se_ve["aerea"] in BALSAS else None
    if b.unidad.aerea and que and not (b.patron == "SS" and b.unidad.altura_m == ALTURA_SS):
        bajo, alto = ALTURA_RECOMENDADA[que]
        if not bajo <= b.unidad.altura_m <= alto:
            b.avisos.append(f"Altura de búsqueda de {b.unidad.altura_m:.0f} m: para {que} se recomiendan de {bajo} a {alto} m")


def _mirar_cielo(b):
    c, u = b.cielo, b.unidad
    b.avisos += c.avisos
    if c.mn < 3:
        contada = b.barrido_de not in ("a mano",) and "sin contar" not in b.barrido_de
        b.avisos.append(f"Visibilidad de {_mn(c.mn)} mn: " + ("incluida en el ancho de barrido" if contada else "no incluida en el ancho de barrido, reducir manualmente"))
    if u.aerea and c.techo_ft and c.techo_ft * 0.3048 < u.altura_m:
        b.avisos.append(f"Techo de nubes a {c.techo_ft:.0f} ft ({c.techo_de}), por debajo de los {u.altura_m / 0.3048:.0f} ft de búsqueda")


def solo_mar(dentro=None):
    """Dónde se puede buscar sin pisar tierra, y además `dentro`, si lo hay."""
    def donde(lat, lon):
        mar = ~_tierra(np.ravel(lat), np.ravel(lon)).reshape(np.shape(lat))
        return mar if dentro is None else mar & dentro(lat, lon)
    return donde


def poc_en(zona, relieve, dentro=None):
    """Probabilidad dentro de la zona según la densidad suavizada."""
    from scipy.ndimage import map_coordinates
    n = 80
    l, t = (m.ravel() for m in np.meshgrid((np.arange(n) + .5) / n - .5, (np.arange(n) + .5) / n - .5))
    lat, lon = a_geo(*desgirar(l * zona.largo_mn, t * zona.ancho_mn, zona.eje), zona.lat, zona.lon)
    filas, columnas = relieve.densidad.shape
    i = (lat - relieve.sur) / (relieve.norte - relieve.sur) * filas - 0.5
    j = (lon - relieve.oeste) / (relieve.este - relieve.oeste) * columnas - 0.5
    d = map_coordinates(relieve.densidad, [i, j], order=1, cval=0)
    return min(float((d if dentro is None else d * dentro.contiene(lat, lon)).mean()) * zona.area_mn2, 1.0)


def _tramos(zona, separacion, eje, desde, hacia=None, cuantos=None):
    """Barrido paralelo a `eje` dentro de la zona, empezando por la esquina más cercana a `desde`. A lo largo de la zona es PS; a lo ancho, CS.
    Con `hacia`, a dónde va la deriva, se avanza en su sentido, salvo que vaya a lo largo de los tramos."""
    alo_largo = abs((eje - zona.eje + 90) % 180 - 90) < 45
    largo, ancho = (zona.largo_mn, zona.ancho_mn) if alo_largo else (zona.ancho_mn, zona.largo_mn)
    n = cuantos or max(round(ancho / separacion), 1)
    s = ancho / n
    margen = min(s / 2, largo / 4)
    l = largo / 2 - margen
    x0, y0 = girar(*a_plano(*desde, zona.lat, zona.lon), eje)
    sl, st = (1 if x0 > 0 else -1), (1 if y0 > 0 else -1)
    if hacia is not None and abs(a := float(girar(*componentes(hacia, 1), eje)[1])) > 0.25:
        st = -1 if a > 0 else 1
    puntos = []
    for k in range(n):
        t = st * (ancho / 2 - s / 2 - k * s)
        lado = sl if k % 2 == 0 else -sl
        puntos += [(lado * l, t), (-lado * l, t)]
    x, y = desgirar(*np.array(puntos).T, eje)
    lat, lon = a_geo(x, y, zona.lat, zona.lon)
    # Con el primer tramo hacia -sl, el paso al siguiente es hacia -st.
    return [(float(a), float(b)) for a, b in zip(lat, lon)], s, "Right" if (-st) * (-sl) > 0 else "Left"


NOCTURNOS = ("flir", "nvg", "foco")


def _ojos(unidad):
    """Con qué cuenta de noche, según el estado de sus sistemas."""
    de = {k: unidad.lleva(k) for k in NOCTURNOS}
    if any(de.values()):
        from .unidades import SISTEMAS
        return ". Operativo: " + ", ".join(SISTEMAS[k] for k, v in de.items() if v)
    return ". Sin medios nocturnos operativos" if all(v is False for v in de.values()) else ". Medios nocturnos por confirmar"


def _deslumbra(altura, azimut, eje):
    return 0 < altura < DESLUMBRA_ALTURA and abs((azimut - eje + 90) % 180 - 90) < DESLUMBRA_ANGULO


def desplegar(encargos, zona, instante, aviso, relieve=None, viento_kt=0, es_persona=True, pequeno=True,
              cobertura=None, fatiga=1.0, ideal=None, ola=None, cielo=None, centro=None, fija=False, dentro=None, mar=False,
              linea=None, costa=(), varadas=0.0, viento_de=None, hacia=None, _vez=0, _vuelta=None):
    """Reparte `zona` (del horizonte `instante`) entre los encargos. `aviso`: cuándo se moviliza, UTC.

    `cobertura`: con ella, el trozo central de la zona que dé el esfuerzo. Sin ella, y con mapa de probabilidad, el tamaño y el sitio que
    dan más POS, aunque se salga de `zona`, que entonces solo pone la hora y el eje (`tamano.optima`). `centro`: a dónde navega cada uno.
    `fija`: la zona entera, tal cual, sin buscarle otro tamaño ni otro sitio: la cobertura es la que salga.
    `dentro`: función (lat, lon) -> dónde se puede buscar, por ejemplo la zona SAR de España; la zona cabe entera ahí. No mira el tránsito.
    `mar`: sin buscar sobre tierra; si no cabe ninguna zona solo de agua, se busca igual y se avisa.
    `ola`: función (desde, hasta) -> altura media en metros, o None si no se sabe.
    `cielo`: función (desde, hasta) -> `visibilidad.Cielo`; sin ella no se corrige por visibilidad.
    Para los patrones que no son un reparto de la zona: `linea`, la derrota, [(lat, lon)]; `costa`, partículas pegadas a tierra, y `varadas`, qué
    fracción son; `viento_de`, de dónde viene, para el primer tramo de los sectores. `hacia`: a dónde va la deriva, el sentido en que avanzan los paralelos."""
    if cobertura is not None and not 0.1 <= cobertura <= 5:
        raise ValueError("El factor de cobertura tiene que estar entre 0,1 y 5")
    if not 0 < fatiga <= 1:
        raise ValueError("El factor de fatiga tiene que estar entre 0 y 1")
    if not encargos:
        raise ValueError("Elige al menos una unidad")
    if dentro is not None and not relieve:
        raise ValueError("Para respetar los límites SAR hace falta el mapa de probabilidad (método Monte Carlo)")
    if fija and dentro is not None and not _cabe(zona, dentro):
        raise ValueError("La zona personalizada sobrepasa el límite de la zona SAR de España: moverla o desactivar «Respetar límites SAR»")
    busquedas, destinos = [], centro or [_primer_destino(e, zona, costa) for e in encargos]
    fuera = [(e, d) for e, d in zip(encargos, destinos) if e.posicion]
    viajes = _viajes([(replace(e.unidad, lat=e.posicion[0], lon=e.posicion[1]) if e.posicion else e.unidad, d) for e, d in zip(encargos, destinos)])
    vueltas = dict(zip([id(e) for e, _ in fuera], _viajes([(e.unidad, d) for e, d in fuera])))
    for i, (e, viaje) in enumerate(zip(encargos, viajes)):
        u, b = e.unidad, Busqueda(e.unidad, patron=e.patron or "PS")
        busquedas.append(b)
        volver = vueltas[id(e)] if e.posicion else viaje
        if viaje is None or volver is None:
            b.aviso = "no hay paso por mar hasta la zona"
            continue
        b.ruta, b.millas, b.transito_h = viaje
        if u.alcance_mn and volver[1] > u.alcance_mn:
            b.aviso = f"zona a {volver[1]:.0f} mn de su base: alcance de {u.alcance_mn:.0f} mn"
            continue
        b.en_curso, vuelta_h = e.posicion is not None, max(volver[2], _vuelta[i] if _vuelta else 0)
        b.vuelta = volver[0][::-1][1:] if b.en_curso else []
        b.llegada = (e.listo or aviso + u.respuesta(aviso)) + timedelta(hours=b.transito_h)
        disponible = (u.autonomia_h if e.restan_h is None else e.restan_h) - b.transito_h - vuelta_h
        pedido = (e.hasta - max(b.llegada, e.no_antes or b.llegada)) / timedelta(hours=1) if e.hasta else e.horas or HORAS_EN_ZONA
        if pedido < 0.25:
            b.aviso = f"llega a la zona nueva a las {b.llegada:%H:%M} UTC y tenía que dejarla a las {e.hasta:%H:%M}: que siga con su plan, o dale más tiempo"
            continue
        horas = min(pedido, disponible)
        if horas < 0.25:
            b.aviso = f"no le queda autonomía para buscar: {b.transito_h + vuelta_h:.1f} h de ida y vuelta".replace(".", ",")
            continue
        if (e.horas or e.hasta) and horas < pedido:
            b.avisos.append(f"Permanencia en zona limitada a {horas:.1f} h por autonomía".replace(".", ","))
        # Centrada en la hora del horizonte, que es cuando la zona vale; nunca antes de poder llegar.
        b.entrada = e.entrada or (b.llegada if b.en_curso else max(b.llegada, e.no_antes or instante - timedelta(hours=horas / 2)))
        if b.entrada < b.llegada:
            b.aviso = f"no llega antes de las {b.llegada:%H:%M} UTC"
            continue
        fin = b.entrada + timedelta(hours=horas)
        b.cielo = cielo(b.entrada, fin) if cielo else None
        if e.altura_auto and u.aerea:
            metros, b.altura_de = _altura(e, es_persona, b.cielo)
            b.unidad = u = replace(u, altura_m=metros)
            e = replace(e, unidad=u)
        wu, b.barrido_de = _wu(e, es_persona, b.cielo)
        if wu == 0:
            b.aviso = f"con {_mn(b.cielo.mn)} mn de visibilidad y a {u.altura_m:.0f} m, el manual da un barrido de cero"
            continue
        if not wu:
            raise ValueError(f"{u.nombre}: falta el ancho de barrido para este objeto (IAMSAR II, apéndice N)")
        fv = (tablas.factor_velocidad(u, PERSONA) or (1.5 if u.busqueda_kt <= 60 else 1.0)) if es_persona and u.aerea else tablas.factor_velocidad(u, e.se_ve["velocidad"]) or 1.0 if e.se_ve and u.aerea and not e.barrido_mn else 1.0
        if b.cielo:
            _mirar_cielo(b)
        _mirar_altura(b, es_persona, e.se_ve)
        b.ola_m = ola(b.entrada, fin) if ola else None
        fw = factor_meteo(viento_kt, pequeno, b.ola_m)
        if b.ola_m is not None and (peor := factor_meteo(viento_kt, pequeno, b.ola_m + OLA_DUDA_M)) < fw:
            b.avisos.append(f"Ola cerca del límite del manual: si en la zona supera {_techo(b.ola_m)} m, "
                            f"el ancho de barrido se reduce del {fw:.0%} al {peor:.0%}".replace(".", ",").replace("%", " %"))
        b.factores = fw, fatiga, fv
        b.barrido_mn = wu * fw * fatiga * fv
        b.salida, b.fin = b.entrada - timedelta(hours=b.transito_h), fin
        b.regreso = b.fin + timedelta(hours=vuelta_h)
        b.esfuerzo_mn2 = u.busqueda_kt * UTIL * horas * b.barrido_mn
        desfase = abs((b.entrada + (b.fin - b.entrada) / 2 - instante).total_seconds()) / 3600
        if desfase > 3:
            b.avisos.append(f"Búsqueda a {desfase:.0f} h de la hora de validez de la zona: utilizar el horizonte más próximo")

    activas, mapa = [b for b in busquedas if not b.aviso], None
    ideales = {id(b): b.factores[0] == 1 and fatiga == 1 if ideal is None else ideal for b in activas}
    sueltas = [b for b in activas if b.patron not in patrones.DE_AREA]
    if sueltas:
        mapa = relieve and patrones.malla(relieve)
        libre, suelta = costa, varadas              # la costa que aún no recorre nadie: primero las de superficie, que son las que menos pueden elegir
        for b in sorted(sueltas, key=lambda b: b.unidad.aerea):
            _trazar(b, zona, relieve, mapa, ideales[id(b)], fija, linea, libre, suelta, viento_de, dentro, mar)
            if b.patron == "OS" and b.aviso and len(libre) < len(costa):
                b.aviso = "lo que queda de costa con probabilidad ya lo recorre otra unidad"
            elif b.patron == "OS" and not b.aviso:
                libre, suelta = sin_recorrer([b], libre, suelta)
        sueltas = [b for b in sueltas if not b.aviso]
        activas = [b for b in activas if b.patron in patrones.DE_AREA]
    # Las que se reparten una zona, sobre lo que dejan sin ver las otras.
    queda = _sin(relieve, sueltas) if sueltas and relieve else relieve
    mejor = None
    if activas:
        esfuerzo = sum(b.esfuerzo_mn2 for b in activas)
        # Con la cobertura a mano va el trozo central; solo se busca otro sitio si ese pisa lo que no debe.
        mar = mar and relieve is not None and not fija and (cobertura is None or not _cabe(_central(zona, esfuerzo, cobertura), solo_mar()))
        if relieve and not fija and (cobertura is None or dentro is not None or mar):
            mejor = optima(queda, zona.eje, esfuerzo, all(ideales.values()), solo_mar(dentro), cobertura) if mar else None
            if not mejor and (not mar or cobertura is None or dentro is not None):
                mejor = optima(queda, zona.eje, esfuerzo, all(ideales.values()), dentro, cobertura)
            if mar and mejor and not _cabe(mejor, solo_mar(), 120, 0.01):
                for b in activas:
                    b.avisos.append(SOBRE_TIERRA)
            if not mejor and dentro is not None:
                raise FueraDeLimite("A esta hora no queda probabilidad que buscar dentro de la zona SAR de España: coordinar con el MRCC vecino o desactivar «Respetar límites SAR»")
    if activas:
        _repartir(activas, *((mejor, None) if mejor else (zona, None if fija else cobertura or 1.0)))
    de = dict(zip(map(id, busquedas), encargos))
    for b in activas:
        _rematar(b, relieve, ideales[id(b)], de[id(b)].patron, fija, hacia)
    if not centro or 0 < _vez < 3:          # otra vez, con el viaje hasta donde empieza la traza
        van = [b.puntos[0] if b.puntos and not b.aviso else d for b, d in zip(busquedas, destinos)]
        if any(distancia([a, d]) > 1 for a, d in zip(van, destinos)):
            return desplegar(encargos, zona, instante, aviso, relieve, viento_kt, es_persona, pequeno, cobertura, fatiga, ideal, ola, cielo, van, fija=fija, dentro=dentro,
                             mar=mar, linea=linea, costa=costa, varadas=varadas, viento_de=viento_de, hacia=hacia, _vez=_vez + 1, _vuelta=_vuelta)
    for b in sueltas:
        _repasar(b, fija)
        b.entera = activas[0].entera if activas else b.zona
    for b in busquedas:             # si al rehacerse el reparto la traza empieza más lejos, llega más tarde
        if not b.aviso and (mas := distancia(b.ruta) - b.millas) > 0.2:
            tarda = timedelta(hours=mas / b.unidad.velocidad_kt)
            b.millas, b.transito_h, b.llegada = b.millas + mas, b.transito_h + tarda / timedelta(hours=1), b.llegada + tarda
            if (espera := b.llegada - b.entrada) > timedelta(0):
                b.entrada, b.fin, b.regreso = b.entrada + espera, b.fin + espera, b.regreso + espera
            b.salida = b.entrada - timedelta(hours=b.transito_h)
    # Se vuelve desde donde acaba la traza: si así no llega la autonomía, se busca menos rato.
    pasa = False
    vuelven = list(_vuelta or [0.0] * len(busquedas))
    for i, (b, e) in enumerate(zip(busquedas, encargos)):
        if b.aviso:
            continue
        h = _de_vuelta(b) / b.unidad.velocidad_kt
        b.regreso = b.fin + timedelta(hours=h)
        de_mas = b.transito_h + (b.fin - b.entrada) / timedelta(hours=1) + h - (b.unidad.autonomia_h if e.restan_h is None else e.restan_h)
        if de_mas > 1 / 60:
            pasa, vuelven[i] = True, max(h, vuelven[i] + de_mas)
    if pasa and _vez < 7:
        van = [b.puntos[0] if b.puntos and not b.aviso else d for b, d in zip(busquedas, destinos)]
        return desplegar(encargos, zona, instante, aviso, relieve, viento_kt, es_persona, pequeno, cobertura, fatiga, ideal, ola, cielo, van, fija=fija, dentro=dentro,
                         mar=mar, linea=linea, costa=costa, varadas=varadas, viento_de=viento_de, hacia=hacia, _vez=max(_vez, 3) + 1, _vuelta=vuelven)
    for a, b in comparten([b for b in busquedas if not b.aviso]):
        for x, y in ((a, b), (b, a)):
            x.avisos.append(f"Comparte zona con {y.unidad.nombre}: fijar separación vertical entre aeronaves")
    return busquedas


def _de_vuelta(b):
    """Las millas desde donde acaba la traza hasta su base, y deja puesta esa derrota."""
    casa = [*(b.vuelta or b.ruta[-2::-1])]
    if b.unidad.aerea:
        casa = casa[-1:]
    else:
        casa = casa[next((k for k in range(len(casa) - 1, 0, -1) if _libre(b.puntos[-1], casa[k])), 0):]
    b.vuelta = casa
    return distancia([b.puntos[-1], *casa])


def solo_en_la_mar(relieve, costa, varadas):
    """El mapa de probabilidad sin lo que está en la orilla: quien barre la mar no lo encuentra, y el costeo lo cuenta aparte.

    `costa`: una muestra de las partículas pegadas a tierra, y `varadas`, qué fracción son."""
    from scipy.ndimage import gaussian_filter
    if relieve is None or len(costa) < 3 or varadas <= 0:
        return relieve
    d, (la, lo) = relieve.densidad, np.array(costa, float).T
    n, m = d.shape
    suma, _, _ = np.histogram2d(la, lo, bins=(n, m), range=((relieve.sur, relieve.norte), (relieve.oeste, relieve.este)))
    if not suma.any():
        return relieve
    total = d.sum()
    orilla = min((gaussian_filter(suma, s) for s in (1, 1.5, 2, 3, 5)), key=lambda x: np.clip(x / x.sum() * total * varadas - d, 0, None).sum())
    resto = np.clip(d - orilla / orilla.sum() * total * varadas, 0, None)
    # Con todo en la orilla queda una pizca, para que haya dónde mirar.
    resto = resto * total * max(1 - varadas, 1e-3) / resto.sum() if resto.sum() > 0 else d * max(1 - varadas, 1e-3)
    return replace(relieve, densidad=resto)


def sin_recorrer(busquedas, costa, varadas):
    """(partículas de la costa que no ve ninguna de esas búsquedas, qué fracción son de todas)."""
    if not len(costa):
        return costa, varadas
    visto = np.any([b.visto(*np.array(costa, float).T) > 0 for b in busquedas], axis=0)
    resto = [p for p, v in zip(costa, np.broadcast_to(visto, len(costa))) if not v]
    return resto, varadas * len(resto) / len(costa)


def separacion_minima(unidad):
    """Por debajo, los tramos no se siguen bien. Cifra propia."""
    return 0.1 if unidad.aerea else 0.05


def comparten(busquedas):
    """Parejas de aeronaves con parte de sus zonas en común a la vez."""
    vuelan = [b for b in busquedas if b.unidad.aerea and b.visto]
    return [(a, b) for i, a in enumerate(vuelan) for b in vuelan[i + 1:] if a.entrada < b.fin and b.entrada < a.fin and (a.patron not in patrones.DE_AREA or b.patron not in patrones.DE_AREA)
            and (b.visto(*np.array(a.puntos).T).any() or a.visto(*np.array(b.puntos).T).any())]


def _primer_destino(e, zona, costa):
    """El centro de la zona; para costear, la costa con partículas que pilla más cerca."""
    if e.patron == "OS" and len(costa):
        aqui = e.posicion or (e.unidad.lat, e.unidad.lon)
        return tuple(min(costa, key=lambda p: distancia([aqui, p])))
    return zona.lat, zona.lon


def _viajes(pares):
    """`llegadas`, con un destino por unidad."""
    salida, grupos = [None] * len(pares), {}
    for i, (_, d) in enumerate(pares):
        grupos.setdefault(tuple(d), []).append(i)
    for d, suyos in grupos.items():
        for i, v in zip(suyos, llegadas([pares[i][0] for i in suyos], d)):
            salida[i] = v
    return salida


def _sin(relieve, sueltas):
    """El mapa de probabilidad con lo que esas trazas no ven."""
    la, lo = relieve.centros
    lo, la = np.meshgrid(lo, la)
    resto = np.ones(la.shape)
    for b in sueltas:
        if b.patron != "OS":        # lo que mira un costeo ya no está en el mapa
            resto *= 1 - b.visto(la, lo)
    return replace(relieve, densidad=relieve.densidad * resto)


def _datum(relieve):
    """Donde se concentra la probabilidad: el máximo del mapa suavizado con la mitad del radio que encierra el 50 %."""
    from scipy.ndimage import gaussian_filter
    _, radio = patrones.radio_mitad(relieve)
    la, lo = relieve.centros
    d = gaussian_filter(relieve.densidad, max(radio / 2, 0.05) / ((relieve.norte - relieve.sur) * 60 / len(la)))
    f, c = np.unravel_index(d.argmax(), d.shape)
    return float(la[f]), float(lo[c])


def _rumbo_entre(a, b):
    x, y = a_plano(*b, *a)
    return float(np.degrees(np.arctan2(x, y)) % 360)


def _sin_sol(puntos, centro, desde, hasta):
    """Los grados que hay que girar la traza, los menos, para no llevar el sol bajo de frente; 0 si no molesta o no se gana nada."""
    x, y = a_plano(*np.array(puntos, float).T, *centro)
    def minutos(g):
        c, s = np.cos(np.radians(g)), np.sin(np.radians(g))
        return sum(t[3] for t in de_frente(list(zip(*a_geo(x * c + y * s, y * c - x * s, *centro))), desde, hasta))
    de = {0: minutos(0)}
    if de[0] < 5:
        return 0
    for g in (s * k for k in range(5, 50, 5) for s in (1, -1)):
        de[g] = minutos(g)
        if de[g] < 5:
            return g
    mejor = min(de, key=lambda g: (de[g], abs(g)))
    return mejor if de[mejor] < 0.7 * de[0] else 0


def _hasta_el_final(b, millas):
    """Recorrida la traza, ha terminado: no se queda allí hasta agotar las horas."""
    if (hechas := distancia(b.puntos)) < .98 * millas:
        sobra = (b.fin - b.entrada) * (1 - hechas / millas)
        b.fin, b.regreso, b.esfuerzo_mn2 = b.fin - sobra, b.regreso - sobra, hechas * b.barrido_mn


def _trazar(b, zona, relieve, mapa, ideal, fija, linea, costa, varadas, viento_de, dentro, mar):
    """La traza de un patrón que no es un reparto de la zona, con todo el esfuerzo de la unidad. Si no se puede hacer, `b.aviso` dice por qué."""
    u = b.unidad
    millas, rumbo = b.esfuerzo_mn2 / b.barrido_mn, zona.eje if viento_de is None else viento_de
    centro = (zona.lat, zona.lon) if fija or relieve is None else _datum(relieve)
    if b.patron == "SS":
        rumbo = _rumbo_entre(b.ruta[-2], centro)           # el de llegada: se empieza sin virar
        z, por = patrones.cuadro(b.barrido_mn, millas, centro, rumbo, mapa, ideal), "demasiado esfuerzo para un cuadro expansivo"
        if z and (giro := _sin_sol(z.puntos, centro, b.entrada, b.fin)):
            z = patrones.cuadro(b.barrido_mn, millas, centro, (rumbo + giro) % 360, mapa, ideal)
            b.avisos.append("Tramos reorientados para evitar el sol de frente")
    elif b.patron == "VS":
        z = patrones.sectores(b.barrido_mn, millas, centro, rumbo, u.aerea, patrones.TRAMO_MINIMO.get(u.tipo, 0), mapa, ideal)
        por = "la búsqueda por sectores no da un radio practicable con estas horas"
    elif b.patron in ("TSR", "TSN"):
        z = linea and patrones.derrota(b.barrido_mn, millas, linea, b.patron == "TSR", relieve, ideal)
        por = "no da tiempo a recorrer la derrota" if linea else "no hay derrota que seguir en este caso"
    elif b.patron == "OS":
        z = patrones.costeo(b.barrido_mn, millas, costa, varadas, u.aerea, (u.lat, u.lon))
        por = "sin partículas pegadas a la costa: no hay tramo que costear" if len(costa) < 3 or varadas <= 0 else "no se ha podido trazar la línea de costa"
    else:
        raise ValueError(f"Patrón de búsqueda desconocido: {b.patron}")
    if not z:
        b.aviso = por
        return
    if dentro is not None and not bool(np.all(dentro(*np.array(z.contorno).T))):
        b.aviso = f"{patrones.NOMBRES[b.patron].lower()}: la traza sale de la zona SAR de España"
        return
    if mar and not fija and b.patron != "OS" and (en_tierra := _sobre_tierra(z.puntos)) > SOBRA:
        b.aviso = f"{patrones.NOMBRES[b.patron].lower()}: {en_tierra:.0%} de la traza sobre tierra".replace("%", " %")
        return
    b.zona, b.puntos, b.separacion_mn, b.primer_giro, b.medida, b.contorno, b.visto = z.zona, z.puntos, z.separacion_mn, z.giro, z.medida, z.contorno, z.visto
    b.poc, b.pod, b.cobertura = z.poc, z.pod, b.barrido_mn / z.separacion_mn
    _hasta_el_final(b, millas)
    if b.patron == "OS":
        b.avisos.append("POD del costeo orientativa, 80 % como máximo: el manual no da ancho de barrido para la costa. Confirmar " + ("distancia y altura sobre los cortados" if u.aerea else "sonda y resguardo"))
    elif mar and _tierra(*np.array(z.contorno).T).any():
        b.avisos.append("Parte de la traza queda sobre tierra: ajustar manualmente")


def conjunto(busquedas, relieve):
    """(POC, POS) de todas. Las que se reparten una zona se suman; si hay otros patrones encima, lo visto dos veces no se cuenta dos veces."""
    hechas = [b for b in busquedas if not b.aviso]
    if relieve is None or all(b.patron in patrones.DE_AREA for b in hechas):
        poc = sum(b.poc for b in hechas)
        return min(poc, 1.0), sum(b.pos for b in hechas) / max(poc, 1.0)
    mar = [b for b in hechas if b.patron != "OS"]
    poc, pos = patrones.unidas([b.visto for b in mar], relieve) if mar else (0.0, 0.0)
    for b in hechas:
        if b.patron == "OS":     # sus partículas están en la orilla, fuera del mapa (`solo_en_la_mar`)
            poc, pos = poc + b.poc, pos + b.pos
    # Lo que un barrido ve de refilón fuera de su zona no se le ha apuntado a ninguna: el conjunto no puede dar más que la suma.
    return min(float(poc), sum(b.poc for b in hechas), 1.0), min(float(pos), sum(b.pos for b in hechas), 1.0)


def _cabe(zona, dentro, n=40, salvo=0.0):
    """Si está entera `dentro`, salvo esa parte: un islote más pequeño que la malla no cuenta; si lo cruza una traza, se avisa aparte."""
    l, t = (m.ravel() for m in np.meshgrid(np.linspace(-.5, .5, n), np.linspace(-.5, .5, n)))
    return bool(dentro(*a_geo(*desgirar(l * zona.largo_mn, t * zona.ancho_mn, zona.eje), zona.lat, zona.lon)).mean() >= 1 - salvo)


def _central(zona, esfuerzo, cobertura):
    escala = min(sqrt(esfuerzo / cobertura / zona.area_mn2), 1) if cobertura else 1
    return Zona(zona.lat, zona.lon, zona.largo_mn * escala, zona.ancho_mn * escala, zona.eje)


def _repartir(activas, zona, cobertura):
    """Un rectángulo central con la forma de la zona, o la zona entera sin `cobertura`, cortado en franjas según el esfuerzo de cada una."""
    total = sum(b.esfuerzo_mn2 for b in activas)
    entera = _central(zona, total, cobertura)
    largo, ancho = entera.largo_mn, entera.ancho_mn
    # Cada una, el lado que le pilla más cerca: así las derrotas no se cruzan.
    activas.sort(key=lambda b: float(girar(*a_plano(*b.ruta[0], zona.lat, zona.lon), zona.eje)[0]))
    desde = -largo / 2
    for b in activas:
        trozo = largo * b.esfuerzo_mn2 / total
        lat, lon = a_geo(*desgirar(desde + trozo / 2, 0, zona.eje), zona.lat, zona.lon)
        a, c, eje = (trozo, ancho, zona.eje) if trozo >= ancho else (ancho, trozo, (zona.eje + 90) % 180)
        b.zona = Zona(float(lat), float(lon), a, c, eje)
        b.entera, b.cobertura = entera, b.esfuerzo_mn2 / b.zona.area_mn2
        if b.cobertura > COBERTURA_MAX:             # más pasadas no encuentran más: ha terminado antes
            sobra = (b.fin - b.entrada) * (1 - COBERTURA_MAX / b.cobertura)
            b.fin, b.regreso, b.esfuerzo_mn2, b.cobertura = b.fin - sobra, b.regreso - sobra, b.esfuerzo_mn2 * COBERTURA_MAX / b.cobertura, COBERTURA_MAX
        desde += trozo


def _corta(puntos, millas):
    """Si la traza gasta bastante menos que las millas que da tiempo a buscar: pasa con pocas pasadas, al redondear."""
    return distancia(puntos) < 0.85 * millas


def _rematar(b, relieve, ideal, patron=None, fija=False, hacia=None):
    """Traza de la parte de zona que le toca. Sin `patron`, paralelos, salvo que el sol obligue a girar los tramos."""
    z, medio = b.zona, b.entrada + (b.fin - b.entrada) / 2
    b.sol = [(t, *sol(t, z.lat, z.lon)) for t in (b.entrada, medio, b.fin)]
    ejes = [z.eje, (z.eje + 90) % 180]
    malos = [sum(_deslumbra(h, az, e) for _, h, az in b.sol) for e in ejes]
    gira = malos[1] < malos[0] if patron is None else patron == "CS"
    eje, b.patron = ejes[gira], "CS" if gira else "PS"
    if patron is None and malos[0] and not malos[1]:
        b.avisos.append("Tramos reorientados para evitar el sol de frente")
    desde = _mas_probable(z, relieve) if b.patron == "CS" and relieve else None
    una = b.barrido_mn / b.cobertura
    n = max(int(np.ceil(separacion_minima(b.unidad) / una - 1e-9)), 1)      # más juntos no se pueden navegar: con la misma longitud de traza, N pasadas N veces más separadas
    ida, b.separacion_mn, b.primer_giro = _tramos(z, una * n, eje, desde or b.ruta[-2], hacia)
    millas = b.esfuerzo_mn2 / b.barrido_mn
    if n == 1 and (_corta(ida, millas) or distancia(ida) > 1.06 * millas):
        # Con pocas pasadas, al redondear sobra o falta mucho tiempo: las más que dé tiempo a hacer, y la cobertura, la de esas.
        for cuantas in range(len(ida) // 2 + 1, 0, -1):
            ida, b.separacion_mn, b.primer_giro = _tramos(z, una, eje, desde or b.ruta[-2], hacia, cuantas)
            if distancia(ida) <= 1.06 * millas:
                break
        else:                       # ni una entera
            if not fija:
                b.zona = z = replace(z, **{"ancho_mn" if gira else "largo_mn": (z.ancho_mn if gira else z.largo_mn) * millas / distancia(ida)})
                ida, b.separacion_mn, b.primer_giro = _tramos(z, una, eje, desde or b.ruta[-2], hacia, 1)
        b.cobertura = b.barrido_mn / b.separacion_mn
    b.puntos = [p for k in range(n) for p in (ida[::-1] if k % 2 else ida)]
    if n == 1 and _corta(b.puntos, millas):
        _hasta_el_final(b, millas)
    if n > 1:
        b.avisos.append(f"{n} pasadas con tramos cada {b.separacion_mn:.2f} mn: en una sola, cada {una:.3f} mn, navegación de difícil ejecución".replace(".", ","))
    b.contorno = z.vertices
    b.visto = lambda la, lo: np.where(z.contiene(la, lo), b.pod, 0.0)
    b.pod = pod(b.cobertura, ideal)
    b.poc = poc_en(z, relieve) if relieve else 0.0
    _repasar(b, fija)


def _mitades(zona, relieve):
    """La probabilidad de cada media zona, partida a lo largo, y el centro de cada una."""
    lat, lon = a_geo(*desgirar(np.array([-1, 1]) * zona.largo_mn / 4, 0, zona.eje), zona.lat, zona.lon)
    partes = [Zona(float(a), float(o), zona.largo_mn / 2, zona.ancho_mn, zona.eje) for a, o in zip(lat, lon)]
    return [(poc_en(p, relieve), p) for p in partes]


def _mas_probable(zona, relieve):
    """Un punto fuera de la zona, por el extremo con más probabilidad: el barrido transversal empieza por ahí (5.6.15)."""
    _, p = max(_mitades(zona, relieve), key=lambda x: x[0])
    return zona.lat + (p.lat - zona.lat) * 4, zona.lon + (p.lon - zona.lon) * 4


SOBRA = 0.1         # lo más que puede ir sobre tierra la traza de una aeronave, o cortarla la de una embarcación antes de rodear


def _sobre_tierra(puntos):
    """Qué parte de la traza va sobre tierra."""
    p = np.array(puntos, float)
    largo = np.r_[0, np.cumsum(np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1]) * np.cos(np.radians(p[0, 0]))))]
    s = np.linspace(0, largo[-1], min(max(int(largo[-1] * 60 / .1), 2), 4000))
    return float(_tierra(np.interp(s, largo, p[:, 0]), np.interp(s, largo, p[:, 1])).mean())


RODEO = 1.25        # lo más que puede alargar una traza el rodear tierra


def _por_agua(puntos, pares):
    """La traza de una embarcación sin pisar tierra: lo que la corta, la rodea. None si no se puede o si alarga demasiado. `pares`: se busca de dos en dos."""
    if _tierra(*np.array(puntos).T).any() or _sobre_tierra(puntos) > SOBRA:
        return None
    salida = [puntos[0]]
    for i, (a, b) in enumerate(zip(puntos, puntos[1:])):
        medio = []
        if not _libre(a, b):
            r = rutas_por_mar([a], b)[0]
            if not r or not all(_libre(p, q) for p, q in zip(r, r[1:])):
                return None
            medio = r[1:-1]
        # Repetidos en los paralelos, para que los tramos sigan yendo de dos en dos.
        salida += [q for p in medio for q in ((p, p) if pares else (p,))] + [b]
    return salida if distancia(salida) <= RODEO * distancia(puntos) + 0.2 else None


def _solo_agua(b, fija):
    """Una embarcación ni busca ni pasa por tierra. En una zona puesta a mano se avisa; en las demás no se propone."""
    if b.unidad.aerea:
        return
    limpia = _por_agua(b.puntos, b.patron in patrones.DE_AREA)
    if limpia:
        b.puntos = limpia
    elif fija:
        b.avisos.append("Algún tramo atraviesa tierra: ajustar manualmente")
    else:
        b.aviso = "su traza pisaría tierra: sin hueco solo de agua en esa zona"
        return
    # La ida acaba donde empieza la traza, y la vuelta sale de donde termina.
    if len(b.ruta) > 1 and not _libre(b.ruta[-2], b.puntos[0]) and (r := rutas_por_mar([b.ruta[-2]], b.puntos[0])[0]):
        b.ruta = [*b.ruta[:-2], *r]
    casa = b.vuelta or b.ruta[::-1]
    if not _libre(b.puntos[-1], casa[0]) and (r := rutas_por_mar([b.puntos[-1]], casa[-1])[0]):
        b.vuelta = r[1:]


def _repasar(b, fija=False):
    """Lo común a todas las trazas: el sol, la noche, la tierra y los avisos."""
    z, medio = b.zona, b.entrada + (b.fin - b.entrada) / 2
    b.sol = b.sol or [(t, *sol(t, z.lat, z.lon)) for t in (b.entrada, medio, b.fin)]
    b.ruta = [*b.ruta[:-1], b.puntos[0]]
    _solo_agua(b, fija)
    if frente := aviso_de_frente(de_frente(b.puntos, b.entrada, b.fin)):
        b.avisos.append(frente)
    orto, ocaso = orto_ocaso(medio, z.lat, z.lon)
    if any(h < -0.833 for _, h, _ in b.sol):
        luz = f" (orto {orto:%H:%M}, ocaso {ocaso:%H:%M} UTC)" if orto and ocaso else ""
        b.avisos.append(f"{DE_NOCHE}{luz}: el ancho de barrido visual solo es válido con luz diurna" + _ojos(b.unidad))
    if b.cobertura < 0.5 and b.patron != "OS":
        b.avisos.append("Cobertura inferior a 0,5: el manual recomienda reducir la zona")
    if b.patron not in patrones.DE_AREA and b.separacion_mn < separacion_minima(b.unidad):
        b.avisos.append(f"Tramos cada {b.separacion_mn:.3f} mn: navegación de difícil ejecución".replace(".", ",", 1)
                        + ", valorar una cobertura menor")
    if horizonte_mn(b.unidad.altura_m) < b.barrido_mn / 2:
        b.avisos.append("El ancho de barrido supera el horizonte a esa altura: revisar")
