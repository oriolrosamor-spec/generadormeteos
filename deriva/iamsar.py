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


def calcular(caso):
    """{horizonte: {objeto: resultado}}. Una derrota solo se resuelve por Monte Carlo."""
    a = caso.ajustes
    salida = {h: {} for h in a.horizontes_h}
    inicios = sorted({caso.t0, caso.t1})
    for objeto in caso.objetos:
        # Con hora incierta: un dátum para la deriva más larga y otro para la más corta.
        # Con varios modelos, un par de dátums por combinación: el área los encierra a todos.
        ramas = [[recorrido(c, p, lado, t) for lado in "LR"]
                 for *_, c in combinaciones(caso) for p in propiedades(objeto, a.abatimientos) for t in inicios]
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
                    suelo = a.error_corriente_kt * s0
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
                "circulos": [(*map(float, a_geo(x, y, caso.lat, caso.lon)), float(r)) for x, y, r in circulos],
                "error_probable_mn": max(errores),
                "deriva_mn": float(np.hypot(mx, my)),
                "rumbo": rumbo(mx, my),
            }
    return salida
