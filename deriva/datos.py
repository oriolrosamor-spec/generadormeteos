"""Viento y corriente automáticos: SOCIB y el archivo público de Open-Meteo (CC BY 4.0).

Se pide siempre un recuadro de grados enteros alrededor de la zona, nunca la posición
del caso. El archivo guarda más o menos la última semana.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

import numpy as np

from .geo import KT

RAIZ = "https://openmeteo.s3.amazonaws.com/data_spatial/"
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


AROME = Modelo("meteofrance_arome_france0025", "AROME 2,5 km (Météo-France)", 37.5, -12, 0.025, 717, 1121, 3, 1, 2)
ECMWF = Modelo("ecmwf_ifs025", "ECMWF IFS 0,25°", -90, -180, 0.25, 721, 1440, 6, 3, 4)
SMOC = Modelo("meteofrance_currents", "Copernicus/Mercator SMOC 1/12°", -80, -180, 1 / 12, 2041, 4320, 24, 1, 4)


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


def descargar(modelo, variables, t0, t1, lat, lon, hilos):
    """Campo entre t0 y t1. En lo ya pasado, cada hora sale de la pasada más próxima."""
    caja = _caja(modelo, lat, lon)
    if caja[1] - caja[0] < 2 or caja[3] - caja[2] < 2:
        return None
    ultima, validos = _ultima(modelo)
    paso, ciclo = modelo.paso_h * HORA, modelo.ciclo_h * HORA
    epoca = datetime(2020, 1, 1)
    t = epoca + (t0 - epoca) // paso * paso
    pedidos = []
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
    trozos = list(hilos.map(uno, pedidos))
    buenos = [(p, t, m) for (p, t), m in zip(pedidos, trozos) if m is not None]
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
    """Matrices de un servidor OPeNDAP. `pedidos`: (expresión, forma, tipo big-endian)."""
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
        pos += n * np.dtype(tipo).itemsize
    return salida


def _wmop_dia(dia, lat, lon, pasos):
    """(tiempos, lats, lons, [hora, 2, lat, lon] en nudos) de la pasada de un día."""
    clave = ("wmop", dia, np.floor(lat), np.floor(lon), pasos)
    with _candado:
        if clave in _memoria:
            return _memoria[clave]
    url = f"{WMOP_RAIZ}{dia:%Y/%m}/roms_wmop_surface_{dia:%Y%m%d}.nc"
    s, lats, lons = _opendap(url, (f"ocean_time[0:1:{pasos - 1}]", (pasos,), ">f8"),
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
    corte = f"[0:1:{pasos - 1}][{i[0]}:1:{i[1]}][{j[0]}:1:{j[1]}]"
    uv = np.stack(_opendap(url, *((f"{c}.{c}{corte}", forma, ">f4") for c in "uv")), 1).astype("float32") / KT
    valor = ([WMOP_EPOCA + timedelta(seconds=float(x)) for x in s], lats[i[0]:i[1] + 1], lons[j[0]:j[1] + 1], uv)
    with _candado:
        _memoria[clave] = valor
    return valor


def descargar_wmop(t0, t1, lat, lon, hilos):
    """Corriente de SOCIB. Cada día pasado sale de su propia pasada; lo demás, de la última."""
    dia = lambda t: datetime(t.year, t.month, t.day)
    ultima, final = dia(datetime.now(timezone.utc).replace(tzinfo=None)), None
    for _ in range(2):  # la de hoy sale a media mañana
        try:
            final = _wmop_dia(ultima, lat, lon, 25)
            break
        except OSError:
            ultima -= timedelta(days=1)
    if final is None:
        return None
    dias = [dia(t0) + timedelta(days=k) for k in range((ultima - dia(t0)).days)]
    partes = [*hilos.map(lambda d: _wmop_dia(d, lat, lon, 8), dias), final]
    tiempos = tuple(t for p in partes for t in p[0])
    if max(b - a for a, b in zip(tiempos, tiempos[1:])) > 6 * HORA:
        return None
    u, v = np.moveaxis(_rellenar(np.concatenate([p[3] for p in partes])), 1, 0)
    return Campo(WMOP, ultima, tiempos, final[1], final[2], u, v)


def _ventana(caso):
    a, b = sorted((caso.t0, caso.instante(caso.ajustes.horizontes_h[-1])))
    return a, b


def completar(caso):
    """(caso con los datos que faltaban, avisos). Lo que se haya puesto a mano se respeta."""
    if caso.viento is not None and caso.corriente is not None:
        return caso, []
    t0, t1 = _ventana(caso)
    if t0 < datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=6):
        raise SinDatos("Los datos automáticos solo llegan a los últimos 6 días: pon viento y corriente a mano")
    pedidos = {}
    # Dos niveles de hilos: uno por modelo y otro, común, por fichero.
    with ThreadPoolExecutor(5) as modelos, ThreadPoolExecutor(32) as hilos:
        def pedir(modelo, variables):
            return modelos.submit(descargar, modelo, variables, t0, t1, caso.lat, caso.lon, hilos)
        if caso.viento is None:
            pedidos["arome"], pedidos["ecmwf"] = pedir(AROME, VIENTO), pedir(ECMWF, VIENTO)
        if caso.corriente is None:
            pedidos["socib"] = modelos.submit(descargar_wmop, t0, t1, caso.lat, caso.lon, hilos)
            pedidos["smoc"], pedidos["ecmwf_mar"] = pedir(SMOC, CORRIENTE), pedir(ECMWF, CORRIENTE)
        campos = {}
        for nombre, futuro in pedidos.items():
            try:
                campo = futuro.result()
            except (OSError, SinDatos):
                campo = None
            # Un recuadro que solo roza el modelo no vale: el caso tiene que caer dentro.
            campos[nombre] = campo if campo and campo.dentro(caso.lat, caso.lon) else None

    avisos, cambios = [], {}
    if caso.viento is None:
        fino, largo = campos["arome"], campos["ecmwf"]
        if fino and largo and fino.cubre(t0):
            cambios["viento"] = Relevo(fino, largo)
        elif largo or fino:
            cambios["viento"] = largo or fino
            avisos.append(f"Viento solo de {(largo or fino).nombre}: el otro modelo no está disponible aquí")
    if caso.corriente is None:
        socib, largo = campos["socib"], campos["smoc"] or campos["ecmwf_mar"]
        # SOCIB en Baleares; donde o cuando no llega, SMOC.
        cambios["corriente"] = Relevo(socib, largo) if socib and largo and socib.cubre(t0) else largo or socib
        disponibles = [c for c in (socib, campos["smoc"], campos["ecmwf_mar"]) if c]
        if len(disponibles) > 1:
            avisos += _contrastar(*disponibles[:2], caso)
        elif disponibles:
            avisos.append(f"Corriente solo de {disponibles[0].nombre}: no se ha podido contrastar")
    for nombre in [n for n in ("viento", "corriente") if getattr(caso, n) is None]:
        campo = cambios.get(nombre)
        if not campo:
            raise SinDatos(f"No se han podido bajar los datos de {nombre}. Ponlos a mano o inténtalo otra vez")
        if not (campo.cubre(t0) and campo.cubre(t1)):
            raise SinDatos(f"Los datos automáticos de {nombre} no cubren todo el caso: acorta los horizontes "
                           "o ponlos a mano")
    return replace(caso, **cambios), avisos


def _contrastar(a, b, caso):
    t0, t1 = _ventana(caso)
    horas = [t0 + i * 3 * HORA for i in range(int((t1 - t0) / (3 * HORA)) + 1)]
    horas = [t for t in horas if a.cubre(t) and b.cubre(t)]
    if not horas:
        return []
    ua, ub = (np.array([np.ravel(c.en(t, caso.lat, caso.lon)) for t in horas]) for c in (a, b))
    diferencia = float(np.hypot(*(ua - ub).T).mean())
    if diferencia <= caso.ajustes.error_corriente_kt:
        return []
    cifra = f"{diferencia:.1f}".replace(".", ",")
    return [f"{a.nombre} y {b.nombre} difieren {cifra} kt de media en la corriente: "
            "contrastar con una observación o subir el error de la corriente"]
