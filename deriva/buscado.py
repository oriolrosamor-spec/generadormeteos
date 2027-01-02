"""Lo que ya se ha buscado, contado sobre las partículas: cada una vale menos si una unidad pasó por donde estaba ella a esa hora.

Es la actualización de Bayes de siempre (lo no encontrado donde se miró es menos probable), sin suponer la zona quieta.
"""
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .geo import a_plano


@dataclass(frozen=True)
class Pasada:
    """La parte de una traza recorrida, de `de` a `a` (0 a 1), entre dos horas UTC. Los tramos van de dos en dos en `puntos`."""
    puntos: tuple
    desde: datetime
    hasta: datetime
    ancho_mn: float                # la separación entre tramos: la POD ya es la media de esa franja
    pod: float
    de: float = 0.0
    a: float = 1.0

    def __post_init__(self):
        if len(self.puntos) < 2 or len(self.puntos) % 2 or not self.hasta > self.desde or not 0 <= self.de < self.a <= 1:
            raise ValueError("Lo ya buscado está incompleto: revisa las horas y la parte hecha de cada unidad")
        if not (self.ancho_mn > 0 and 0 <= self.pod <= 1):
            raise ValueError("Lo ya buscado tiene una separación o una POD imposibles")


@dataclass
class Nube:
    """Dónde está cada partícula a cada hora. Antes de soltarse, NaN."""
    t0: datetime
    s: np.ndarray                  # horas desde t0, crecientes
    lat: np.ndarray                # [partícula, hora]
    lon: np.ndarray
    grupos: dict = field(default_factory=dict)  # {objeto: partículas}

    def en(self, h):
        """Posición de cada partícula a su hora `h` (una para todas o una por partícula). Fuera de lo calculado, el extremo."""
        h = np.broadcast_to(np.clip(h, self.s[0], self.s[-1]), len(self.lat))
        j = np.clip(np.searchsorted(self.s, h), 1, len(self.s) - 1)
        f, k = (h - self.s[j - 1]) / (self.s[j] - self.s[j - 1]), np.arange(len(self.lat))
        return tuple(m[k, j - 1] * (1 - f) + m[k, j] * f for m in (self.lat, self.lon))

    def hacia(self, h):
        """A qué rumbo va la deriva a la hora `h`, de media en las tres anteriores; None si casi no se mueve."""
        x, y = (np.nanmean(v) if np.isfinite(v).any() else 0.0 for v in a_plano(*self.en(h), *self.en(max(h - 3, self.s[0]))))
        return float(np.degrees(np.arctan2(x, y)) % 360) if np.hypot(x, y) > 0.2 else None

    def visto(self, p):
        """Qué partículas quedaron dentro de la franja barrida cuando pasó la unidad."""
        lat0, lon0 = np.mean(p.puntos, axis=0)
        x, y = a_plano(*np.array(p.puntos, float).T, lat0, lon0)
        largo = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        ini, fin = p.de * largo[-1], p.a * largo[-1]
        h0, dura = ((t - self.t0).total_seconds() / 3600 for t in (p.desde, p.hasta))
        dura -= h0
        hora = lambda c: h0 + dura * (c - ini) / (fin - ini)
        dentro = np.zeros(len(self.lat), bool)
        for i in range(0, len(x) - 1, 2):
            a, b = max(largo[i], ini), min(largo[i + 1], fin)
            if b <= a:
                continue
            total = largo[i + 1] - largo[i]
            u, v = (x[i + 1] - x[i]) / total, (y[i + 1] - y[i]) / total

            def relativa(h):
                px, py = a_plano(*self.en(h), lat0, lon0)
                return (px - x[i]) * u + (py - y[i]) * v + largo[i], (py - y[i]) * u - (px - x[i]) * v
            # A media pasada se sabe por dónde anda cada una; con eso, la hora a la que la unidad está a su altura.
            l, _ = relativa(hora((a + b) / 2))
            l, t = relativa(hora(np.clip(np.nan_to_num(l, nan=a), a, b)))
            borde = p.ancho_mn / 2     # los tramos empiezan a media separación del borde de la zona
            dentro |= (np.abs(t) <= borde) & (l >= a - borde * (a == largo[i])) & (l <= b + borde * (b == largo[i + 1]))
        return dentro

    def pesos(self, pasadas):
        """Lo que vale cada partícula si no se ha encontrado en ninguna pasada."""
        w = np.ones(len(self.lat))
        for p in pasadas:
            w[self.visto(p)] *= 1 - p.pod
        return w


def pos(nube, pasadas, pesos=None):
    """Probabilidad de encontrarlo en esas pasadas; con `pesos`, sabiendo que en lo anterior no apareció."""
    pesos = np.ones(len(nube.lat)) if pesos is None else pesos
    return float(1 - (pesos * nube.pesos(pasadas)).sum() / pesos.sum())


def pesca(pesos):
    """Partículas repetidas en proporción a su peso: el resto del cálculo sigue como si todas valieran igual."""
    total = pesos.sum()
    if not total > 0:
        raise ValueError("Con lo ya buscado no queda probabilidad en ningún sitio: revisa la parte hecha")
    n = len(pesos)
    return np.searchsorted(np.cumsum(pesos) / total, (np.arange(n) + 0.5) / n).clip(max=n - 1)
