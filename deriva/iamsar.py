"""Método manual: dátums a babor y estribor del viento, error total probable y área."""
from datetime import timedelta

import numpy as np

from .areas import rectangulo_de_circulos
from .caso import combinaciones, flujo
from .geo import a_geo, componentes, rumbo
from .objetos import abatimiento_kt, propiedades


def error_total(de, x, y):
    """E = √(De² + X² + Y²) (Manual SAR II, 4.5)."""
    return float(np.sqrt(de ** 2 + x ** 2 + y ** 2))


def recorrido(caso, props, lado, inicio):
    """Posición (x, y) y longitud recorrida acumulada, en millas, en cada instante."""
    ts = caso.tiempos(inicio)
    h = np.array([(b - a).total_seconds() / 3600 for a, b in zip(ts, ts[1:])])
    medios = [a + (b - a) / 2 for a, b in zip(ts, ts[1:])]
    viento, corriente = flujo(caso.viento, medios, desde=True), flujo(caso.corriente, medios)
    dx, dy, x, y = np.zeros(len(h)), np.zeros(len(h)), 0.0, 0.0
    for i, paso in enumerate(h):
        lat, lon = a_geo(x, y, caso.lat, caso.lon)
        (wu, wv), (cu, cv) = viento(i, lat, lon), corriente(i, lat, lon)
        hacia = np.degrees(np.arctan2(wu, wv))
        sotavento, traves = abatimiento_kt(props, np.hypot(wu, wv), lado)
        lu, lv = componentes(hacia, sotavento)
        tu, tv = componentes(hacia + 90, traves)
        dx[i], dy[i] = (cu + lu + tu) * paso, (cv + lv + tv) * paso
        x, y = x + dx[i], y + dy[i]
    acumular = lambda d: np.concatenate([[0], np.cumsum(d)])
    return ts, acumular(dx), acumular(dy), acumular(np.hypot(dx, dy))


def tres_datums(caso, ramas, pesos):
    """{"izquierda", "centro", "derecha": [(instante, lat, lon)]}, mirando a sotavento.

    Con varios modelos, abatimientos u horas posibles, cada lado es la media de sus ramas, con el peso de cada modelo.
    El centro es el punto medio de los otros dos, donde el Manual SAR centra el área.
    """
    ts, signo = caso.tiempos(), -1 if caso.ajustes.hacia_atras else 1
    lados = []
    for k in (0, 1):
        xy = [[np.interp([signo * (t - r[k][0][0]) / timedelta(hours=1) for t in ts],
                         [signo * (t - r[k][0][0]) / timedelta(hours=1) for t in r[k][0]], c) for c in r[k][1:3]] for r in ramas]
        lados.append(np.average(xy, axis=0, weights=pesos))
    izquierda, derecha = lados
    salida = {}
    for nombre, (x, y) in (("izquierda", izquierda), ("centro", (izquierda + derecha) / 2), ("derecha", derecha)):
        lat, lon = a_geo(x, y, caso.lat, caso.lon)
        salida[nombre] = [(t, float(a), float(o)) for t, a, o in zip(ts, lat, lon)]
    return salida


def calcular(caso):
    """{horizonte: {objeto: resultado}}. Una derrota solo se resuelve por Monte Carlo."""
    a = caso.ajustes
    salida = {h: {} for h in a.horizontes_h}
    inicios = sorted({caso.t0, caso.t1})
    for objeto in caso.objetos:
        # Con hora incierta: un dátum para la deriva más larga y otro para la más corta.
        # Con varios modelos, un par de dátums por combinación: el área los encierra a todos.
        origen = [(peso, c, p, t) for _, peso, c in combinaciones(caso) for p in propiedades(objeto, a.abatimientos) for t in inicios]
        ramas = [[recorrido(c, p, lado, t) for lado in "LR"] for _, c, p, t in origen]
        tres = tres_datums(caso, ramas, [peso for peso, *_ in origen])
        for h in a.horizontes_h:
            instante = caso.instante(h)
            circulos, datums, errores = [], [], []
            for rama in ramas:
                puntos = []
                for ts, x, y, largo in rama:
                    s = [abs(t - ts[0]) / timedelta(hours=1) for t in ts]
                    s0 = abs(instante - ts[0]) / timedelta(hours=1)
                    puntos.append([float(np.interp(s0, s, c)) for c in (x, y, largo)])
                (xl, yl, ll), (xr, yr, lr) = puntos
                de_l, de_r = ll * a.error_deriva, lr * a.error_deriva
                if a.formula_error == "manual":
                    # La corriente puede fallar aunque la deriva prevista sea corta: ver validacion/README.md.
                    suelo = a.minimo_deriva_kt * s0
                    de_l, de_r = max(de_l, suelo), max(de_r, suelo)
                separacion = float(np.hypot(xr - xl, yr - yl))
                if a.formula_error == "sarmap":
                    # E = De + X alrededor de cada dátum.
                    parciales = [(xl, yl, de_l + a.x_mn), (xr, yr, de_r + a.x_mn)]
                else:
                    e_l, e_r = (error_total(d, a.x_mn, a.error_medio_mn) for d in (de_l, de_r))
                    if separacion > 4 * max(e_l, e_r):
                        # Divergencia grande: cada dátum lleva su propia área.
                        parciales = [(xl, yl, e_l), (xr, yr, e_r)]
                    else:
                        de = (de_l + de_r + separacion) / 2
                        parciales = [((xl + xr) / 2, (yl + yr) / 2, error_total(de, a.x_mn, a.error_medio_mn))]
                circulos += [(x, y, e * a.fs) for x, y, e in parciales]
                datums += [(xl, yl), (xr, yr)]
                errores += [e for *_, e in parciales]
            mx, my = np.mean(datums, axis=0)
            zona = rectangulo_de_circulos(circulos, rumbo(mx, my) if np.hypot(mx, my) > 0.01 else 0.0,
                                          caso.lat, caso.lon)
            salida[h][objeto] = {
                "zona": zona,
                "datums": [tuple(map(float, a_geo(x, y, caso.lat, caso.lon))) for x, y in datums],
                "tres": {k: [q for q in v if abs(q[0] - caso.t0) <= abs(instante - caso.t0)] for k, v in tres.items()},
                "circulos": [(*map(float, a_geo(x, y, caso.lat, caso.lon)), float(r)) for x, y, r in circulos],
                "error_probable_mn": max(errores),
                "deriva_mn": float(np.hypot(mx, my)),
                "rumbo": rumbo(mx, my),
            }
    return salida
