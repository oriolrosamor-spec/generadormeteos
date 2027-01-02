"""Repasa cada derrota antes de usarla: que no pise tierra ni islotes, que deje resguardo a la costa y que no vire sin motivo.

`revisar` dice lo que está mal; `corregir` quita los virajes que sobran. No conoce sondas, balizas ni tráfico: no es para navegar.
"""
import numpy as np

from . import derrota

HOLGADO_MN = {"": 1.0, "cabotaje": 1.0, "altura": 3.0}      # a partir de aquí nadie vira para pasar más lejos


def _puntos(p, q):
    """Un punto cada 0,03 mn del tramo, o 3.000 si es muy largo."""
    t = np.linspace(0, 1, int(np.clip(derrota.millas(p, q) / .03, 2, 3000)) + 1)
    return p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])


def _a_puerto(lat, lon, camino):
    return np.minimum(*(60 * np.hypot(lat - p[0], (lon - p[1]) * np.cos(np.radians(p[0]))) for p in (camino[0], camino[-1])))


def pisa(p, q, camino):
    """El primer punto de tierra del tramo, o None. No cuenta el muelle de los dos puertos."""
    la, lo = _puntos(p, q)
    mal = np.flatnonzero(derrota._tierra(la, lo) & (_a_puerto(la, lo, camino) > derrota.MUELLE_MN))
    return (float(la[mal[0]]), float(lo[mal[0]])) if len(mal) else None


def sobran(camino, vale):
    """El camino sin los virajes que se pueden ahorrar: `vale(u, v, w)` dice si de `u` a `w` se va derecho sin pasar por `v`."""
    camino, k = list(camino), 1
    while k < len(camino) - 1:
        if vale(*camino[k - 1:k + 2]):
            camino.pop(k); k = max(k - 1, 1)
        else:
            k += 1
    return camino


def _arrimado(p, q, camino, navega, lejos):
    """Dónde pasa más arrimado de lo que debe, o None."""
    la, lo = _puntos(p, q)
    falta = derrota.resguardo(_a_puerto(la, lo, camino), navega) - lejos(la, lo)
    return (float(la[falta.argmax()]), float(lo[falta.argmax()])) if falta.max() > 0 else None


def _ahorrable(camino, navega, cerrado=None):
    lejos = derrota._lector(camino)
    minimo = lambda *tramos: min(float(lejos(*_puntos(*t)).min()) for t in tramos)
    def vale(u, v, w):
        if pisa(u, w, camino) or cerrado and derrota._cruza(u, w, *cerrado):
            return False
        if _arrimado(u, w, camino, navega, lejos):
            return False
        return minimo((u, w)) >= min(HOLGADO_MN[navega], minimo((u, v), (v, w)))
    return vale


def corregir(camino, navega="", cerrado=None):
    antes, camino = None, list(camino)
    while camino != antes and len(camino) > 2:      # quitar uno puede dejar de más otro anterior
        antes, camino = camino, sobran(camino, _ahorrable(camino, navega, cerrado))
    return camino


def revisar(camino, navega="", cerrado=None):
    """[(«tierra», «resguardo» o «quiebro», (lat, lon))] de lo que está mal; [] si va bien."""
    camino = [tuple(map(float, p)) for p in camino]
    lejos, mal = derrota._lector(camino), []
    for p, q in zip(camino, camino[1:]):
        if donde := pisa(p, q, camino):
            mal.append(("tierra", donde))
        elif donde := _arrimado(p, q, camino, navega, lejos):
            mal.append(("resguardo", donde))
    vale = _ahorrable(camino, navega, cerrado)
    return mal + [("quiebro", v) for u, v, w in zip(camino, camino[1:], camino[2:]) if vale(u, v, w)]


def avisos(travesia):
    """Una frase por cada derrota de la travesía que pisa tierra, con el primer sitio; [] si van bien. Solo de punto a punto: de una costa entera no hay una sola derrota."""
    from .geo import texto_posicion
    if travesia.origen[0] != travesia.origen[-1]:
        return []
    sitios = []
    for lista in (travesia.giros[0], travesia.otras[0]):
        for d, g in zip(travesia.destino, lista):
            if g is not None and d[0] == d[-1]:
                c = (travesia.origen[0], *g, d[0])
                sitios += [x for p, q in zip(c, c[1:]) if (x := pisa(p, q, c))][:1]
    return [f"La derrota cruza tierra en {t}: indicar otro punto de salida o de llegada" for t in dict.fromkeys(texto_posicion(*x) for x in sitios)]
