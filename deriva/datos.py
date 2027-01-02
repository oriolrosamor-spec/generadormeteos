"""Viento y corriente automáticos: SOCIB, Copernicus Marine y el archivo público de Open-Meteo (CC BY 4.0).

Se pide siempre un recuadro de grados enteros alrededor de la zona, nunca la posición
del caso. Lo de los últimos días sale de las pasadas; lo anterior, del archivo (ver `ARCHIVO_DIAS`).
"""
import json
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .caso import Conjunto
from .geo import KT

RAIZ = "https://openmeteo.s3.amazonaws.com/data_spatial/"
RAIZ_ARCHIVO = "https://openmeteo.s3.amazonaws.com/data/"
ARCHIVO_DIAS = 6  # las pasadas se guardan una semana larga; lo más antiguo está en el archivo, ya sin pasadas
HORA = timedelta(hours=1)
VIENTO = ("wind_u_component_10m", "wind_v_component_10m")
CORRIENTE = ("ocean_u_current", "ocean_v_current")


class SinDatos(ValueError):
    """No hay datos automáticos para el caso: hay que ponerlos a mano."""


@dataclass(frozen=True)
class Modelo:
    clave: str
    nombre: str
    sur: float
    oeste: float
    malla: float       # grados
    filas: int
    columnas: int
    ciclo_h: int       # cada cuánto hay pasada
    paso_h: int        # cada cuánto hay dato
    margen: int        # grados alrededor del caso
    trozo_h: int       # horas de cada fichero del archivo


AROME = Modelo("meteofrance_arome_france0025", "AROME 2,5 km (Météo-France)", 37.5, -12, 0.025, 717, 1121, 3, 1, 2, 108)
ECMWF = Modelo("ecmwf_ifs025", "ECMWF IFS 0,25°", -90, -180, 0.25, 721, 1440, 6, 3, 4, 312)
ARPEGE = Modelo("meteofrance_arpege_europe", "ARPEGE 0,1° (Météo-France)", 20, -32, 0.1, 521, 741, 6, 1, 3, 186)
SMOC = Modelo("meteofrance_currents", "SMOC 1/12° (Copernicus/Mercator)", -80, -180, 1 / 12, 2041, 4320, 24, 1, 4, 360)
# Reanálisis del mismo centro y en la misma malla que ECMWF: lo releva antes de 2024, donde el archivo no llega.
ERA5 = Modelo("copernicus_era5", "ERA5 0,25° (Copernicus/ECMWF)", -90, -180, 0.25, 721, 1440, 24, 1, 4, 504)


@dataclass(frozen=True)
class Campo:
    """Flujo en nudos, HACIA donde va, en una malla de latitudes y longitudes: u y v son [hora, lat, lon]."""
    nombre: str
    pasada: datetime
    tiempos: tuple
    lats: np.ndarray
    lons: np.ndarray
    u: np.ndarray
    v: np.ndarray

    es_constante = False

    @property
    def corto(self):
        return self.nombre.split()[0]

    def cubre(self, t):
        return self.tiempos[0] <= t <= self.tiempos[-1]

    def dentro(self, lat, lon):
        return ((lat >= self.lats[0]) & (lat <= self.lats[-1]) & (lon >= self.lons[0]) & (lon <= self.lons[-1]))

    def en(self, t, lat, lon):
        if not self.cubre(t):
            raise SinDatos(f"{self.nombre} no llega a {t:%d/%m %H:%M} UTC")
        s = np.array([(x - self.tiempos[0]).total_seconds() for x in self.tiempos])
        f = np.interp((t - self.tiempos[0]).total_seconds(), s, np.arange(len(s)))
        k = min(int(f), max(len(s) - 2, 0))
        k2, f = min(k + 1, len(s) - 1), f - k
        i, fi = _indice(self.lats, lat)
        j, fj = _indice(self.lons, lon)

        def en_punto(m):
            esquinas = [(1 - f) * m[k, a, b] + f * m[k2, a, b] for a in (i, i + 1) for b in (j, j + 1)]
            return ((1 - fi) * ((1 - fj) * esquinas[0] + fj * esquinas[1])
                    + fi * ((1 - fj) * esquinas[2] + fj * esquinas[3]))
        return en_punto(self.u), en_punto(self.v)


def _indice(eje, valor):
    f = np.interp(np.atleast_1d(valor), eje, np.arange(len(eje)))  # fuera, el valor del borde
    i = np.minimum(f.astype(int), len(eje) - 2)
    return i, f - i


@dataclass(frozen=True)
class Relevo:
    """Un modelo fino mientras alcanza y otro después, con un traspaso gradual de 6 h."""
    fino: Campo
    largo: Campo

    es_constante = False
    TRASPASO = timedelta(hours=6)

    @property
    def nombre(self):
        return f"{self.fino.nombre}; desde {self.fino.tiempos[-1]:%d/%m %H:%M} UTC, {self.largo.nombre}"

    @property
    def corto(self):
        return self.fino.corto

    @property
    def pasada(self):
        return self.fino.pasada

    def cubre(self, t):
        return self.largo.cubre(t)

    def dentro(self, lat, lon):
        return self.largo.dentro(lat, lon)

    def en(self, t, lat, lon):
        lat, lon = np.atleast_1d(lat), np.atleast_1d(lon)
        u, v = self.largo.en(t, lat, lon)
        if not self.fino.cubre(t):
            return u, v
        peso = min((self.fino.tiempos[-1] - t) / self.TRASPASO, 1.0) * self.fino.dentro(lat, lon)
        uf, vf = self.fino.en(t, lat, lon)
        return peso * uf + (1 - peso) * u, peso * vf + (1 - peso) * v


class Radar:
    """Corriente medida cada hora por un radar de costa y su proyección: media y giro inercial de las últimas horas.

    Elegido con boyas reales: ver validacion/README.md. `z` es [hora, lat, lon] = este + i·norte en nudos, NaN sin dato.
    """
    VENTANA_H, MINIMO_H, OLVIDO_H = 36, 18, 24

    def __init__(self, nombre, horas, lats, lons, z):
        self.nombre, self.lats, self.lons = nombre, np.asarray(lats), np.asarray(lons)
        self.ultima = horas[-1]
        self._medido = dict(zip(horas, z))
        hace = np.array([(t - self.ultima) / HORA for t in horas])
        m = hace > -self.VENTANA_H
        self._giro = 2 * 7.2921e-5 * 3600 * np.sin(np.radians(self.lats.mean()))  # radianes por hora
        self._media, self._inercial = self._ajustar(hace[m], np.asarray(z)[m])

    def _ajustar(self, hace, z):
        """Mínimos cuadrados celda a celda; el giro se frena para no inventarlo con pocas horas."""
        x = np.stack([np.ones(len(hace)), np.exp(-1j * self._giro * hace)], 1)
        salida = np.full((2, *z.shape[1:]), np.nan, complex)
        for i, j in zip(*np.nonzero(np.isfinite(z).sum(0) >= self.MINIMO_H)):
            hay = np.isfinite(z[:, i, j])
            a = x[hay].conj().T
            salida[:, i, j] = np.linalg.solve(a @ x[hay] + np.diag([0.5, 3.0]), a @ z[hay, i, j])
        return salida

    def _en_punto(self, m, lat, lon):
        """Interpolación con las esquinas que tengan dato; NaN si falta casi la mitad o queda fuera."""
        i, fi = _indice(self.lats, lat)
        j, fj = _indice(self.lons, lon)
        suma, peso = np.zeros(len(i), complex), np.zeros(len(i))
        for a, pa in ((i, 1 - fi), (i + 1, fi)):
            for b, pb in ((j, 1 - fj), (j + 1, fj)):
                v, w = m[a, b], pa * pb
                hay = np.isfinite(v)
                suma[hay] += (v * w)[hay]
                peso[hay] += w[hay]
        vale = (peso > 0.6) & Campo.dentro(self, np.atleast_1d(lat), np.atleast_1d(lon))
        return np.where(vale, suma / np.where(vale, peso, 1), np.nan)

    def llega(self, lat, lon):
        return bool(np.isfinite(self._en_punto(self._media, lat, lon))[0])

    def medido(self, t, lat, lon):
        antes = t.replace(minute=0, second=0, microsecond=0)
        a, f = self._medido.get(antes), (t - antes) / HORA
        b = self._medido.get(antes + HORA) if f else a
        if a is None or b is None:
            return np.full(np.atleast_1d(lat).shape, np.nan, complex)
        return (1 - f) * self._en_punto(a, lat, lon) + f * self._en_punto(b, lat, lon)

    def desvio(self, campo, lat, lon):
        """Lo que se ha apartado de media un modelo en las últimas 24 h, en nudos; None con menos de 12 medidas."""
        d = [abs(m - complex(*(x[0] for x in campo.en(t, lat, lon)))) for t in self._medido
             if t > self.ultima - 24 * HORA and campo.cubre(t) and np.isfinite(m := self.medido(t, lat, lon)[0])]
        return float(np.mean(d)) if len(d) >= 12 else None

    def corregir(self, t, lat, lon, modelo):
        """El `modelo` (este + i·norte) sustituido por lo medido o acercado a la proyección del radar."""
        hace = (t - self.ultima) / HORA
        proyectado = (self._en_punto(self._media, lat, lon)
                      + self._en_punto(self._inercial, lat, lon) * np.exp(-1j * self._giro * hace))
        peso = np.exp(-max(hace, -self.VENTANA_H - hace, 0) / self.OLVIDO_H)
        salida = np.where(np.isfinite(proyectado), peso * proyectado + (1 - peso) * modelo, modelo)
        medido = self.medido(t, lat, lon)
        return np.where(np.isfinite(medido), medido, salida)


@dataclass(frozen=True)
class ConRadar:
    """Un modelo de corriente corregido con lo que mide el radar, donde llega."""
    modelo: object     # Campo o Relevo
    radar: Radar
    peso: float = 1.0  # 0,5 si el operador duda del radar

    es_constante = False

    @property
    def nombre(self):
        return f"{self.modelo.nombre}, corregido con {self.radar.nombre} hasta el {self.radar.ultima:%d/%m %H:%M} UTC"

    @property
    def corto(self):
        return f"{self.modelo.corto}+radar"

    @property
    def pasada(self):
        return self.modelo.pasada

    def cubre(self, t):
        return self.modelo.cubre(t)

    def dentro(self, lat, lon):
        return self.modelo.dentro(lat, lon)

    def en(self, t, lat, lon):
        u, v = self.modelo.en(t, lat, lon)
        z = u + 1j * v
        z = z + self.peso * (self.radar.corregir(t, lat, lon, z) - z)
        return z.real, z.imag


# ---------- Descarga ----------
_local = threading.local()
_memoria, _candado = {}, threading.Lock()


def _sesion():
    if not hasattr(_local, "sesion"):
        import requests
        _local.sesion = requests.Session()
    return _local.sesion


def _fichero(url):
    """Fichero remoto leído a bloques: el formato pide cientos de trozos diminutos y
    cada ida y vuelta cuesta 0,1 s."""
    import fsspec
    COLA, BLOQUE = 128 * 1024, 128 * 1024

    class Remoto(fsspec.AbstractFileSystem):
        cachable = False
        bloques = []

        def _pedir(self, rango):
            for espera in (0.5, 1, None):
                try:
                    r = _sesion().get(url, headers={"Range": f"bytes={rango}"}, timeout=15)
                    r.raise_for_status()
                    return r
                except OSError as e:
                    respuesta = getattr(e, "response", None)
                    no_existe = respuesta is not None and respuesta.status_code < 500
                    if no_existe or espera is None:
                        raise
                time.sleep(espera)

        def info(self, path, **_):
            r = self._pedir(f"-{COLA}")
            tamano = int(r.headers["Content-Range"].split("/")[1])
            self.bloques = [(tamano - len(r.content), r.content)]
            return {"name": path, "size": tamano, "type": "file"}

        def cat_file(self, path, start=None, end=None, **_):
            for ini, datos in self.bloques:
                if ini <= start and end <= ini + len(datos):
                    return datos[start - ini:end - ini]
            r = self._pedir(f"{start}-{max(end, start + BLOQUE) - 1}")
            self.bloques.append((start, r.content))
            return r.content[:end - start]

        _cat_file = cat_file
    return Remoto()


def _ultima(modelo):
    """(pasada, instantes con dato) de la última pasada completa."""
    with _candado:
        guardado = _memoria.get(modelo.clave)
    if guardado and time.monotonic() - guardado[0] < 600:
        return guardado[1]
    r = _sesion().get(f"{RAIZ}{modelo.clave}/latest.json", timeout=15)
    r.raise_for_status()
    d = r.json()
    leer = lambda t: datetime.fromisoformat(t.replace("Z", "+00:00")).replace(tzinfo=None)
    valor = leer(d["reference_time"]), frozenset(leer(t) for t in d["valid_times"])
    with _candado:
        _memoria[modelo.clave] = time.monotonic(), valor
    return valor


def _recorte(modelo, pasada, t, variables, caja):
    clave = (modelo.clave, pasada, t, variables, caja)
    with _candado:
        if clave in _memoria:
            return _memoria[clave]
    from omfiles import OmFileReader
    url = f"{RAIZ}{modelo.clave}/{pasada:%Y/%m/%d/%H%MZ}/{t:%Y-%m-%dT%H%M}.om"
    i0, i1, j0, j1 = caja
    raiz = OmFileReader.from_fsspec(_fichero(url), url)
    valor = np.stack([raiz.get_child_by_name(v)[i0:i1, j0:j1] for v in variables]).astype("float32") / KT
    with _candado:
        if len(_memoria) > 600:
            for vieja in list(_memoria)[:200]:
                del _memoria[vieja]
        _memoria[clave] = valor
    return valor


def _rellenar(m):
    """La corriente no existe en tierra: junto a la costa se usa la del mar más próximo."""
    hueco = np.isnan(m).any(axis=(0, 1))
    if hueco.all():
        raise SinDatos("El modelo de corriente no tiene datos en esta zona")
    if hueco.any():
        from scipy.ndimage import distance_transform_edt
        i, j = distance_transform_edt(hueco, return_distances=False, return_indices=True)
        m = m[:, :, i, j]
    return m


def _caja(modelo, lat, lon):
    """Filas y columnas del recuadro de grados enteros alrededor del punto."""
    def tramo(valor, origen, n):
        a = np.floor(valor) - modelo.margen
        k0 = int(round((a - origen) / modelo.malla))
        k1 = int(round((a + 2 * modelo.margen + 1 - origen) / modelo.malla)) + 1
        return max(k0, 0), min(k1, n)
    return (*tramo(lat, modelo.sur, modelo.filas), *tramo(lon, modelo.oeste, modelo.columnas))


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _banda(modelo, variable, t, n, filas, columnas):
    """[lat, lon, hora] en nudos: `n` horas del archivo desde `t`, todas del mismo fichero."""
    from omfiles import OmFileReader
    if modelo.clave == ERA5.clave and t.year <= 2021:
        trozo, inicio = f"year_{t.year}", datetime(t.year, 1, 1)
    else:
        k = (t - datetime(1970, 1, 1)) // (modelo.trozo_h * HORA)
        trozo, inicio = f"chunk_{k}", datetime(1970, 1, 1) + k * modelo.trozo_h * HORA
    url = f"{RAIZ_ARCHIVO}{modelo.clave}/{variable}/{trozo}.om"
    raiz, a = OmFileReader.from_fsspec(_fichero(url), url), (t - inicio) // (modelo.paso_h * HORA)
    if len(raiz.shape) == 3:
        m = raiz[filas[0]:filas[1], columnas[0]:columnas[1], a:a + n]
    else:  # los primeros años, con la malla en una sola dimensión
        m = np.stack([raiz[i * modelo.columnas + columnas[0]:i * modelo.columnas + columnas[1], a:a + n] for i in range(*filas)])
    return m.astype("float32") / KT


def _archivo(modelo, variables, tiempos, caja, hilos):
    """[(pasada, hora, [variable, lat, lon])] de horas antiguas. Lo que el archivo no tiene no sale."""
    clave = "archivo", modelo.clave, variables, tuple(tiempos), caja
    with _candado:
        if clave in _memoria:
            return _memoria[clave]
    fichero = lambda t: ((t - datetime(1970, 1, 1)) // (modelo.trozo_h * HORA), t.year if modelo.clave == ERA5.clave else 0)
    tramos = {}
    for t in tiempos:
        tramos.setdefault(fichero(t), []).append(t)
    i0, i1, j0, j1 = caja
    bandas = [(i, min(i + 12, i1)) for i in range(i0, i1, 12)]
    salida = []
    pedidos = {f: {v: [hilos.submit(_banda, modelo, v, ts[0], len(ts), b, (j0, j1)) for b in bandas] for v in dict.fromkeys(variables)}
               for f, ts in tramos.items()}
    for f, ts in tramos.items():
        try:
            leidas = {v: np.concatenate([x.result() for x in xs]) for v, xs in pedidos[f].items()}
        except OSError:
            continue
        m = np.stack([leidas[v] for v in variables])
        salida += [(t, t, m[..., k]) for k, t in enumerate(ts) if np.isfinite(m[..., k]).any()]
    with _candado:
        _memoria[clave] = salida
    return salida


def descargar(modelo, variables, t0, t1, lat, lon, hilos):
    """Campo entre t0 y t1. En lo ya pasado, cada hora sale de la pasada más próxima o, si es antigua, del archivo."""
    caja = _caja(modelo, lat, lon)
    if caja[1] - caja[0] < 2 or caja[3] - caja[2] < 2:
        return None
    paso, ciclo = modelo.paso_h * HORA, modelo.ciclo_h * HORA
    epoca = datetime(2020, 1, 1)
    t = epoca + (t0 - epoca) // paso * paso
    pedidos, viejas = [], []
    while t < t1 + paso and t < _ahora() - ARCHIVO_DIAS * 24 * HORA:
        viejas.append(t)
        t += paso
    ultima, validos = _ultima(modelo) if t < t1 + paso else (None, ())
    while t < t1 + paso:
        pasada = min(epoca + (t - epoca) // ciclo * ciclo, ultima)
        if pasada < ultima or t in validos:
            pedidos.append((pasada, t))
        t += paso

    def uno(pedido):
        try:
            return _recorte(modelo, *pedido, variables, caja)
        except OSError:
            return None
    antiguos = _archivo(modelo, variables, viejas, caja, hilos) if viejas else []
    trozos = list(hilos.map(uno, pedidos))
    buenos = antiguos + [(p, t, m) for (p, t), m in zip(pedidos, trozos) if m is not None]
    if not buenos:
        return None
    tiempos = tuple(t for _, t, _ in buenos)
    if max((b - a for a, b in zip(tiempos, tiempos[1:])), default=HORA) > 6 * HORA:
        return None
    u, v = np.moveaxis(_rellenar(np.stack([m for *_, m in buenos])), 1, 0)
    return Campo(modelo.nombre, buenos[-1][0], tiempos, modelo.sur + np.arange(*caja[:2]) * modelo.malla,
                 modelo.oeste + np.arange(*caja[2:]) * modelo.malla, u, v)


# ---------- SOCIB ----------
WMOP = "SOCIB WMOP 2 km"
WMOP_RAIZ = "https://thredds.socib.es/thredds/dodsC/operational_models/oceanographical/hydrodynamics/wmop_surface/"
WMOP_EPOCA = datetime(1968, 5, 23)
WMOP_MARGEN = 2  # grados; más allá sigue SMOC


def _opendap(url, *pedidos):
    """Matrices de un servidor OPeNDAP. `pedidos`: (expresión, forma, tipo big-endian), en el orden del fichero:
    el servidor responde siempre en ese orden."""
    r = _sesion().get(f"{url}.dods?" + ",".join(p[0] for p in pedidos).replace("[", "%5B").replace("]", "%5D"),
                      timeout=30)
    r.raise_for_status()
    _, _, crudo = r.content.partition(b"\nData:\n")
    salida, pos = [], 0
    for expresion, forma, tipo in pedidos:
        n = int(np.prod(forma))
        # XDR repite la longitud dos veces delante de cada matriz.
        if crudo[pos:pos + 8] != n.to_bytes(4, "big") * 2:
            raise OSError(f"Respuesta inesperada de {url} para {expresion}")
        pos += 8
        salida.append(np.frombuffer(crudo, tipo, n, pos).reshape(forma))
        pos += -(-n * np.dtype(tipo).itemsize // 4) * 4  # y rellena hasta múltiplo de 4
    return salida


def _ejes(url, *nombres):
    """Vectores de reales de los que no se sabe el tamaño, en el orden del fichero."""
    r = _sesion().get(f"{url}.dods?{','.join(nombres)}", timeout=30)
    r.raise_for_status()
    crudo, ejes = r.content.partition(b"\nData:\n")[2], []
    while len(ejes) < len(nombres):
        n = int.from_bytes(crudo[:4], "big")
        if not n or len(crudo) < 8 + 8 * n:
            raise OSError(f"Respuesta inesperada de {url}")
        ejes.append(np.frombuffer(crudo, ">f8", n, 8).astype(float))
        crudo = crudo[8 + 8 * n:]
    return ejes


def _wmop_dia(dia, lat, lon, desde, hasta):
    """(tiempos, lats, lons, [hora, 2, lat, lon] en nudos) de la pasada de un día, entre dos de sus 25 pasos de 3 h."""
    pasos = hasta - desde
    clave = ("wmop", dia, np.floor(lat), np.floor(lon), desde, hasta)
    with _candado:
        if clave in _memoria:
            return _memoria[clave]
    url = f"{WMOP_RAIZ}{dia:%Y/%m}/roms_wmop_surface_{dia:%Y%m%d}.nc"
    s, lats, lons = _opendap(url, (f"ocean_time[{desde}:1:{hasta - 1}]", (pasos,), ">f8"),
                             ("lat_uv", (539,), ">f8"), ("lon_uv", (631,), ">f8"))

    def tramo(eje, valor):
        a = np.floor(valor) - WMOP_MARGEN
        dentro = np.flatnonzero((eje >= a) & (eje <= a + 2 * WMOP_MARGEN + 1))
        return (dentro[0], dentro[-1]) if len(dentro) > 1 else None
    lats, lons = lats.astype(float), lons.astype(float)
    i, j = tramo(lats, lat), tramo(lons, lon)
    if not i or not j:
        raise SinDatos(f"{WMOP} no cubre esta zona")
    forma = (pasos, i[1] - i[0] + 1, j[1] - j[0] + 1)
    corte = f"[{desde}:1:{hasta - 1}][{i[0]}:1:{i[1]}][{j[0]}:1:{j[1]}]"
    uv = np.stack(_opendap(url, *((f"{c}.{c}{corte}", forma, ">f4") for c in "uv")), 1).astype("float32") / KT
    valor = ([WMOP_EPOCA + timedelta(seconds=float(x)) for x in s], lats[i[0]:i[1] + 1], lons[j[0]:j[1] + 1], uv)
    with _candado:
        _memoria[clave] = valor
    return valor


def descargar_wmop(t0, t1, lat, lon, hilos):
    """Corriente de SOCIB. Cada día pasado sale de su propia pasada y, si falta, de la previsión de una o dos antes."""
    dia, un_dia = lambda t: datetime(t.year, t.month, t.day), timedelta(days=1)
    ultima, final = dia(min(_ahora(), t1)), None
    for _ in range(3):  # la de hoy sale a media mañana y algunos días no hay
        try:
            final = _wmop_dia(ultima, lat, lon, 0, 25)
            break
        except OSError:
            ultima -= un_dia
    if final is None:
        return None

    def pasado(d):
        for k in range(3):
            try:
                return _wmop_dia(d - k * un_dia, lat, lon, 8 * k, 8 * k + 8)
            except OSError:
                if k == 2:
                    raise
    dias = [dia(t0) + k * un_dia for k in range((ultima - dia(t0)).days)]
    partes = [*hilos.map(pasado, dias), final]
    tiempos = tuple(t for p in partes for t in p[0])
    if max(b - a for a, b in zip(tiempos, tiempos[1:])) > 6 * HORA:
        return None
    u, v = np.moveaxis(_rellenar(np.concatenate([p[3] for p in partes])), 1, 0)
    return Campo(WMOP, ultima, tiempos, final[1], final[2], u, v)


# ---------- Copernicus Marine ----------
COPERNICUS = "https://stac.marine.copernicus.eu/metadata/"
# La previsión empieza en noviembre de 2023; antes está su reanálisis, desde 1987. Trozos: «geo», pocos sitios y meses
# enteros; «time», el Mediterráneo entero cada 2 h (los del reanálisis por sitios son demasiado pequeños).
MEDSEA = "MEDSEA 4 km (Copernicus)"
MEDSEA_SERIES = (("MEDSEA_ANALYSISFORECAST_PHY_006_013", "cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m", "geoChunked"),
                 ("MEDSEA_MULTIYEAR_PHY_006_004", "cmems_mod_med_phy-cur_my_4.2km_PT1H-m", "timeChunked"))
MEDSEA_MARGEN = 2


def _una_vez(clave, leer, vale_s=3600):
    """Lo que devuelva `leer`, guardado un rato."""
    with _candado:
        guardado = _memoria.get(clave)
    if guardado and time.monotonic() - guardado[0] < vale_s:
        return guardado[1]
    valor = leer()
    with _candado:
        _memoria[clave] = time.monotonic(), valor
    return valor


def _json(url):
    r = _sesion().get(url, timeout=20)
    r.raise_for_status()
    return r.json()


def _versiones(producto, serie):
    """[(desde, hasta, día de la última pasada, {tipo de trozo: url})] de una serie, la versión más nueva primero."""
    ruta = f"{COPERNICUS}{producto}/"
    nombres = sorted({e["href"].split("/")[-2] for e in _json(ruta + "product.stac.json")["links"]
                      if e["rel"] == "item" and e["href"].split("/")[-2].rpartition("_")[0] == serie}, reverse=True)
    leer = lambda t: datetime.fromisoformat(t.replace("Z", "+00:00")).replace(tzinfo=None)
    salida = []
    for nombre in nombres:
        p = _json(f"{ruta}{nombre}/dataset.stac.json")
        d = p["properties"]
        if not d.get("admp_in_preparation"):
            hecho = leer(d.get("admp_updated") or d["end_datetime"])
            salida.append((leer(d["start_datetime"]), leer(d["end_datetime"]), datetime(hecho.year, hecho.month, hecho.day),
                           {k: a["href"] for k, a in p["assets"].items() if k.endswith("Chunked")}))
    return salida


def _zarr_trozo(url, forma, tipo):
    from numcodecs import Blosc
    r = _sesion().get(url, timeout=30)
    if r.status_code in (403, 404):  # un trozo entero en tierra no se guarda
        return None
    r.raise_for_status()
    return np.frombuffer(Blosc().decode(r.content), tipo).reshape(forma)


def _zarr_eje(url, meta, nombre):
    m = meta[f"{nombre}/.zarray"]
    n, trozo = m["shape"][0], m["chunks"][0]
    partes = [_zarr_trozo(f"{url}/{nombre}/{k}", -1, m["dtype"]) for k in range(-(-n // trozo))]
    if any(p is None for p in partes):
        raise OSError(f"Falta el eje {nombre} de {url}")
    return np.concatenate(partes)[:n].astype(float)


def _zarr_abrir(url):
    meta = _json(url + "/.zmetadata")["metadata"]
    if meta["time/.zattrs"]["units"] != "minutes since 1900-01-01" or meta["uo/.zattrs"]["units"] != "m s-1":
        raise OSError("Copernicus ha cambiado las unidades de MEDSEA")
    return meta["uo/.zarray"], *(_zarr_eje(url, meta, e) for e in ("time", "latitude", "longitude"))


def descargar_medsea(t0, t1, lat, lon, hilos, mas=0):
    """Corriente horaria de Copernicus en el Mediterráneo; None si no cubre el sitio o las horas."""
    for producto, serie, tipo in MEDSEA_SERIES:
        versiones = _una_vez(("copernicus", serie), lambda: _versiones(producto, serie))
        sirve = [v for v in versiones if v[0] <= t0 <= v[1]]
        if sirve:
            break
    else:
        return None
    _, _, dia, urls = sirve[0]
    m, minutos, lats, lons = _una_vez(("zarr", urls[tipo]), lambda: _zarr_abrir(urls[tipo]))
    minuto = lambda t: (t - datetime(1900, 1, 1)).total_seconds() / 60

    def tramo(eje, a, b):
        """Del último valor que no pasa de `a` al primero que llega a `b`."""
        return max(int(np.searchsorted(eje, a, "right")) - 1, 0), min(int(np.searchsorted(eje, b)) + 1, len(eje))
    tramos = [tramo(minutos, minuto(t0), minuto(t1)),
              *(tramo(eje, np.floor(x) - MEDSEA_MARGEN - mas, np.floor(x) + MEDSEA_MARGEN + mas + 1) for eje, x in ((lats, lat), (lons, lon)))]
    if any(b - a < 2 for a, b in tramos) or not (lats[0] <= lat <= lats[-1] and lons[0] <= lon <= lons[-1]):
        return None
    clave = "medsea", urls[tipo], dia, *tramos
    with _candado:
        if clave in _memoria:
            return _memoria[clave]
    z = np.full((tramos[0][1] - tramos[0][0], 2, *(b - a for a, b in tramos[1:])), np.nan, "float32")

    def poner(pedido):
        n, trozo = pedido
        leido = _zarr_trozo(f"{urls[tipo]}/{'uo' if n == 0 else 'vo'}/{'.'.join(map(str, trozo))}", m["chunks"], m["dtype"])
        if leido is None:
            return
        dentro, fuera = [], []
        for k, tam, (a, b) in zip(trozo, m["chunks"], tramos):
            ini, fin = max(k * tam, a), min((k + 1) * tam, b)
            dentro.append(slice(ini - k * tam, fin - k * tam))
            fuera.append(slice(ini - a, fin - a))
        z[fuera[0], n, fuera[1], fuera[2]] = leido[tuple(dentro)]
    import itertools
    trozos = itertools.product(*(range(a // tam, (b - 1) // tam + 1) for (a, b), tam in zip(tramos, m["chunks"])))
    list(hilos.map(poner, [(n, x) for x in trozos for n in (0, 1)]))
    z[np.abs(z) > 100] = np.nan
    horas = np.isfinite(z).any(axis=(1, 2, 3))
    tiempos = tuple(datetime(1900, 1, 1) + timedelta(minutes=float(x)) for x in minutos[slice(*tramos[0])][horas])
    if len(tiempos) < 2 or max(b - a for a, b in zip(tiempos, tiempos[1:])) > 6 * HORA:
        return None
    u, v = np.moveaxis(_rellenar(z[horas] / KT), 1, 0)
    campo = Campo(MEDSEA, min(dia, datetime(t1.year, t1.month, t1.day)), tiempos, lats[slice(*tramos[1])], lons[slice(*tramos[2])], u, v)
    with _candado:
        _memoria[clave] = campo
    return campo


def _ventana(caso):
    a, b = sorted((caso.t0, caso.instante(caso.ajustes.horizontes_h[-1])))
    return a, b


# De más fino a más largo: ese es el orden de preferencia (Taskbook: SOCIB en Baleares, Copernicus en mar abierto).
FUENTES = {"viento": {"arome": AROME, "arpege": ARPEGE, "ecmwf": ECMWF},
           "corriente": {"socib": None, "medsea": None, "smoc": SMOC, "ecmwf_mar": ECMWF}}
NOMBRES = {"socib": WMOP, "medsea": MEDSEA}  # las que no son un `Modelo`
# Para cuando el fino ya no llega.
LARGOS = {"viento": ("ecmwf", "arpege"), "corriente": ("smoc", "ecmwf_mar")}
OBSERVADO = "observado"  # medidas, no modelos: el radar corrige la corriente y las boyas contrastan el viento
# SOCIB WMOP exagera la corriente frente a las boyas a la deriva de 2018, 2023 y 2026: sin otra con que mezclarla, a la mitad. En la mezcla no hace falta.
FUERZA_SOCIB_SOLA = 0.5
PESOS = {"fiable": 2.0, "normal": 1.0, "dudosa": 0.5, "no_usar": 0.0}


def completar(caso):
    """(caso con los datos que faltaban, avisos). Lo que se haya puesto a mano se respeta."""
    return preparar(caso)[:2]


def puntos_ruta(caso):
    """[lat, lon] de salidas, destinos y cambios de rumbo de la travesía."""
    r = caso.travesia
    return np.array([*r.origen, *(p for d in r.destino for p in d), *(p for fila in (*r.giros, *r.otras) for g in fila for p in g or ()), *r.previa])


def _de_mas(caso):
    """Grados de más alrededor del centro para que el recuadro tape toda la travesía: fuera de él se usaría el valor del borde."""
    if not caso.travesia:
        return 0
    return max(int(np.ceil(np.abs(puntos_ruta(caso) - np.array(caso.centro)).max() - 2.5)), 0)


def bajar(caso):
    """{magnitud: {clave: Campo o None}} de lo que falte en el caso, y lo que midan el radar y las boyas si están cerca."""
    t0, t1 = _ventana(caso)
    mas = _de_mas(caso)
    ancho = lambda modelo: replace(modelo, margen=modelo.margen + mas) if mas else modelo
    faltan = [m for m in FUENTES if getattr(caso, m) is None]
    variables = {"viento": VIENTO, "corriente": CORRIENTE}
    # Dos niveles de hilos: uno por modelo y otro, común, por fichero.
    with ThreadPoolExecutor(8) as modelos, ThreadPoolExecutor(32) as hilos:
        en = lambda zona: all(a <= x <= b for x, (a, b) in zip(caso.centro, zona))
        con_boyas = bool(faltan) and en(BOYAS_ZONA)

        con_radar = "corriente" in faltan and en([(a - 0.5, b + 0.5) for a, b in RADAR_ZONA])

        con_contraste = "corriente" in faltan and any(en(zona) for _, *zona in RADARES_CONTRASTE.values())

        def propia(baja, desde):
            """Las horas previas solo sirven para contrastar: si faltan, se sigue sin ellas."""
            try:
                if campo := baja(desde, t1, *caso.centro, hilos):
                    return campo
            except OSError:
                pass
            return baja(t0, t1, *caso.centro, hilos) if desde < t0 else None

        def pedir(magnitud, clave, modelo):
            previas = CONTRASTE_H if con_boyas and magnitud == "viento" else 24 if (con_radar or con_boyas or con_contraste) and magnitud == "corriente" else 0
            desde = t0 - previas * HORA
            if modelo is None:
                return modelos.submit(propia, {"socib": descargar_wmop, "medsea": lambda *x: descargar_medsea(*x, mas)}[clave], desde)
            if modelo is ECMWF and magnitud == "viento":
                return modelos.submit(ecmwf, desde)
            return modelos.submit(descargar, ancho(modelo), variables[magnitud], desde, t1, *caso.centro, hilos)

        def ecmwf(desde):
            """Antes de 2024 no hay archivo de su previsión: sirve su reanálisis."""
            try:
                campo = descargar(ancho(ECMWF), VIENTO, desde, t1, *caso.centro, hilos)
            except OSError:
                campo = None
            return campo or (descargar(ancho(ERA5), VIENTO, desde, t1, *caso.centro, hilos)
                             if t1 < _ahora() - ARCHIVO_DIAS * 24 * HORA else None)
        pedidos = {m: {k: pedir(m, k, x) for k, x in FUENTES[m].items()} for m in faltan}

        observados = {}
        if con_radar:
            observados["radar"] = modelos.submit(descargar_radar, t0, t1)
        if con_boyas:
            observados["boyas"] = modelos.submit(descargar_boyas, t0, t1)
        if con_contraste:
            observados["contrastes"] = modelos.submit(descargar_contrastes, t0, t1, *caso.centro)

        def recoger(futuro):
            try:
                campo = futuro.result()
            except (OSError, SinDatos):
                return None
            # Un recuadro que solo roza el modelo no vale: el caso tiene que caer dentro.
            return campo if campo and campo.dentro(*caso.centro) else None
        campos = {m: {k: recoger(f) for k, f in p.items()} for m, p in pedidos.items()}
        for clave, futuro in observados.items():
            try:
                medido = futuro.result()
            except OSError:
                medido = None
            campos.setdefault(OBSERVADO, {})[clave] = medido
        return campos


COMBINAR = {"corriente": ("corriente",), "todo": ("viento", "corriente"), "nada": ()}  # qué magnitudes se combinan


def preparar(caso, combinar="corriente", experiencia=None, bajados=None):
    """(caso completo, avisos, campos bajados). `combinar`: una de COMBINAR. `experiencia`: {clave de fuente: una de PESOS}.
    `bajados`: lo que dio `bajar` para este caso, si ya se tiene."""
    if caso.viento is not None and caso.corriente is not None:
        return caso, [], {}
    experiencia = experiencia or {}
    if malas := {f"{k}: {v}" for k, v in experiencia.items()
                 if v not in PESOS or not any(k in f for f in (*FUENTES.values(), ("radar",)))}:
        raise ValueError(f"Valoración de fuentes no válida: {', '.join(sorted(malas))}")
    t0, t1 = _ventana(caso)
    peso = lambda k: PESOS[experiencia.get(k, "normal")]
    campos, avisos, cambios = bajar(caso) if bajados is None else bajados, [], {}
    radar = campos.get(OBSERVADO, {}).get("radar")
    for magnitud, todos in campos.items():
        if magnitud == OBSERVADO:
            continue
        if not any(peso(k) for k in todos):
            raise ValueError(f"Has descartado todas las fuentes de {magnitud}")
        valen = {k: c for k, c in todos.items() if c and peso(k)}
        # Manda la experiencia y, a igualdad, el orden de FUENTES.
        orden = sorted((k for k in valen if valen[k].cubre(t0)), key=lambda k: -peso(k))
        if not orden:
            raise SinDatos(f"No hay datos automáticos de {magnitud} para esa zona y esas fechas. Ponlos a mano o inténtalo otra vez")
        largos = [k for k in LARGOS[magnitud] if k in orden and valen[k].cubre(t1)]
        largo = largos[0] if largos else None

        def entero(k):
            """El modelo k, relevado por el largo donde o cuando no llega; None si aun así no cubre el caso."""
            c = valen[k]
            if k in LARGOS[magnitud] and c.cubre(t1) or not largo or k == largo:
                return c if c.cubre(t1) else None
            return Relevo(c, valen[largo])
        enteros = {k: c for k in orden if (c := entero(k))}
        if not enteros:
            raise SinDatos(f"Los datos automáticos de {magnitud} no cubren todo el caso: acorta los horizontes "
                           "o ponlos a mano")
        if magnitud == "corriente" and radar and peso("radar"):
            enteros = {k: ConRadar(c, radar, min(peso("radar"), 1.0)) for k, c in enteros.items()}
        cambios[magnitud] = next(iter(enteros.values()))
        if magnitud in COMBINAR[combinar] and len(enteros) > 1:
            # Con las boyas, la corriente de ECMWF no mejora la mezcla de las otras: solo entra si faltan o si el operador se fía.
            if len(enteros) > 2 and peso("ecmwf_mar") <= 1:
                enteros.pop("ecmwf_mar", None)
            cambios[magnitud] = Conjunto(tuple(enteros.values()), tuple(peso(k) for k in enteros))
        elif len(valen) == 1:
            clave, campo = next(iter(valen.items()))
            avisos.append(f"{magnitud.capitalize()} solo de {campo.nombre}: sin contraste disponible")
            # Si las demás las ha descartado el operador o la corrige el radar, se deja como viene.
            if clave == "socib" and cambios[magnitud] is campo and not any(c for k, c in todos.items() if k != clave):
                cambios[magnitud] = replace(campo, u=campo.u * FUERZA_SOCIB_SOLA, v=campo.v * FUERZA_SOCIB_SOLA)
                avisos.append("La corriente de SOCIB, sola, entra a la mitad de fuerza: frente a las boyas a la deriva exagera")
        elif magnitud == "corriente":
            avisos += _contrastar(*list(valen.values())[:2], caso)
    return replace(caso, **cambios), avisos, campos


def discrepancia(a, b, caso):
    """Diferencia media en nudos entre dos campos en la posición del caso; None si no coinciden en el tiempo."""
    t0, t1 = _ventana(caso)
    horas = [t0 + i * 3 * HORA for i in range(int((t1 - t0) / (3 * HORA)) + 1)]
    horas = [t for t in horas if a.cubre(t) and b.cubre(t)]
    if not horas:
        return None
    ua, ub = (np.array([np.ravel(c.en(t, *caso.centro)) for t in horas]) for c in (a, b))
    return float(np.hypot(*(ua - ub).T).mean())


def _contrastar(a, b, caso):
    diferencia = discrepancia(a, b, caso)
    if diferencia is None or diferencia <= caso.ajustes.error_corriente_kt:
        return []
    cifra = f"{diferencia:.1f}".replace(".", ",")
    return [f"{a.nombre} y {b.nombre} difieren {cifra} kt de media en la corriente: "
            "combinar fuentes, contrastar con una observación o aumentar el error de la corriente "
            "(para el área IAMSAR, el mínimo del error de deriva)"]


RADAR = "el radar HF de Ibiza (SOCIB)"
RADAR_RAIZ = "https://thredds.socib.es/thredds/dodsC/hf_radar/hf_radar_ibiza-scb_codarssproc001/L1/"
RADAR_ZONA = (38.32, 39.11), (0.50, 1.40)  # latitudes y longitudes de su malla


def _radar_mes(anyo, mes, desde, hasta):
    """(horas, lats, lons, z) del fichero de un mes. Se pide la malla entera: no dice dónde es el caso."""
    url = f"{RADAR_RAIZ}{anyo}/dep0001_hf-radar-ibiza_scb-codarssproc001_L1_{anyo}-{mes:02d}.nc"
    ejes = _ejes(url, "time", "LAT", "LON")
    horas = [datetime(1970, 1, 1) + timedelta(seconds=round(s / 3600) * 3600) for s in ejes[0]]
    k = [i for i, t in enumerate(horas) if desde <= t <= hasta]
    if not k:
        return [], ejes[1], ejes[2], None
    forma = (k[-1] - k[0] + 1, len(ejes[1]), len(ejes[2]))
    corte = f"[{k[0]}:1:{k[-1]}][0:1:{forma[1] - 1}][0:1:{forma[2] - 1}]"
    u, qu, v, qv = _opendap(url, *((f"{c}{corte}", forma, tipo) for c, tipo in
                                   (("U", ">f8"), ("QC_U", "i1"), ("V", ">f8"), ("QC_V", "i1"))))
    z = (u + 1j * v) / KT
    z[~(np.isin(qu, (1, 2)) & np.isin(qv, (1, 2)))] = np.nan  # solo lo que SOCIB da por bueno o casi
    orden = np.argsort(ejes[1])
    return horas[k[0]:k[-1] + 1], ejes[1][orden], ejes[2], z[:, orden]


def descargar_radar(t0, t1):
    """Radar desde las horas previas que necesita la proyección hasta t1 o lo último medido. None si no hay."""
    desde, partes = t0 - Radar.VENTANA_H * HORA, []
    hasta = min(t1, datetime.now(timezone.utc).replace(tzinfo=None))
    for anyo, mes in sorted({(t.year, t.month) for t in (desde, hasta)}):
        try:
            partes.append(_radar_mes(anyo, mes, desde, hasta))
        except OSError:  # el del mes nuevo tarda en aparecer
            continue
    partes = [p for p in partes if p[0]]
    if not partes:
        return None
    return Radar(RADAR, [t for p in partes for t in p[0]], *partes[-1][1:3], np.concatenate([p[3] for p in partes]))


BOYAS_CATALOGO = "https://thredds.socib.es/thredds/catalog/mooring/weather_station/"
BOYAS_RAIZ = "https://thredds.socib.es/thredds/dodsC/"
BOYAS_ZONA = (37.5, 42.9), (-1.5, 5.8)  # donde alguna queda a menos de unas 60 mn
BOYAS = {"canaldeibiza": "Canal de Ibiza", "bahiadepalma": "Bahía de Palma", "portocolom": "Porto Colom", "soller": "Sóller"}
CONTRASTE_H = 6  # horas de viento previas al caso con que se contrastan los modelos
RUGOSIDAD_M = 2e-4  # mar abierto
VIENTO_MAX_MS = 50  # más es un sensor roto


@dataclass(frozen=True)
class Boya:
    """Viento medido en un punto fijo, llevado a 10 m: {hora: este + i·norte} en nudos, hacia donde va."""
    nombre: str
    lat: float
    lon: float
    altura_m: float
    viento: dict
    corriente: dict = field(default_factory=dict)  # {hora: este + i·norte} en nudos, a 3 m de profundidad

    @property
    def ultima(self):
        return max(self.viento)

    def error(self, campo, desde=None, hasta=None, medido=None):
        """(diferencia mediana en nudos con un modelo de viento, horas comparadas); None si no coinciden."""
        medido = self.viento if medido is None else medido
        if not campo.dentro(self.lat, self.lon):
            return None
        horas = [t for t in medido if campo.cubre(t) and (not desde or t >= desde) and (not hasta or t <= hasta)]
        if not horas:
            return None
        d = [abs(complex(*(x[0] for x in campo.en(t, self.lat, self.lon))) - medido[t]) for t in horas]
        return float(np.median(d)), len(d)


def _boyas_ficheros(anyo, mes, catalogo=BOYAS_CATALOGO):
    """{boya: [url]} del mes. Los aparatos cambian: se buscan en el catálogo, una vez al día."""
    import re
    clave = "boyas", catalogo, anyo, mes, datetime.now(timezone.utc).date()
    with _candado:
        if clave in _memoria:
            return _memoria[clave]

    def leer(ruta):
        r = _sesion().get(catalogo + ruta, timeout=15)
        return r.text if r.status_code == 200 else ""
    aparatos = re.findall(r'href="(buoy_(\w+)-[\w-]+)/catalog\.xml"', leer("catalog.xml"))
    aparatos = [a for a in aparatos if a[1] in BOYAS]
    if not aparatos:
        raise OSError("El catálogo de boyas de SOCIB no responde")
    with ThreadPoolExecutor(8) as hilos:
        paginas = list(hilos.map(lambda a: leer(f"{a[0]}/L1/{anyo}/catalog.xml"), aparatos))
    valor = {}
    for (_, boya), pagina in zip(aparatos, paginas):
        valor.setdefault(boya, []).extend(re.findall(rf'urlPath="([^"]+_L1_{anyo}-{mes:02d}\.nc)"', pagina))
    with _candado:
        _memoria[clave] = valor
    return valor


def _boya_leer(url, desde, hasta):
    """(lat, lon, altura, {hora: viento a 10 m}) de un fichero, con la media de los 30 min a cada lado de la hora."""
    import re
    s = _ejes(url, "time")[0]
    dentro = np.flatnonzero((s >= _segundos(desde) - 1800) & (s <= _segundos(hasta) + 1800))
    if not len(dentro):
        return None
    a, b = dentro[0], dentro[-1]
    forma, corte = (b - a + 1,), f"[{a}:1:{b}]"
    direc, qd, vel, qv = _opendap(url, *((c + corte, forma, tipo) for c, tipo in
                                         (("WIN_DIR", ">f8"), ("QC_WIN_DIR", "i1"), ("WIN_SPE", ">f8"), ("QC_WIN_SPE", "i1"))))
    r = _sesion().get(url + ".das", timeout=30)
    r.raise_for_status()
    atributo = lambda n: float(re.search(rf"geospatial_{n}_min (\S+);", r.text)[1])
    altura = atributo("vertical")
    vale = np.isin(qd, (1, 2)) & np.isin(qv, (1, 2)) & np.isfinite(direc) & np.isfinite(vel)
    if np.any(vel[vale] > VIENTO_MAX_MS):  # pasó en la Bahía de Palma en 2024, y SOCIB lo daba por bueno
        return None
    a_10m = np.log(10 / RUGOSIDAD_M) / np.log(max(altura, 0.5) / RUGOSIDAD_M)
    z = vel * a_10m / KT * np.exp(1j * np.radians(270 - direc))  # viene de `direc`: va hacia el contrario
    hora = np.round(s[a:b + 1] / 3600).astype(int)
    viento = {datetime(1970, 1, 1) + timedelta(hours=int(h)): complex(z[vale & (hora == h)].mean()) for h in np.unique(hora[vale])}
    return atributo("lat"), atributo("lon"), altura, viento


def _segundos(t):
    return (t - datetime(1970, 1, 1)).total_seconds()


def descargar_boyas(t0, t1):
    """Todas las boyas fijas de SOCIB y de Puertos del Estado, no la próxima al caso. Si falla una casa, quedan las de la otra."""
    with ThreadPoolExecutor(2) as hilos:
        pedidas = [hilos.submit(f, t0, t1) for f in (_boyas_socib, _boyas_puertos)]
    fallos = [f.exception() for f in pedidas]
    if all(fallos):
        raise fallos[0]
    return [b for f, fallo in zip(pedidas, fallos) if not fallo for b in f.result()]


# Observaciones de Copernicus Marine: un fichero por aparato y día durante un mes, y después uno por mes. Se leen sin usuario.
INSITU = "https://s3.waw3-1.cloudferro.com/mdl-native-03/native/"
INSITU_BOYAS = INSITU + "INSITU_MED_PHYBGCWAV_DISCRETE_MYNRT_013_035/cmems_obs-ins_med_phybgcwav_mynrt_na_irr_202311/"
INSITU_RADAR = INSITU + "INSITU_GLO_PHY_UV_DISCRETE_NRT_013_048/cmems_obs-ins_glo_phy-cur_nrt_radar-total_irr_202211/"
INSITU_DIAS = 28
# Las estaciones de tierra no están: miden menos viento del que hay en el mar (ver validacion/README.md).
BOYAS_PUERTOS = {"6100197": "Mahón", "6100430": "Dragonera", "6100280": "Tarragona", "6100281": "Valencia",
                 "6100196": "Cabo Begur", "6100417": "Cabo de Palos", "VillajoyosaBuoy": "Villajoyosa"}
_netcdf = threading.Lock()  # la biblioteca de netCDF no admite dos lecturas a la vez


def _insitu(url, leer, que="insitu"):
    """Lo que saque `leer` del fichero, guardado como `que`; None si no existe. Los de días pasados se guardan más rato que el de hoy."""
    def bajar_y_leer():
        r = _sesion().get(url, timeout=30)
        if r.status_code in (403, 404):
            return None
        r.raise_for_status()
        from netCDF4 import Dataset
        # Por un fichero de verdad: leído de la memoria, HDF5 llena el registro de avisos al no encontrar su nombre en el disco.
        with tempfile.TemporaryDirectory(prefix="garbi-") as carpeta:
            f = Path(carpeta, "insitu.nc")
            f.write_bytes(r.content)
            with _netcdf, Dataset(f) as d:
                return leer(d)
    return _una_vez((que, url), bajar_y_leer, 600)


def _insitu_horas(d):
    if not d["TIME"].units.startswith("days since 1950-01-01"):
        raise OSError("Copernicus ha cambiado las unidades de sus observaciones")
    return [datetime(1950, 1, 1) + timedelta(hours=round(float(x) * 24)) for x in d["TIME"][:]]


def _boya_puertos_leer(d):
    """(lat, lon, altura, {hora: viento a 10 m}, {hora: corriente}) de un fichero."""
    horas, niveles, salida, altura = _insitu_horas(d), np.asarray(d["DEPH"][:]).ravel(), [], 3.0
    for fuerza, rumbo_, hacia in (("WSPD", "WDIR", 180), ("HCSP", "HCDT", 0)):
        if fuerza not in d.variables or rumbo_ not in d.variables:
            salida.append({})
            continue
        v, r = (np.ma.filled(d[k][:].astype(float), np.nan) for k in (fuerza, rumbo_))
        for k, x in ((fuerza, v), (rumbo_, r)):
            x[~np.isin(np.ma.filled(d[k + "_QC"][:], 9), (1, 2))] = np.nan
        v[v > (VIENTO_MAX_MS if hacia else 5)] = np.nan
        nivel = int(np.isfinite(v * r).sum(0).argmax())
        factor = 1.0
        if hacia:
            altura = max(-float(niveles[nivel]), 0.5)
            factor = np.log(10 / RUGOSIDAD_M) / np.log(altura / RUGOSIDAD_M)
        z = v[:, nivel] * factor / KT * np.exp(1j * np.radians(90 - r[:, nivel] - hacia))
        salida.append({t: complex(x) for t, x in zip(horas, z) if np.isfinite(x)})
    lat, lon = (float(np.ravel(d[k][:])[0]) for k in ("LATITUDE", "LONGITUDE"))
    return lat, lon, altura, *salida


def _boyas_puertos(t0, t1):
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    desde, hasta = t0 - CONTRASTE_H * HORA, min(t1, ahora)
    dias = [desde.date() + timedelta(days=i) for i in range((hasta.date() - desde.date()).days + 1)]
    reciente = (ahora - desde).days <= INSITU_DIAS
    partes = sorted({f"latest/{x:%Y%m%d}/|{x:%Y%m%d}" if reciente else f"monthly/MO/{x:%Y%m}/|{x:%Y%m}" for x in dias})
    pedidos = [(b, *p.split("|")) for b in BOYAS_PUERTOS for p in partes]
    with ThreadPoolExecutor(12) as hilos:
        leidas = list(hilos.map(lambda p: _insitu(f"{INSITU_BOYAS}{p[1]}IR_TS_MO_{p[0]}_{p[2]}.nc", _boya_puertos_leer), pedidos))
    juntas = {}
    for (b, *_), x in zip(pedidos, leidas):
        if x:
            antes = juntas.get(b, (0, 0, 0, {}, {}))
            juntas[b] = (*x[:3], *({t: z for t, z in {**antes[k], **x[k]}.items() if desde <= t <= hasta} for k in (3, 4)))
    return [Boya(BOYAS_PUERTOS[b], *x) for b, x in juntas.items() if x[3] or x[4]]


# Radares que solo contrastan: miden bien el momento, pero proyectarlos falla más que los modelos (ver validacion/README.md).
RADARES_CONTRASTE = {"DeltaEbro": ("Radar HF del Delta del Ebro", (39.59, 41.24), (0.06, 2.08)),
                     "ICATMAR": ("Radar HF de Cataluña", (40.5, 43.5), (1.0, 4.3))}


@dataclass(frozen=True)
class Contraste:
    """Corriente medida por un radar: {hora: malla de este + i·norte, en nudos}. No entra en el cálculo."""
    nombre: str
    lats: np.ndarray
    lons: np.ndarray
    medido: dict

    def serie(self, lat, lon):
        """{hora: corriente} en la celda del caso; vacía si no la mide."""
        if not Campo.dentro(self, lat, lon):
            return {}
        i, j = np.abs(self.lats - lat).argmin(), np.abs(self.lons - lon).argmin()
        return {t: complex(z[i, j]) for t, z in self.medido.items() if np.isfinite(z[i, j])}


def _radar_leer(d):
    u, v = (np.ma.filled(d[k][:, 0].astype(float), np.nan) for k in ("EWCT", "NSCT"))
    z = (u + 1j * v) / KT
    z[~np.isin(np.ma.filled(d["QCflag"][:, 0], 9), (1, 2)) | (np.abs(z) > 10)] = np.nan
    return np.asarray(d["LATITUDE"][:], float), np.asarray(d["LONGITUDE"][:], float), dict(zip(_insitu_horas(d), z.astype("complex64")))


def descargar_contrastes(t0, t1, lat, lon):
    """Lo que miden en las últimas 24 h antes del caso y durante él los radares que lo tienen dentro. Solo casos del último mes."""
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    desde, hasta = t0 - 24 * HORA, min(t1, ahora)
    if (ahora - desde).days > INSITU_DIAS:
        return []
    dias, salida = [desde + timedelta(days=i) for i in range((hasta.date() - desde.date()).days + 1)], []
    for clave, (nombre, *zona) in RADARES_CONTRASTE.items():
        if not all(a <= x <= b for x, (a, b) in zip((lat, lon), zona)):
            continue
        with ThreadPoolExecutor(4) as hilos:
            partes = [p for p in hilos.map(lambda d: _insitu(f"{INSITU_RADAR}latest/{d:%Y%m%d}/GL_TV_HF_HFR-{clave}-Total_{d:%Y%m%d}.nc",
                                                             _radar_leer), dias) if p]
        medido = {t: z for p in partes for t, z in p[2].items() if desde <= t <= hasta}
        if medido:
            salida.append(Contraste(nombre, *partes[-1][:2], medido))
    return salida


def _boyas_socib(t0, t1):
    desde, hasta = t0 - CONTRASTE_H * HORA, min(t1, datetime.now(timezone.utc).replace(tzinfo=None))
    ficheros = [(boya, u) for anyo, mes in sorted({(t.year, t.month) for t in (desde, hasta)})
                for boya, urls in _boyas_ficheros(anyo, mes).items() for u in urls]

    def uno(f):
        try:
            return _boya_leer(BOYAS_RAIZ + f[1], desde, hasta)
        except (OSError, TypeError):  # sin red o sin posición en el fichero
            return None
    with ThreadPoolExecutor(8) as hilos:
        leidas = list(hilos.map(uno, ficheros))
    juntas = {}
    for (boya, _), x in zip(ficheros, leidas):
        if x and x[3]:
            juntas[boya] = (*x[:3], {**juntas.get(boya, (0, 0, 0, {}))[3], **x[3]})
    return [Boya(BOYAS[k], *x) for k, x in juntas.items()]
