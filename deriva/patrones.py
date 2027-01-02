"""Patrones de búsqueda del Manual SAR II (5.6) y de IAMSAR II (capítulo 5): la traza de cada uno, su POC y su POD.

Paralelos (PS) y transversal (CS) se reparten una zona y los hace `despliegue`. Aquí están los que no son un rectángulo repartido:
cuadro expansivo (SS), sectores (VS), por la derrota (TSR y TSN) y costeo (OS). Todos gastan el mismo esfuerzo y se miden con la misma ley
de detección, así que sus POS se pueden comparar.
"""
from dataclasses import dataclass
from math import ceil, pi, radians, sin

import numpy as np

from .areas import Zona
from .geo import a_geo, a_plano, desgirar, girar
from .unidades import _libre, _tierra, distancia

NOMBRES = {"PS": "Paralelos", "CS": "Barrido transversal", "SS": "Cuadro expansivo", "VS": "Sectores",
           "TSR": "Por la derrota, ida y vuelta", "TSN": "Por la derrota, solo ida", "OS": "Costeo"}
NOMBRES_SRU = {"PS": "Parallel Search", "CS": "Creeping Line Search", "SS": "Expanding Square Search", "VS": "Sector Search",
          "TSR": "Track Line Return Search", "TSN": "Track Line Non-Return Search", "OS": "Shoreline Search"}
DE_AREA = {"PS", "CS"}
RADIO = {True: (2.0, 20.0), False: (0.5, 5.0)}    # mn, de un sector: aeronave y superficie (5.6.33 y 5.6.39)
LADO_SS = 15.0              # mn desde el dátum que admite un cuadro expansivo
A_LA_COSTA = {True: 0.15, False: 0.1}    # mn a las que se recorre la costa; una persona en la orilla se ve de cerca
TRAMO_MINIMO = {"avion": 3.0, "helicoptero": 1.0}  # mn: con menos, los virajes se comen la búsqueda


@dataclass
class Traza:
    puntos: list
    separacion_mn: float
    zona: Zona                # rectángulo que la encierra
    contorno: list            # lo que se barre, para dibujarlo
    poc: float
    pod: float
    giro: str                 # primer viraje, como en SRUtxt
    medida: str               # lo que define la traza, para el plan de acción
    visto: object             # función (lat, lon) -> POD en ese punto

    @property
    def pos(self):
        return self.poc * self.pod


def _pod(c, ideal):
    from scipy.special import erf
    c = np.asarray(c, float)
    return erf(np.sqrt(pi) / 2 * c) if ideal else 1 - np.exp(-c)


def densidad(relieve, lat, lon):
    from scipy.ndimage import map_coordinates
    filas, columnas = relieve.densidad.shape
    return map_coordinates(relieve.densidad, [(np.asarray(lat) - relieve.sur) / (relieve.norte - relieve.sur) * filas - 0.5,
                                              (np.asarray(lon) - relieve.oeste) / (relieve.este - relieve.oeste) * columnas - 0.5], order=1, cval=0)


def malla(relieve, finura=3):
    """(lat, lon, probabilidad) de puntos repartidos por todo el mapa, `finura` por celda y lado."""
    f, c = (n * finura for n in relieve.densidad.shape)
    la = relieve.sur + (np.arange(f) + .5) * (relieve.norte - relieve.sur) / f
    lo = relieve.oeste + (np.arange(c) + .5) * (relieve.este - relieve.oeste) / c
    lo, la = np.meshgrid(lo, la)
    punto = (relieve.norte - relieve.sur) * 60 / f * (relieve.este - relieve.oeste) * 60 * np.cos(np.radians(la.mean())) / c
    d = densidad(relieve, la, lo) * punto
    queda = d > d.max() * 1e-4
    return la[queda], lo[queda], d[queda]


def radio_mitad(relieve):
    """(centro, millas): el dátum y el radio que encierra la mitad de la probabilidad a su alrededor."""
    lat, lon, p = malla(relieve, 1)
    return _mitad(lat, lon, p)


def _mitad(lat, lon, p):
    la, lo = float((lat * p).sum() / p.sum()), float((lon * p).sum() / p.sum())
    r = np.hypot(*a_plano(lat, lon, la, lo))
    orden = np.argsort(r)
    acumulada = np.cumsum(p[orden]) / p.sum()
    return (la, lo), float(r[orden][np.searchsorted(acumulada, 0.5)])


def _medir(traza_visto, puntos_mapa, dentro):
    """(poc, pod) de lo que cae `dentro`."""
    if puntos_mapa is None:
        return 0.0, 0.0
    lat, lon, p = puntos_mapa
    en = dentro(lat, lon)
    poc = float(p[en].sum())
    return min(poc, 1.0), float((p[en] * traza_visto(lat[en], lon[en])).sum() / poc) if poc > 0 else 0.0


def _girada(x, y, rumbo, centro):
    lat, lon = a_geo(*desgirar(np.asarray(x, float), np.asarray(y, float), rumbo), *centro)
    return [(float(a), float(b)) for a, b in zip(np.atleast_1d(lat), np.atleast_1d(lon))]


def cuadro(barrido, millas, centro, rumbo, mapa=None, ideal=True):
    """Desde el dátum hacia fuera; los dos primeros tramos miden S y cada dos crecen otra S; los tres últimos, iguales (5.6.21 a 5.6.28)."""
    mejor = None
    for n in range(2, 41, 2):                     # 5, 9, 13, 17… tramos
        s = millas / (n * n + 2 * n)
        lado = (n + 1) * s
        if lado / 2 > LADO_SS or mejor and s < 0.02:
            continue
        cob = barrido / s
        if mejor and cob < 0.5:                   # el manual no baja de ahí en la primera búsqueda (5.3.8)
            continue
        dentro = lambda la, lo, m=lado / 2: np.max(np.abs(girar(*a_plano(la, lo, *centro), rumbo)), axis=0) <= m
        pod = float(_pod(cob, ideal))
        poc = _medir(lambda la, lo: pod, mapa, dentro)[0]
        valor = poc * pod if mapa is not None else -abs(cob - 1)
        if mejor is None or valor > mejor[0] or barrido / mejor[2] < 0.5:
            mejor = valor, n, s, lado, pod, poc, dentro
    if not mejor:
        return None
    _, n, s, lado, pod, poc, dentro = mejor
    x, y, largo = [0.0], [0.0], [*(k for k in range(1, n + 1) for _ in (0, 1)), n]
    for i, k in enumerate(largo):                 # proa, estribor, popa, babor
        x.append(x[-1] + (k * s if i % 4 == 0 else -k * s if i % 4 == 2 else 0))
        y.append(y[-1] + (k * s if i % 4 == 1 else -k * s if i % 4 == 3 else 0))
    zona = Zona(*centro, lado, lado, rumbo % 180)
    return Traza(_girada(x, y, rumbo, centro), s, zona, zona.vertices, poc, pod, "Right", f"{len(largo)} tramos desde el dátum\nEl primero, de {s:.2f} mn".replace(".", ","),
                 lambda la, lo: np.where(dentro(la, lo), pod, 0.0))


def _sectores(radio, diametros, rumbo, centro):
    """Vértices de una pasada: del dátum al borde, viraje y otra vez por el dátum. Con `diametros` impar se cierra sola."""
    paso, a, angulos = 180 / diametros, 0.0, [0.0]
    for k in range(diametros):
        a += paso
        angulos.append(a)
        if k < diametros - 1:
            a += 180
            angulos.append(a)
    g = np.radians(angulos)
    return [centro, *_girada(radio * np.cos(g), radio * np.sin(g), rumbo, centro), centro]


def sectores(barrido, millas, centro, rumbo, aerea, minimo=0.0, mapa=None, ideal=True):
    """Radios que pasan todos por el dátum (5.6.30 a 5.6.39). Una embarcación vira 120°; si le sobra tiempo, repite por las derrotas intermedias."""
    bajo, alto = RADIO[aerea]
    mejor = None
    for diametros in ((3, 5, 7, 9) if aerea else (3,)):
        vuelta = diametros * (2 + 2 * sin(radians(90 / diametros)))      # en radios: 9 con tres diámetros
        for pasadas in range(1, 13):
            radio = millas / (vuelta * pasadas)
            if not max(bajo, minimo) <= radio <= alto:
                continue
            angulo = pi / (diametros * pasadas)   # entre derrotas, contando todas las pasadas
            visto = lambda la, lo, r=radio, g=angulo: _pod(barrido / np.maximum(np.hypot(*a_plano(la, lo, *centro)) * g, 1e-3), ideal)
            dentro = lambda la, lo, r=radio: np.hypot(*a_plano(la, lo, *centro)) <= r
            poc, pod = _medir(visto, mapa, dentro)
            valor = poc * pod if mapa is not None else -abs(barrido / (radio * angulo / 2) - 1)
            # A igualdad, menos virajes.
            if mejor is None or valor > mejor[0] * 1.02 + 1e-9:
                mejor = valor, radio, diametros, pasadas, angulo, visto, dentro, poc, pod
    if not mejor:
        return None
    _, radio, diametros, pasadas, angulo, visto, dentro, poc, pod = mejor
    puntos = [centro]
    for k in range(pasadas):
        puntos += _sectores(radio, diametros, rumbo + k * 180 / (diametros * pasadas), centro)[1:]
    if mapa is None:
        r = (np.arange(200) + .5) / 200 * radio
        pod = float((_pod(barrido / (r * angulo), ideal) * r).sum() / r.sum())
    g = np.linspace(0, 2 * pi, 49)[:-1]
    return Traza(puntos, radio * angulo / 2, Zona(*centro, 2 * radio, 2 * radio, rumbo % 180), _girada(radio * np.cos(g), radio * np.sin(g), rumbo, centro), poc, pod, "Right",
                 f"Radio de {radio:.1f} mn\n{diametros} diámetros{f', {pasadas} pasadas' if pasadas > 1 else ''}".replace(".", ","),
                 lambda la, lo: np.where(dentro(la, lo), visto(la, lo), 0.0))


def _a_trozos(x, y, n):
    """La misma línea con `n` puntos igual de separados, y su largo."""
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    t = np.linspace(0, s[-1], n)
    return np.interp(t, s, x), np.interp(t, s, y), float(s[-1])


def _a_lado(x, y, d):
    """La línea movida `d` a estribor."""
    dx, dy = np.gradient(x), np.gradient(y)
    m = np.maximum(np.hypot(dx, dy), 1e-9)
    return x + dy / m * d, y - dx / m * d


def derrota(barrido, millas, linea, vuelve, relieve=None, ideal=True, _dan=None):
    """A lo largo de la derrota prevista (5.6.19 y 5.6.20), llevada con la deriva a donde hoy hay más probabilidad."""
    centro, n = tuple(float(c) for c in np.mean(linea, axis=0)), 121
    x0, y0, largo = _a_trozos(*a_plano(*np.array(linea, float).T, *centro), n)
    if largo < 0.5:
        return None
    opciones = []
    for pasadas in ((2, 4, 6, 8) if vuelve else (1, 3, 5, 7)):
        for cob in (0.5, 0.75, 1.0, 1.5, 2.0):
            s = barrido / cob
            for parte in (1, 0.75, 0.5, 0.35, 0.25):
                tramo = min(millas / pasadas - s, largo) if parte == 1 else largo * parte
                if 0.5 <= tramo <= millas / pasadas - s + 1e-9 and pasadas * s < tramo:
                    opciones.append((pasadas, cob, s, tramo))
    if not opciones:
        return None
    if relieve is None:
        pasadas, cob, s, tramo = min(opciones, key=lambda o: (-o[3], abs(o[1] - 1)))
        mejor, poc, i = (pasadas, cob, s, tramo), 0.0, 0
        x, y = x0, y0
    else:
        de = lambda x, y: densidad(relieve, *a_geo(x, y, *centro))
        # La línea entera se traslada a donde más probabilidad pisa: primero a lo grande y luego fina.
        ux, uy = a_plano(np.array([relieve.sur, relieve.norte]), np.array([relieve.oeste, relieve.este]), *centro)
        cx, cy, paso = ux.mean() - x0[n // 2], uy.mean() - y0[n // 2], max(np.ptp(ux), np.ptp(uy), largo) / 16
        for lado in (10, 4, 4):
            g = np.arange(-lado, lado + 1) * paso
            dx, dy = (m.ravel()[:, None] for m in np.meshgrid(cx + g, cy + g))
            pisa = de(x0 + dx, y0 + dy).mean(1)
            # Si da casi igual, lo menos movida posible.
            k = min(np.flatnonzero(pisa >= pisa.max() * 0.995), key=lambda k: abs(dx[k, 0]) + abs(dy[k, 0]))
            cx, cy, paso = float(dx[k, 0]), float(dy[k, 0]), paso / 4
        x, y = x0 + cx, y0 + cy
        bandas, mejor, valor = {}, None, 0.0
        for o in opciones:
            ancho = o[0] * o[2]
            if round(ancho, 4) not in bandas:
                f = (np.arange(9) + .5) / 9 - .5
                lados = [_a_lado(x, y, ancho * q) for q in f]
                franja = np.mean([de(*q) for q in lados], axis=0) * ancho * largo / (n - 1)
                bandas[round(ancho, 4)] = np.concatenate([[0], np.cumsum(franja)])
            suma, v = bandas[round(ancho, 4)], min(max(round((n - 1) * o[3] / largo), 2) + 1, n)
            dentro = suma[v:] - suma[:-v]
            k = int(dentro.argmax())
            esta = float(dentro[k]) * float(_pod(o[1], ideal))
            if mejor is None or esta > valor * 1.02:
                mejor, valor, poc, i = o, esta, min(float(dentro[k]), 1.0), k
        pasadas, cob, s, tramo = mejor
    v, pod = min(max(round((n - 1) * tramo / largo), 2) + 1, n), float(_pod(cob, ideal))
    x, y = x[i:i + v], y[i:i + v]
    px, py = [], []
    for k in range(pasadas):
        a, b = _a_lado(x, y, (k - (pasadas - 1) / 2) * s)
        px += list(a if k % 2 == 0 else a[::-1])
        py += list(b if k % 2 == 0 else b[::-1])
    puntos = _sencilla(px, py, centro, 0.02)
    dan, hechas = _dan or millas, distancia(puntos)     # con curvas, las pasadas de fuera son más largas de lo contado
    if hechas > 1.02 * dan and millas > .5 * dan:
        return derrota(barrido, millas * min(dan / hechas, .97), linea, vuelve, relieve, ideal, dan)
    a, b = _a_lado(x, y, -pasadas * s / 2), _a_lado(x, y, pasadas * s / 2)
    contorno = _sencilla([*a[0], *b[0][::-1]], [*a[1], *b[1][::-1]], centro, 0.02)

    def visto(la, lo):
        p, q = a_plano(np.ravel(la), np.ravel(lo), *centro)
        cerca = np.min(np.hypot(p[:, None] - x, q[:, None] - y), axis=1) <= max(pasadas * s / 2, tramo / len(x) / 2)
        return np.where(cerca, pod, 0.0).reshape(np.shape(la))
    return Traza(puntos, s, _caja(contorno), contorno, poc, pod, "Right", f"{pasadas} {'pasadas' if pasadas > 1 else 'pasada'} de {tramo:.1f} mn".replace(".", ","), visto)


def _sencilla(x, y, centro, mn):
    """Quita los puntos que no cambian la línea más de `mn`."""
    p = np.column_stack([x, y])
    queda, pila = np.zeros(len(p), bool), [(0, len(p) - 1)]
    queda[[0, -1]] = True
    while pila:
        i, j = pila.pop()
        if j <= i + 1:
            continue
        d, largo = p[j] - p[i], np.hypot(*(p[j] - p[i]))
        r = p[i + 1:j] - p[i]
        lejos = np.abs(r[:, 0] * d[1] - r[:, 1] * d[0]) / largo if largo > 1e-9 else np.hypot(*r.T)
        k = int(lejos.argmax())
        if lejos[k] > mn:
            queda[i + 1 + k] = True
            pila += [(i, i + 1 + k), (i + 1 + k, j)]
    la, lo = a_geo(*p[queda].T, *centro)
    return [(float(a), float(b)) for a, b in zip(la, lo)]


def _caja(puntos):
    """El rectángulo, según los ejes de la línea, que encierra los puntos."""
    lat0, lon0 = np.mean(puntos, axis=0)
    x, y = a_plano(*np.array(puntos, float).T, lat0, lon0)
    _, ejes = np.linalg.eigh(np.cov(x, y))
    eje = float(np.degrees(np.arctan2(ejes[0, 1], ejes[1, 1])))
    l, t = girar(x, y, eje)
    la, lo = a_geo(*desgirar((l.min() + l.max()) / 2, (t.min() + t.max()) / 2, eje), lat0, lon0)
    largo, ancho = np.ptp(l), max(np.ptp(t), 0.1)
    return Zona(float(la), float(lo), float(largo), float(ancho), eje % 180) if largo >= ancho else Zona(float(la), float(lo), float(ancho), float(largo), (eje + 90) % 180)


POD_COSTA = 0.8         # lo más que se da por visto costeando: el manual no trae ancho de barrido para la costa. Cifra propia, hasta tener un dato mejor


def costeo(barrido, millas, costa, varadas, aerea, desde, lejos_mas=0.0):
    """A lo largo del tramo de costa donde queda pegada más probabilidad. `costa`: posiciones de partículas varadas; `varadas`: la fracción que son de todas.

    La POD es la de pasar a esa distancia de quien está en la orilla, con la misma ley del cubo inverso; el manual no da tabla para la costa.
    """
    import contourpy
    from scipy.ndimage import distance_transform_edt
    if len(costa) < 3 or varadas <= 0:
        return None
    costa = np.array(costa, float)
    centro, margen = tuple(costa.mean(0)), 0.8
    x, y = a_plano(*costa.T, *centro)
    d = A_LA_COSTA[aerea] + lejos_mas
    paso = max(d / 2, max(np.ptp(x), np.ptp(y)) / 900)
    ex, ey = (np.arange(c.min() - margen, c.max() + margen + paso, paso) for c in (x, y))
    mx, my = np.meshgrid(ex, ey)
    la, lo = a_geo(mx, my, *centro)
    tierra = _tierra(la.ravel(), lo.ravel()).reshape(la.shape)
    if not tierra.any() or tierra.all():
        return None
    lejos = distance_transform_edt(~tierra) * paso
    mejor = None
    for linea in contourpy.contour_generator(ex, ey, lejos).lines(max(d, paso)):
        largo = float(np.hypot(*np.diff(linea, axis=0).T).sum())
        if largo < 0.3:
            continue
        n = max(ceil(largo / 0.05), 3)
        px, py, largo = _a_trozos(*linea.T, n)
        hueco = np.hypot(x[:, None] - px, y[:, None] - py)
        k, cerca = hueco.argmin(1), hueco.min(1) <= d + 0.35
        peso = np.bincount(k[cerca], minlength=n)
        v = min(max(int(n * millas / largo), 2), n)        # los puntos que da tiempo a recorrer
        suma = np.concatenate([[0], np.cumsum(peso)])
        ventana = suma[v:] - suma[:-v]
        i = int(ventana.argmax())
        if ventana[i] and (mejor is None or ventana[i] > mejor[0]):
            con = np.flatnonzero(peso[i:i + v]) + i
            i0, i1 = max(con[0] - 4, 0), min(con[-1] + 5, n)   # sin las puntas donde no hay nadie
            mejor = int(ventana[i]), px[i0:i1], py[i0:i1]
    if not mejor:
        return None
    dadas, px, py = mejor
    tramo = float(np.hypot(np.diff(px), np.diff(py)).sum())
    if np.hypot(*np.subtract(a_plano(*desde, *centro), (px[-1], py[-1]))) < np.hypot(*np.subtract(a_plano(*desde, *centro), (px[0], py[0]))):
        px, py = px[::-1], py[::-1]
    una = 1 - np.exp(-(barrido / d) ** 2 / (4 * pi))
    pasadas = min(max(int(millas / max(tramo, 0.1)), 1), 6)
    pasadas = next((n for n in range(1, pasadas) if 1 - (1 - una) ** n >= POD_COSTA), pasadas)        # las que aportan algo
    pod = min(1 - (1 - una) ** pasadas, POD_COSTA)
    linea = _sencilla(px, py, centro, 0.03)
    if not aerea and not all(_libre(p, q) for p, q in zip(linea, linea[1:])):      # una embarcación, un poco más abierta hasta que no toque
        return costeo(barrido, millas, costa, varadas, aerea, desde, lejos_mas + 0.05) if lejos_mas < 0.2 else None
    puntos = list(linea)
    for k in range(1, pasadas):
        puntos += (linea[::-1] if k % 2 else linea)[1:]
    a, b = _a_lado(px, py, -d), _a_lado(px, py, d)
    contorno = _sencilla([*a[0], *b[0][::-1]], [*a[1], *b[1][::-1]], centro, 0.03)

    def visto(la, lo):
        p, q = a_plano(np.ravel(la), np.ravel(lo), *centro)
        return np.where(np.min(np.hypot(p[:, None] - px, q[:, None] - py), axis=1) <= d + 0.35, pod, 0.0).reshape(np.shape(la))
    return Traza(puntos, 2 * d, _caja(contorno), contorno, float(dadas / len(costa) * varadas), float(pod), "Left",
                 f"{tramo:.1f} mn de costa a {d:.2f} mn de la orilla{f', {pasadas} pasadas' if pasadas > 1 else ''}".replace(".", ","), visto)


def util(patron, puntos):
    """Los tramos en los que se busca, de dos en dos: en paralelos, los largos; en los demás, todos."""
    if patron in DE_AREA:
        return list(puntos)
    return [q for a, b in zip(puntos, puntos[1:]) if distancia((a, b)) > 1e-4 for q in (a, b)]


def unidas(partes, relieve):
    """(poc, pos) de varias trazas que se pueden pisar: lo que ve una y no la otra, sin contarlo dos veces. `partes`: funciones (lat, lon) -> POD."""
    lat, lon, p = malla(relieve, 2)
    vistas = [v(lat, lon) for v in partes]
    alguna = np.any([v > 0 for v in vistas], axis=0)
    return min(float(p[alguna].sum()), 1.0), float((p * (1 - np.prod([1 - v for v in vistas], axis=0))).sum())
