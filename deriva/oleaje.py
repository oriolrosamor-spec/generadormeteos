"""Altura significante de la ola para el ancho de barrido: SAPO en Baleares (de SOCIB o, si falla, la copia de Puertos del Estado),
Copernicus en el resto del Mediterráneo y MFWAM en lo demás.

El Manual SAR II (tabla 4-4) corrige el barrido por viento u ola, lo peor de los dos.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

import numpy as np
import requests

from . import datos
from .geo import KT
from .unidades import distancia

SAPO = "SOCIB SAPO 1,5 km"
SAPO_RAIZ = "https://thredds.socib.es/thredds/dodsC/operational_models/oceanographical/wave/sapo_ib/"
SAPO_EPOCA = datetime(1950, 1, 1)
SAPO_LATS = np.linspace(38.472218, 40.222218, 127)
SAPO_LONS = np.linspace(0.4722222, 4.5555553, 295)
SAPO_HORAS = 85  # cada fichero: de 12 h antes de la pasada a 72 h después
# El mismo modelo en otro servidor, dato por dato (validacion/o5_otras_olas.py), pero sin las 12 h anteriores a la pasada.
SAPO_COPIA = "SAPO 1,5 km, copia de Puertos del Estado"
SAPO_COPIA_RAIZ = "https://opendap.puertos.es/thredds/dodsC/wave_regional_bal/"
MEDSEA = "Ola MEDSEA 4 km (Copernicus)"
MEDSEA_SERIE = "MEDSEA_ANALYSISFORECAST_WAV_006_017", "cmems_mod_med_wav_anfc_4.2km_PT1H-i"
MEDSEA_EPOCA = datetime(1970, 1, 1)
MFWAM = datos.Modelo("meteofrance_wave", "MFWAM 1/12° (Météo-France)", -80, -180, 1 / 12, 2041, 4320, 12, 3, 2, 360)
BOYAS_CATALOGO = "https://thredds.socib.es/thredds/catalog/mooring/waves_recorder/"
BOYA_MN = 30     # más lejos, la ola ya puede ser otra
BOYA_HORAS = 3


@dataclass(frozen=True)
class Medida:
    """Lo último que ha medido una boya cercana, y lo que daba el modelo allí a esa hora."""
    boya: str
    hora: datetime
    altura_m: float
    distancia_mn: float
    modelo_m: float | None


@dataclass(frozen=True)
class Oleaje:
    campo: datos.Campo       # u lleva la altura en metros
    lat: float
    lon: float
    medida: Medida | None = None

    @property
    def nombre(self):
        return self.campo.nombre

    def en(self, t, lat=None, lon=None):
        """Altura en metros; None fuera de lo que cubre el modelo."""
        lat, lon = (self.lat, self.lon) if lat is None else (lat, lon)
        if not self.campo.cubre(t) or not self.campo.dentro(lat, lon):
            return None
        return float(self.campo.en(t, lat, lon)[0][0])

    def media(self, t0, t1):
        """Media de t0 a t1 en la zona; None si el modelo no cubre todo el rato."""
        n = max(int((t1 - t0) / timedelta(minutes=30)), 1)
        alturas = [self.en(t0 + (t1 - t0) * k / n) for k in range(n + 1)]
        return None if None in alturas else float(np.mean(alturas))


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _sapo(t0, t1, lat, lon):
    """Olas de la última pasada que cubre de t0 a t1; None si no hay."""
    if not (SAPO_LATS[0] <= lat <= SAPO_LATS[-1] and SAPO_LONS[0] <= lon <= SAPO_LONS[-1]):
        return None
    medio_dia = timedelta(hours=12)
    ultima = datetime(2020, 1, 1) + (min(_ahora(), t0 + medio_dia) - datetime(2020, 1, 1)) // medio_dia * medio_dia
    for copia in (False, True):
        for k in range(5):  # la última tarda en salir y a veces falta alguna
            pasada = ultima - k * medio_dia
            if pasada + timedelta(hours=72) < t1:
                break
            try:
                return _sapo_leer(pasada, t0, t1, lat, lon, copia)
            except (requests.ConnectionError, requests.Timeout):
                break  # el servidor no responde: al otro, sin esperar por cada pasada
            except OSError:
                continue
    return None


def _sapo_url(pasada, copia=False):
    if copia:
        a, b = pasada + datos.HORA, pasada + timedelta(hours=72)
        return f"{SAPO_COPIA_RAIZ}{pasada:%Y/%m}/HW-{a:%Y%m%d%H}-{b:%Y%m%d%H}-B{pasada:%Y%m%d%H}-FC.nc"
    return f"{SAPO_RAIZ}{pasada:%Y/%m}/sapo_ib_swan_{pasada:%Y%m%d%H}0000.nc"


def _sapo_leer(pasada, t0, t1, lat, lon, copia=False):
    url, nombre, horas = _sapo_url(pasada, copia), *((SAPO_COPIA, 72) if copia else (SAPO, SAPO_HORAS))
    variable = "VHM0" if copia else "significant_wave_height"
    # Recuadro de grados enteros: no dice dónde es el caso.
    i, j = (np.flatnonzero((eje >= np.floor(x) - 1) & (eje <= np.floor(x) + 2))[[0, -1]] for eje, x in ((SAPO_LATS, lat), (SAPO_LONS, lon)))
    clave = "sapo", copia, pasada, t0, t1, *i, *j
    with datos._candado:
        if clave in datos._memoria:
            return datos._memoria[clave]
    s, = datos._opendap(url, (f"time[0:1:{horas - 1}]", (horas,), ">i4"))
    tiempos = [SAPO_EPOCA + timedelta(hours=int(x)) for x in s]
    dentro = [k for k, t in enumerate(tiempos) if t0 - datos.HORA < t < t1 + datos.HORA]
    if not dentro or tiempos[dentro[0]] > t0 or tiempos[dentro[-1]] < t1:
        raise OSError(f"{nombre} no cubre esas horas")
    a, b = dentro[0], dentro[-1]
    forma = b - a + 1, i[1] - i[0] + 1, j[1] - j[0] + 1
    corte = f"[{a}:1:{b}][{i[0]}:1:{i[1]}][{j[0]}:1:{j[1]}]"
    z, = datos._opendap(url, (f"{variable}.{variable}{corte}", forma, ">i4"))
    altura = _sin_tierra(np.where(z < 0, np.nan, z / 100))
    campo = datos.Campo(nombre, pasada, tuple(tiempos[a:b + 1]), SAPO_LATS[i[0]:i[1] + 1], SAPO_LONS[j[0]:j[1] + 1], altura, np.zeros(forma))
    with datos._candado:
        datos._memoria[clave] = campo
    return campo


def _sin_tierra(altura):
    try:
        return datos._rellenar(altura[:, None])[:, 0]
    except datos.SinDatos as e:
        raise OSError(str(e)) from None


def _medsea_abrir(url):
    meta = datos._json(url + "/.zmetadata")["metadata"]
    m, atributos = meta["VHM0/.zarray"], meta["VHM0/.zattrs"]
    if meta["time/.zattrs"]["units"] != "seconds since 1970-01-01" or atributos["units"] != "m" or atributos.get("add_offset"):
        raise OSError("Copernicus ha cambiado las unidades de la ola")
    return m, atributos["scale_factor"], *(datos._zarr_eje(url, meta, e) for e in ("time", "latitude", "longitude"))


def _medsea(t0, t1, lat, lon):
    """Ola horaria de Copernicus en el Mediterráneo; None si no cubre el sitio o las horas."""
    versiones = datos._una_vez(("copernicus", MEDSEA_SERIE[1]), lambda: datos._versiones(*MEDSEA_SERIE))
    version = next((v for v in versiones if v[0] <= t0 and t1 <= v[1]), None)
    if not version:
        return None
    dia, url = version[2], version[3]["timeChunked"]  # trozos de 2 h con el Mediterráneo entero: no dice dónde es el caso
    m, escala, s, lats, lons = datos._una_vez(("zarr", url), lambda: _medsea_abrir(url))
    a, b = np.searchsorted(s, (t0 - MEDSEA_EPOCA).total_seconds(), "right") - 1, np.searchsorted(s, (t1 - MEDSEA_EPOCA).total_seconds()) + 1
    if a < 0 or b > len(s) or not (lats[0] <= lat <= lats[-1] and lons[0] <= lon <= lons[-1]):
        return None
    i, j = (np.flatnonzero((eje >= np.floor(x) - 1) & (eje <= np.floor(x) + 2)) for eje, x in ((lats, lat), (lons, lon)))
    trozo = m["chunks"][0]

    def leer(k):
        def bajar_trozo():
            z = datos._zarr_trozo(f"{url}/VHM0/{k}.0.0", m["chunks"], m["dtype"])
            if z is None:
                raise OSError(f"{MEDSEA}: faltan horas")
            z = z[:, i[0]:i[-1] + 1, j[0]:j[-1] + 1]
            return np.where(z < 0, np.nan, z * escala)
        return datos._una_vez(("ola", url, dia, k, i[0], j[0]), bajar_trozo)
    with ThreadPoolExecutor(8) as hilos:
        z = np.concatenate(list(hilos.map(leer, range(a // trozo, (b - 1) // trozo + 1))))
    z = z[a % trozo:][:b - a]
    tiempos = tuple(MEDSEA_EPOCA + timedelta(seconds=float(x)) for x in s[a:b])
    return datos.Campo(MEDSEA, min(dia, datetime(t1.year, t1.month, t1.day)), tiempos, lats[i], lons[j], _sin_tierra(z), np.zeros(z.shape))


def _mfwam(t0, t1, lat, lon, mas=0):
    with ThreadPoolExecutor(8) as hilos:
        c = datos.descargar(replace(MFWAM, margen=MFWAM.margen + mas), ("wave_height",) * 2, t0, t1, lat, lon, hilos)
    if not c or not c.dentro(lat, lon) or not (c.cubre(t0) and c.cubre(t1)):
        return None
    return datos.Campo(c.nombre, c.pasada, c.tiempos, c.lats, c.lons, c.u * KT, c.v * 0)  # `descargar` lo pasa todo a nudos


def _boyas(ahora):
    """Lo último de cada boya, como mucho de hace 10 minutos."""
    clave = "olas", int(ahora.timestamp() // 600)
    with datos._candado:
        if clave in datos._memoria:
            return datos._memoria[clave]
    valor = _boyas_leer(ahora)
    with datos._candado:
        datos._memoria[clave] = valor
    return valor


def _boyas_leer(hasta):
    """[(nombre, lat, lon, hora, altura)] con lo último de cada boya. Se piden todas: no dice dónde es el caso."""
    ficheros = datos._boyas_ficheros(hasta.year, hasta.month, BOYAS_CATALOGO)

    def uno(boya, ruta):
        import re
        url = datos.BOYAS_RAIZ + ruta
        try:
            s = datos._ejes(url, "time")[0]
            dentro = np.flatnonzero((s > datos._segundos(hasta) - BOYA_HORAS * 3600) & (s <= datos._segundos(hasta)))
            if not len(dentro):
                return None
            a, b = dentro[0], dentro[-1]
            altura, qc = datos._opendap(url, *((f"{c}[{a}:1:{b}]", (b - a + 1,), tipo) for c, tipo in (("WAV_HEI_SIG", ">f8"), ("QC_WAV_HEI_SIG", "i1"))))
            vale = np.flatnonzero(np.isin(qc, (1, 2)) & np.isfinite(altura))
            if not len(vale):
                return None
            r = datos._sesion().get(url + ".das", timeout=15)
            r.raise_for_status()
            lat, lon = (float(re.search(rf"geospatial_{n}_min (\S+);", r.text)[1]) for n in ("lat", "lon"))
            return datos.BOYAS[boya], lat, lon, datetime(1970, 1, 1) + timedelta(seconds=round(float(s[a + vale[-1]]))), float(altura[vale[-1]])
        except (OSError, TypeError):
            return None
    with ThreadPoolExecutor(4) as hilos:
        return [x for x in hilos.map(lambda f: uno(*f), [(b, u) for b, us in ficheros.items() for u in us]) if x]


def _cercana(boyas, campo, lat, lon):
    cerca = sorted((distancia([(lat, lon), b[1:3]]), b) for b in boyas)
    if not cerca or cerca[0][0] > BOYA_MN:
        return None
    lejos, (nombre, la, lo, hora, altura) = cerca[0]
    return Medida(nombre, hora, altura, lejos, Oleaje(campo, la, lo).en(hora))


BOYAS_ZONA = (38.0, 40.8), (-0.5, 4.6)  # donde alguna de SOCIB queda a menos de unas 60 mn


def bajar(t0, t1, lat, lon):
    """Oleaje de t0 a t1 en la zona; None si ningún modelo llega."""
    ahora = _ahora()
    cerca = all(a <= x <= b for x, (a, b) in zip((lat, lon), BOYAS_ZONA)) and t0 - timedelta(hours=12) <= ahora <= t1 + timedelta(hours=12)
    # Desde un poco antes de ahora, para comparar con lo que miden las boyas.
    desde = min(t0, ahora - timedelta(hours=BOYA_HORAS)) if cerca else t0
    with ThreadPoolExecutor(1) as hilo:
        boyas = hilo.submit(_boyas, ahora) if cerca else None
        campo = None
        for modelo in (_sapo, _medsea, _mfwam):
            try:
                campo = modelo(desde, t1, lat, lon)
            except (OSError, datos.SinDatos, KeyError):
                pass
            if campo:
                break
        if not campo:
            return None
        try:
            medida = _cercana(boyas.result(), campo, lat, lon) if boyas else None
        except OSError:
            medida = None
    return Oleaje(campo, lat, lon, medida)


class Automatico:
    """Baja el oleaje de las horas que pida cada unidad, por tramos de 3 h para que casi todas compartan descarga."""

    def __init__(self, lat, lon):
        self.lat, self.lon, self.tramos = lat, lon, {}

    def __call__(self, t0, t1):
        epoca, tres = datetime(2020, 1, 1), timedelta(hours=3)
        tramo = epoca + (t0 - epoca) // tres * tres, epoca - (epoca - t1) // tres * tres
        if tramo not in self.tramos:
            self.tramos[tramo] = bajar(*tramo, self.lat, self.lon)
        o = self.tramos[tramo]
        return o.media(t0, t1) if o else None

    @property
    def usado(self):
        """Uno de los que ha servido, para decir de dónde sale."""
        hay = [o for o in self.tramos.values() if o]
        return next((o for o in hay if o.medida), hay[0] if hay else None)
