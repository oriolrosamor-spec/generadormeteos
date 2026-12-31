"""Una embarcación que salió hacia un sitio y no llegó: de dónde, cuándo y a qué velocidad, con lo que no se sabe de cada cosa.

Sin saber dónde se paró, cualquier milla de su ruta vale igual, y cualquier salida, hora y velocidad de las dadas también. Lo que exigiría
haberse parado después de `tope` (ahora) se descarta: eso todavía no ha podido pasar. Desde donde se paró, deriva.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from .geo import a_geo

HORA = timedelta(hours=1)


def _mar(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    return ~np.asarray(get_mask().contains_many(lon, lat))


@dataclass(frozen=True)
class Travesia:
    """Horas en UTC sin zona. Un sitio exacto son dos puntos iguales; una hora exacta, dos horas iguales."""
    origen: tuple            # ((lat, lon), (lat, lon)): el tramo de costa de donde pudo salir
    destino: tuple
    salida: tuple            # (primera, última) hora posible
    nudos: tuple             # (mínima, máxima)
    tope: datetime
    desvio: float = 0.15     # error probable del rumbo, en fracción de lo navegado: el de la estima en el Manual SAR para embarcaciones menores

    def __post_init__(self):
        if self.salida[1] < self.salida[0]:
            raise ValueError("Travesía: la última hora de salida es anterior a la primera")
        if self.salida[0] >= self.tope:
            raise ValueError("Travesía: la hora de salida todavía no ha llegado")
        if not 0.5 <= self.nudos[0] <= self.nudos[1] <= 60:
            raise ValueError("Travesía: la velocidad va de 0,5 a 60 nudos, de menor a mayor")
        if not 0 <= self.desvio <= 0.5:
            raise ValueError("Travesía: el desvío va del 0 al 50 %")
        millas = self.millas(*[np.array([p[k] for p in (*self.origen, *self.origen)]) for k in (0, 1)],
                             *[np.array([p[k] for p in (*self.destino, *self.destino[::-1])]) for k in (0, 1)])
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

    def sortear(self, n, rng):
        """(lat, lon, segundos desde la primera salida) de `n` paradas posibles, por orden de hora."""
        hechas, faltan = [], n
        for _ in range(60):
            m = max(4 * faltan, 2000)
            u, w, f, s, k = rng.random((5, m))
            (la, lo), (la2, lo2) = ([a + q * (b - a) for a, b in zip(*t)] for q, t in ((u, self.origen), (w, self.destino)))
            millas = f * self.millas(la, lo, la2, lo2)
            t = s * (self.salida[1] - self.salida[0]).total_seconds() + millas / (self.nudos[0] + k * (self.nudos[1] - self.nudos[0])) * 3600
            lat, lon = la + f * (la2 - la), lo + f * (lo2 - lo)
            if self.desvio:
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
        return (f"Travesía de {rango(*(round(m) for m in self._millas), 'mn')} a {rango(*self.nudos, 'kt')}".replace(".", ",")
                + f". Habría llegado {f'entre el {a:%d/%m %H:%M} y el {b:%d/%m %H:%M}' if a != b else f'el {a:%d/%m %H:%M}'} UTC"
                + f". No se supone dónde se paró: cualquier milla navegada antes del {self.fin:%d/%m %H:%M} UTC vale igual, y desde ahí deriva"
                + (f". Desvío de la ruta, {self.desvio * 100:.0f} % de lo navegado" if self.desvio else ""))
