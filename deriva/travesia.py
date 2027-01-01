"""Una embarcación que salió hacia un sitio y no llegó: de dónde, cuándo y a qué velocidad, con lo que no se sabe de cada cosa.

Sin saber dónde se paró, cualquier milla de su ruta vale igual, y cualquier salida, hora y velocidad de las dadas también. Lo que exigiría
haberse parado después de `tope` (ahora) se descarta: eso todavía no ha podido pasar. Desde donde se paró, deriva.

Cómo navegaba tampoco se sabe. Con `gobierno` «incierto», a partes iguales: a rumbo fijo sin corregir lo que la empujan la corriente y el
viento, corrigiendo hacia el destino cada varias horas, o a rumbo hasta ver un faro e ir hacia él. Son supuestos, no medidas.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from .geo import a_geo

HORA = timedelta(hours=1)
PASO_S = 1800.0             # del empuje mientras navega
FIJO, A_RATOS, FAROS = range(3)
CORRIGE_H = (3, 12)         # cada cuánto se corrige a ratos: cada embarcación, lo suyo
FARO_MN = 18                # a lo que se ve un faro alto desde una embarcación baja; de día, la costa


@lru_cache(maxsize=1)
def faros():
    """[lat, lon] de los faros de Baleares, del Nomenclátor del IGN. El de Cabrera, que no viene, va aproximado."""
    f = Path(__file__).with_name("lugares.json")
    otros = {"Cap de ses Salines", "Punta de ses Crestes"}       # tienen faro, pero vienen solo como cabos
    return np.array(sorted({(39.129, 2.922)} | {(la, lo) for _, n, la, lo in (json.loads(f.read_text(encoding="utf-8"))["lugares"] if f.exists() else [])
                            if n in otros or re.match(r"far[eo]? (?!vell|vermell)", n.lower())})).reshape(-1, 2)


def _mar(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    return ~np.asarray(get_mask().contains_many(lon, lat))


@dataclass(frozen=True)
class Travesia:
    """Horas en UTC sin zona. Un sitio exacto son dos puntos iguales; una hora exacta, dos horas iguales."""
    origen: tuple            # ((lat, lon), (lat, lon)): el tramo de costa de donde pudo salir
    destino: tuple           # uno o varios tramos: cada embarcación iba a uno, todos igual de probables
    salida: tuple            # (primera, última) hora posible
    nudos: tuple             # (mínima, máxima)
    tope: datetime
    gobierno: str = "incierto"   # «incierto», «rumbo» (fijo, sin corregir) o «gps» (se ciñe a su ruta)
    desvio: float = 0.15     # error probable del rumbo, en fracción de lo navegado: el de la estima en el Manual SAR para embarcaciones menores

    def __post_init__(self):
        if not self.destino:
            raise ValueError("Travesía: falta el destino")
        if self.gobierno not in ("incierto", "rumbo", "gps"):
            raise ValueError("Travesía: gobierno no válido")
        if self.salida[1] < self.salida[0]:
            raise ValueError("Travesía: la última hora de salida es anterior a la primera")
        if self.salida[0] >= self.tope:
            raise ValueError("Travesía: la hora de salida todavía no ha llegado")
        if not 0.5 <= self.nudos[0] <= self.nudos[1] <= 60:
            raise ValueError("Travesía: la velocidad va de 0,5 a 60 nudos, de menor a mayor")
        if not 0 <= self.desvio <= 0.5:
            raise ValueError("Travesía: el desvío va del 0 al 50 %")
        millas = np.array([self.millas(*a, *b) for a in self.origen for d in self.destino for b in d])
        if millas.min() < 1:
            raise ValueError("Travesía: la salida y el destino son el mismo sitio")
        if millas.max() > 600:
            raise ValueError("Travesía: más de 600 millas entre la salida y el destino; revisa las posiciones")
        object.__setattr__(self, "_millas", (float(millas.min()), float(millas.max())))

    @staticmethod
    def millas(lat, lon, lat2, lon2):
        return 60 * np.hypot(lat2 - lat, (lon2 - lon) * np.cos(np.radians((lat + lat2) / 2)))

    @staticmethod
    def medio(tramo):
        return tuple((a + b) / 2 for a, b in zip(*tramo))

    @property
    def llegada(self):
        """(primera, última) hora a la que habría llegado."""
        return self.salida[0] + self._millas[0] / self.nudos[1] * HORA, self.salida[1] + self._millas[1] / self.nudos[0] * HORA

    @property
    def fin(self):
        """La última hora a la que pudo pararse."""
        return min(self.tope, self.llegada[1])

    def _navegar(self, lat, lon, meta, nudos, sale, para, empuje, modo=None, cada=None, error=None, marcas=None):
        """(lat, lon, llegó) al pararse: rumbo y velocidad por el agua más el empuje de cada sitio y hora. `error`: el suyo, en fracción de su velocidad."""
        modo, error = np.zeros(len(lat), int) if modo is None else modo, np.zeros((2, len(lat))) if error is None else error
        def hacia(k, la, lo):
            y, x = 60 * (la - lat[k]), 60 * (lo - lon[k]) * np.cos(np.radians((la + lat[k]) / 2))
            d = np.maximum(np.hypot(x, y), 1e-6)
            return nudos[k] * x / d, nudos[k] * y / d, d
        todas = np.arange(len(lat))
        ve, vn, _ = hacia(todas, *meta)
        llego, pensado, luces = np.zeros(len(lat), bool), sale.copy(), faros()
        if len(luces):      # los de cerca de donde sale no son los que busca
            luces = luces[self.millas(*luces.T, *self.medio(self.origen)) > 2 * FARO_MN]
        t = PASO_S * np.floor(sale.min() / PASO_S)
        while t < para.max():
            dt = (np.minimum(para, t + PASO_S) - np.maximum(sale, t)).clip(0) / 3600
            k = np.flatnonzero((dt > 0) & ~llego)
            if len(k):
                toca = k[(modo[k] == A_RATOS) & (t - pensado[k] >= cada[k])] if cada is not None else k[:0]
                if len(toca):
                    ve[toca], vn[toca], d = hacia(toca, meta[0][toca], meta[1][toca])
                    pensado[toca] = t
                va_e, va_n = ve[k] + error[0, k] * nudos[k], vn[k] + error[1, k] * nudos[k]
                q = np.flatnonzero(modo[k] == FAROS)
                if len(q) and len(luces):
                    lejos = self.millas(lat[k[q], None], lon[k[q], None], *luces.T)
                    j = lejos.argmin(1)
                    ve_luz = lejos[np.arange(len(q)), j] < FARO_MN
                    q, j = q[ve_luz], j[ve_luz]
                    va_e[q], va_n[q], d = hacia(k[q], *luces[j].T)
                    llego[k[q[d < nudos[k[q]] * PASO_S / 3600 + 0.5]]] = True       # quien llega al faro no se ha perdido
                e, n = empuje(self.salida[0] + timedelta(seconds=float(t + PASO_S / 2)), lat[k], lon[k])
                lat[k], lon[k] = a_geo((va_e + e) * dt[k], (va_n + n) * dt[k], lat[k], lon[k])
                if marcas is not None:
                    marcas.append((float(lat[0]), float(lon[0])))
            t += PASO_S
        return lat, lon, llego

    def traza(self, empuje):
        """Por cada destino, por dónde habría ido sin corregir, saliendo a media zona y a media hora, a la velocidad media: ([(lat, lon)], a dónde creía llegar)."""
        return [self._traza(empuje, self.medio(d)) for d in self.destino]

    def _traza(self, empuje, b):
        a = self.medio(self.origen)
        v, sale = sum(self.nudos) / 2, (self.salida[1] - self.salida[0]).total_seconds() / 2
        tope = (self.tope - self.salida[0]).total_seconds()
        if sale >= tope:
            return [a], a
        millas = float(self.millas(*a, *b))
        para = min(sale + millas / v * 3600, tope)
        marcas, f = [a], (para - sale) / 3600 * v / millas
        uno = lambda x: np.array([float(x)])
        self._navegar(uno(a[0]), uno(a[1]), (uno(b[0]), uno(b[1])), uno(v), uno(sale), uno(para), empuje, marcas=marcas)
        return marcas, tuple(x + f * (y - x) for x, y in zip(a, b))

    def sortear(self, n, rng, empuje=None):
        """(lat, lon, segundos desde la primera salida) de `n` paradas posibles, por orden de hora. `empuje(t, lat, lon)`: (este, norte) en nudos."""
        hechas, faltan = [], n
        for _ in range(60):
            m = max(4 * faltan, 2000)
            u, w, f, s, k = rng.random((5, m))
            la, lo = (a + u * (b - a) for a, b in zip(*self.origen))
            d = np.array(self.destino)[rng.integers(0, len(self.destino), m)]
            la2, lo2 = (d[:, 0] + w[:, None] * (d[:, 1] - d[:, 0])).T
            millas = f * self.millas(la, lo, la2, lo2)
            sale, nudos = s * (self.salida[1] - self.salida[0]).total_seconds(), self.nudos[0] + k * (self.nudos[1] - self.nudos[0])
            t = sale + millas / nudos * 3600
            if self.gobierno != "gps" and empuje:
                j = t <= (self.tope - self.salida[0]).total_seconds()        # lo demás no ha pasado aún: no hace falta seguirlo
                la, lo, la2, lo2, millas, sale, nudos, t = (x[j] for x in (la, lo, la2, lo2, millas, sale, nudos, t))
                if not len(t):
                    continue
                modo = rng.integers(0, 3, len(t)) if self.gobierno == "incierto" else np.full(len(t), FIJO)
                lat, lon, llego = self._navegar(la.copy(), lo.copy(), (la2, lo2), nudos, sale, t, empuje, modo, rng.uniform(*CORRIGE_H, len(t)) * 3600,
                                                rng.normal(0, self.desvio / np.sqrt(2 * np.log(2)), (2, len(t))))
                lat, lon, t = (x[~llego] for x in (lat, lon, t))
            else:
                lat, lon = la + f * (la2 - la), lo + f * (lo2 - lo)
            if self.desvio and not (self.gobierno != "gps" and empuje):
                # Una fracción de lo navegado, como una estima. 1,1774: de error probable a sigma.
                dlat, dlon = a_geo(*(rng.normal(0, self.desvio / np.sqrt(2 * np.log(2)), (2, m)) * millas), lat, 0.0)
                lat, lon = dlat, lon + dlon
            vale = (t <= (self.tope - self.salida[0]).total_seconds()) & _mar(lat, lon)
            hechas.append(np.stack([lat, lon, t])[:, vale][:, :faltan])
            faltan -= hechas[-1].shape[1]
            if not faltan:
                x = np.concatenate(hechas, 1)
                return x[:, np.argsort(x[2], kind="stable")]
        raise ValueError("Travesía: la ruta no pasa por el mar o acaba de salir; revisa la salida y el destino")

    def texto(self):
        """Lo que se supone, en una frase."""
        rango = lambda a, b, u: f"{a:.3g} {u}" if a == b else f"{a:.3g} a {b:.3g} {u}"
        a, b = self.llegada
        return (f"Travesía {f'hacia {len(self.destino)} destinos posibles, a partes iguales, ' if len(self.destino) > 1 else ''}de {rango(*(round(m) for m in self._millas), 'mn')} a {rango(*self.nudos, 'kt')}".replace(".", ",")
                + f". Llegada estimada: {f'entre el {a:%d/%m %H:%M} y el {b:%d/%m %H:%M}' if a != b else f'el {a:%d/%m %H:%M}'} UTC"
                + f". Punto de parada desconocido: igual probabilidad en toda la derrota navegada antes del {self.fin:%d/%m %H:%M} UTC, con deriva desde ese punto"
                + {"rumbo": ". Gobierno a rumbo fijo, con abatimiento y deriva durante la navegación", "gps": ". Gobierno con GPS, ceñido a la ruta",
                   "incierto": ". Modo de gobierno desconocido; hipótesis a partes iguales: rumbo sin corrección, corrección cada varias horas o rumbo hasta avistar un faro"}[self.gobierno]
                + (f". Desvío de la ruta, {self.desvio * 100:.0f} % de lo navegado" if self.desvio else ""))
