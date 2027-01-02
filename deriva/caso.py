"""Entrada del motor. `Caso` es lo que se teclea en un minuto; `Ajustes`, lo avanzado."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

import numpy as np

from .geo import componentes
from .travesia import Travesia

# Factores de seguridad por número de búsqueda (Manual SAR II, tabla 4-2).
FACTORES_SEGURIDAD = (1.1, 1.6, 2.0, 2.3, 2.5)

# Error probable de la situación, en millas. Orientativos (IAMSAR II, cuadro N-1):
# hay que contrastarlos con la edición en vigor.
ERROR_NAVEGACION = {"gps": 0.1, "radar": 1.0, "visual": 1.0, "astronomica": 2.0,
                    "desconocida": 15.0, "desconocida_buque": 5.0}      # sin saber cómo navegaba: cuadro N-2


def a_utc(t):
    if t.tzinfo is None:
        raise ValueError("La hora debe llevar zona horaria (UTC o local), para no confundirlas")
    return t.astimezone(timezone.utc).replace(tzinfo=None)


@dataclass(frozen=True)
class Serie:
    """Viento o corriente manual: [(hora, dirección en grados, nudos), ...].

    Un solo dato vale para todo el caso. Con varios se interpola y no se extrapola.
    El viento se da DESDE donde sopla y la corriente HACIA donde va.
    """
    datos: tuple

    @classmethod
    def constante(cls, direccion, nudos):
        return cls(((None, direccion, nudos),))

    def __post_init__(self):
        object.__setattr__(self, "datos", tuple(tuple(d) for d in self.datos))
        if not self.datos:
            raise ValueError("Serie sin datos")
        for _, direccion, nudos in self.datos:
            if not 0 <= direccion <= 360 or not 0 <= nudos < 200:
                raise ValueError(f"Dirección o velocidad fuera de rango: {direccion}/{nudos}")
        if len(self.datos) > 1:
            horas = [a_utc(d[0]) for d in self.datos]
            if any(b <= a for a, b in zip(horas, horas[1:])):
                raise ValueError("Las horas de la serie deben ir en orden creciente")

    @property
    def es_constante(self):
        return len(self.datos) == 1

    def cubrir(self, tiempos, desde=False):
        """(este, norte) en nudos del flujo en cada instante UTC."""
        u, v = componentes(np.array([d[1] + (180 if desde else 0) for d in self.datos], float),
                           np.array([d[2] for d in self.datos], float))
        if self.es_constante:
            return np.full(len(tiempos), u[0]), np.full(len(tiempos), v[0])
        base = a_utc(self.datos[0][0])
        ts = [(a_utc(d[0]) - base).total_seconds() for d in self.datos]
        t = np.array([(x - base).total_seconds() for x in tiempos])
        if t.min() < ts[0] or t.max() > ts[-1]:
            raise ValueError("Los datos de viento o corriente no cubren todo el caso: "
                             f"hacen falta de {min(tiempos):%d/%m %H:%M} a {max(tiempos):%d/%m %H:%M} UTC")
        return np.interp(t, ts, u), np.interp(t, ts, v)


@dataclass(frozen=True)
class Conjunto:
    """Varios modelos del mismo flujo. Cada partícula vive en uno; quien pide un solo valor recibe la media."""
    miembros: tuple
    pesos: tuple

    es_constante = False

    @property
    def nombre(self):
        return "Combinación de " + ", ".join(m.corto for m in self.miembros)

    def cubre(self, t):
        return all(m.cubre(t) for m in self.miembros)

    def dentro(self, lat, lon):
        return np.all([m.dentro(lat, lon) for m in self.miembros], axis=0)

    def en(self, t, lat, lon):
        uv = np.array([m.en(t, lat, lon) for m in self.miembros])
        return tuple(np.average(uv, axis=0, weights=self.pesos))


def combinaciones(caso):
    """[(nombre, peso, caso con un solo viento y una sola corriente)]. Los pesos suman 1."""
    def partes(f):
        return [(f, 1.0)] if not isinstance(f, Conjunto) else list(zip(f.miembros, np.array(f.pesos) / sum(f.pesos)))
    nombre = lambda f: getattr(f, "corto", "a mano" if f else "sin datos")
    return [(f"{nombre(v)} + {nombre(c)}", float(pv * pc), replace(caso, viento=v, corriente=c))
            for v, pv in partes(caso.viento) for c, pc in partes(caso.corriente)]


def flujo(fuente, tiempos, desde=False):
    """Función (i, lat, lon) -> (este, norte) en nudos en el instante `tiempos[i]`."""
    if fuente is None:
        return lambda i, lat, lon: (0.0, 0.0)
    if isinstance(fuente, Serie):
        u, v = fuente.cubrir(tiempos, desde)
        return lambda i, lat, lon: (u[i], v[i])

    def en_campo(i, lat, lon):
        u, v = fuente.en(tiempos[i], lat, lon)
        return (float(u[0]), float(v[0])) if np.ndim(lat) == 0 else (u, v)
    return en_campo


@dataclass(frozen=True)
class Ajustes:
    """Parámetros de SARMAP, con valores por defecto listos para usar."""
    # Método
    metodos: tuple = ("montecarlo", "iamsar")
    hacia_atras: bool = False              # Backtrack
    horizontes_h: tuple = (6, 12, 24, 48, 72)
    # Error de la última posición conocida (X = situación + estima)
    navegacion: str = "gps"
    error_posicion_mn: float | None = None  # si se da, manda sobre `navegacion`
    estima_mn: float = 0.0                 # distancia navegada a la estima
    error_estima: float = 0.15             # fracción de esa distancia
    # Objeto: (multiplicador, modificador en nudos, divergencia). Dos = solución minimax.
    abatimientos: tuple = ()
    # Modelo
    paso_min: int = 10
    particulas: int = 5000                 # por objeto
    costa: bool = True
    costa_deslizante: bool = False         # Slippery shorelines
    prob_trasluchada_h: float = 0.04       # cambio de lado respecto al viento
    semilla: int = 0
    # Error probable (50 %) en Monte Carlo. Va cambiando en cada partícula y pierde la memoria en unas horas
    # (0: fijo). Ajustados con boyas: ver validacion/README.md
    error_viento_kt: float = 3.5
    memoria_viento_h: float = 8.0
    error_corriente_kt: float = 0.4
    memoria_corriente_h: float = 8.0
    # Área IAMSAR
    formula_error: str = "manual"          # "manual" (cuadrática) o "sarmap" (suma)
    error_deriva: float = 0.125            # fracción de la deriva; 1/8 a 1/3
    minimo_deriva_kt: float = 0.3          # en "manual", el error de deriva no baja de esto por hora
    error_medio_mn: float = 0.1            # Y, navegación de la unidad de búsqueda
    num_busqueda: int = 1
    factor_seguridad: float | None = None  # si se da, manda sobre `num_busqueda`
    # Zonas Monte Carlo
    poc_prioritaria: float = 0.5
    poc_amplia: float = 0.9

    def __post_init__(self):
        object.__setattr__(self, "horizontes_h", tuple(sorted(set(self.horizontes_h))))
        object.__setattr__(self, "abatimientos", tuple(tuple(a) for a in self.abatimientos))
        comprobaciones = (
            (self.metodos and set(self.metodos) <= {"montecarlo", "iamsar"}, "metodos"),
            (self.horizontes_h and 0 < self.horizontes_h[0] and self.horizontes_h[-1] <= 240, "horizontes_h"),
            (self.navegacion in ERROR_NAVEGACION, "navegacion"),
            (self.error_posicion_mn is None or self.error_posicion_mn >= 0, "error_posicion_mn"),
            (self.estima_mn >= 0 and 0 <= self.error_estima <= 1, "estima"),
            (len(self.abatimientos) <= 2, "abatimientos"),
            (1 <= self.paso_min <= 60 and 60 % self.paso_min == 0, "paso_min (divisor de 60)"),
            (100 <= self.particulas <= 50000, "particulas"),
            (0 <= self.prob_trasluchada_h < 1, "prob_trasluchada_h"),
            (self.error_viento_kt >= 0 and self.error_corriente_kt >= 0, "error de viento o corriente"),
            (min(self.memoria_viento_h, self.memoria_corriente_h, self.minimo_deriva_kt) >= 0, "memoria del error o minimo_deriva_kt"),
            (self.formula_error in ("manual", "sarmap"), "formula_error"),
            (0 <= self.error_deriva <= 1 and self.error_medio_mn >= 0, "error_deriva o error_medio_mn"),
            (self.num_busqueda >= 1, "num_busqueda"),
            (self.factor_seguridad is None or self.factor_seguridad >= 1, "factor_seguridad"),
            (0 < self.poc_prioritaria < self.poc_amplia < 1, "poc_prioritaria y poc_amplia"),
        )
        malos = [nombre for bien, nombre in comprobaciones if not bien]
        if malos:
            raise ValueError("Ajuste no válido: " + ", ".join(malos))

    @property
    def x_mn(self):
        situacion = ERROR_NAVEGACION[self.navegacion] if self.error_posicion_mn is None else self.error_posicion_mn
        return situacion + self.estima_mn * self.error_estima

    @property
    def fs(self):
        if self.factor_seguridad is not None:
            return self.factor_seguridad
        return FACTORES_SEGURIDAD[min(self.num_busqueda, len(FACTORES_SEGURIDAD)) - 1]


def con_horizontes(horizontes, mas):
    """Añade el horizonte `mas[0]` y, si hiciera falta para llegar, otro que cubra `mas[1]`."""
    h, hasta = mas
    return tuple(sorted({float(x) for x in horizontes} | {float(h)} | ({float(np.ceil(hasta))} if hasta > max(*horizontes, h) else set())))


@dataclass(frozen=True)
class Caso:
    """Obligatorio: posición, hora y objeto. Todo lo demás tiene valor por defecto."""
    lat: float
    lon: float
    hora: datetime
    objetos: tuple = ("persona",)
    viento: Serie | None = None         # o un Campo de `datos`
    corriente: Serie | None = None      # corriente TOTAL: marina + marea + arrastre del viento
    hora_hasta: datetime | None = None  # si la hora es incierta, o llegada en una derrota
    lat_hasta: float | None = None      # fin de la derrota (última posición conocida en línea)
    lon_hasta: float | None = None
    ajustes: Ajustes = field(default_factory=Ajustes)
    travesia: Travesia | None = None    # salió de una zona, a una hora y con una velocidad inciertas: manda sobre posiciones y horas

    def __post_init__(self):
        if (r := self.travesia):
            if self.ajustes.hacia_atras:
                raise ValueError("Una travesía se calcula hacia delante")
            utc = lambda t: t.replace(tzinfo=timezone.utc)
            for k, v in zip(("lat", "lon", "lat_hasta", "lon_hasta", "hora", "hora_hasta"), (*r.medio(r.origen), *(sum(x) / len(r.destino) for x in zip(*map(r.medio, r.destino))), utc(r.salida[0]), utc(r.fin))):
                object.__setattr__(self, k, v)
        objetos = (self.objetos,) if isinstance(self.objetos, str) else tuple(self.objetos)
        object.__setattr__(self, "objetos", objetos)
        if not 1 <= len(objetos) <= 9:
            raise ValueError("Entre 1 y 9 objetos")
        if (self.lat_hasta is None) != (self.lon_hasta is None):
            raise ValueError("La derrota necesita latitud y longitud finales")
        for lat, lon in ((self.lat, self.lon), (self.lat_hasta or 0, self.lon_hasta or 0)):
            if not (-80 <= lat <= 80 and -180 <= lon <= 180):
                raise ValueError(f"Posición fuera de rango: {lat}, {lon}")
        if self.es_derrota and self.hora_hasta is None:
            raise ValueError("La derrota necesita hora de salida y de llegada")
        if self.t1 < self.t0:
            raise ValueError("hora_hasta es anterior a hora")
        if self.ajustes.hacia_atras and self.t1 > self.t0:
            raise ValueError("El cálculo hacia atrás parte de una sola hora y posición")

    @property
    def es_derrota(self):
        return self.lat_hasta is not None

    @property
    def centro(self):
        """Alrededor de dónde se bajan los datos: en una derrota, la mitad del camino."""
        return ((self.lat + self.lat_hasta) / 2, (self.lon + self.lon_hasta) / 2) if self.es_derrota else (self.lat, self.lon)

    @property
    def t0(self):
        return a_utc(self.hora)

    @property
    def t1(self):
        return a_utc(self.hora_hasta) if self.hora_hasta else self.t0

    def instante(self, horizonte_h):
        """Los horizontes cuentan desde la última hora posible del suceso."""
        return self.t1 + timedelta(hours=horizonte_h) * (-1 if self.ajustes.hacia_atras else 1)

    def tiempos(self, inicio=None):
        """Instantes de cálculo, del inicio al último horizonte, cada `paso_min`."""
        inicio = inicio or self.t0
        paso = timedelta(minutes=self.ajustes.paso_min)
        fin = self.instante(self.ajustes.horizontes_h[-1])
        n = int(np.ceil(abs(fin - inicio) / paso))
        signo = -1 if self.ajustes.hacia_atras else 1
        return [inicio + signo * paso * i for i in range(n)] + [fin]
