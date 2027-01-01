"""Persona en el agua: temperatura del mar, límite realista de supervivencia (IAMSAR II, figura N-14) y frío por viento (N-13).

El límite es para ropa normal y es un tope, no un tiempo de búsqueda recomendado: aquí solo se informa.
Las figuras tienen derechos de autor: sus números van con las tablas privadas (ver `tablas`). Sin ellas queda la temperatura.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from . import datos, tablas
from .geo import KT
from .unidades import distancia

MEDSEA = "Copernicus MEDSEA 4 km"
MEDSEA_SERIE = "MEDSEA_ANALYSISFORECAST_PHY_006_013", "cmems_mod_med_phy-temp_anfc_4.2km-2D_PT1H-m"
MUNDIAL = datos.Modelo("meteofrance_sea_surface_temperature", "Mercator 1/12°", -80, -180, 1 / 12, 2041, 4320, 24, 6, 1, 360)
BOYA_MN = 40
BOYA_HORAS = 12
ROPA_NORMAL, CON_TRAJE = ("PIW-1", "PIW-2", "PIW-3"), ("PIW-4", "PIW-5")
PELIGROS = ("Poco peligro", "Peligro de congelación", "Gran peligro de congelación")


@dataclass(frozen=True)
class Frio:
    """Lo que hace falta para la hoja de un informe, a una hora concreta."""
    agua_c: float
    fuente: str
    horas: tuple                   # en el agua, como poco y como mucho
    hora: datetime
    aire_c: float | None = None
    viento_kt: float | None = None
    boya: str = ""


# ---------- Cuentas ----------

def curva():
    """(temperaturas, horas) de la N-14; None sin las tablas o si son de antes de tenerla."""
    c = (tablas.leer() or {}).get("supervivencia")
    return (c["agua_c"], c["horas"]) if c else None


def limite(agua_c):
    """(horas, si queda fuera de la curva: '', 'fria' o 'calida'). Fuera, las horas del extremo. None sin curva."""
    c = curva()
    if not c:
        return None
    t, h = c
    return float(np.interp(agua_c, t, h)), "fria" if agua_c < t[0] else "calida" if agua_c > t[-1] else ""


def texto_limite(agua_c):
    x = limite(agua_c)
    if not x:
        return "Falta la curva del IAMSAR II en este equipo"
    horas = f"{x[0]:.0f} h"
    return {"": horas, "fria": f"menos de {horas}", "calida": f"más de {horas}: agua más templada que la curva"}[x[1]]


def pasado(agua_c, horas):
    """Si lleva más que el límite: 'no', 'puede' (depende de cuándo cayó), 'si' o None (no se sabe)."""
    x = limite(agua_c)
    if not x or x[1] == "calida" and horas[1] > x[0]:
        return None
    return "si" if horas[0] > x[0] else "puede" if horas[1] > x[0] else "no"


def media_hasta_el_limite(momentos, valores):
    """La temperatura que cuenta: la media desde que cayó hasta el límite. Una sola para todo el caso, no una por hora."""
    x = limite(valores[0])
    hasta = momentos[0] + timedelta(hours=x[0]) if x else momentos[-1]
    return float(np.mean([v for t, v in zip(momentos, valores) if v is not None and t <= hasta]))


def margen(agua_c, horas):
    """(como poco, como mucho) horas que quedan hasta el límite; negativas, las que hace que se pasó. None si la curva no da un límite."""
    x = limite(agua_c)
    return None if not x or x[1] else (x[0] - horas[1], x[0] - horas[0])


def texto_margen(agua_c, horas):
    m = margen(agua_c, horas)
    if not m:
        return None
    a, b = m
    h = lambda v: f"{abs(v):.0f} h"
    if b <= 0:
        return f"Superado hace {h(b)}" if b - a <= 0.5 else f"Superado hace entre {h(b)} y {h(a)}"
    if a <= 0:
        return f"Quedan {h(b)} como mucho; puede estar ya superado"
    return f"Quedan {h(a)}" if b - a <= 0.5 else f"Quedan entre {h(a)} y {h(b)}"


def sensacion(aire_c, viento_kt):
    """Sensación térmica (fórmula de 2001, la de los servicios meteorológicos); None con más de 10 °C o casi sin viento, donde no vale."""
    v = viento_kt * 1.852
    if aire_c > 10 or v < 4.8:
        return None
    return 13.12 + 0.6215 * aire_c - 11.37 * v ** 0.16 + 0.3965 * aire_c * v ** 0.16


def casilla(aire_c, viento_kt):
    """(fila, columna, peligro 0 a 2) de la N-13. Entre dos casillas, la peor."""
    d = (tablas.leer() or {}).get("frio")
    if not d:
        return None
    j = next((k for k, t in enumerate(d["aire_c"]) if t <= aire_c), len(d["aire_c"]) - 1)
    i = next((k for k, v in enumerate(d["viento_kt"]) if v >= viento_kt), len(d["viento_kt"]) - 1)
    return i, j, d["peligro"][i][j]


# ---------- Temperatura del mar ----------
# Copernicus y SOCIB fallan lo mismo contra las boyas, 0,4 °C (validacion/t1_agua.py): primero la que cubre todo el Mediterráneo.

def _interpolar(lats, lons, z, lat, lon):
    return float(datos.Campo("", None, (datetime(2000, 1, 1),) * 2, lats, lons, np.stack([z, z]), np.zeros((2, *z.shape))).en(datetime(2000, 1, 1), lat, lon)[0][0])


def _sin_tierra(z):
    return datos._rellenar(z[None, None])[0, 0]


def _recuadro(eje, valor):
    return np.flatnonzero((eje >= np.floor(valor) - 1) & (eje <= np.floor(valor) + 2))


def _medsea_abrir(url):
    meta = datos._json(url + "/.zmetadata")["metadata"]
    if meta["time/.zattrs"]["units"] != "minutes since 1900-01-01" or meta["thetao/.zattrs"]["units"] != "degrees_C":
        raise OSError("Copernicus ha cambiado las unidades de la temperatura")
    return meta["thetao/.zarray"], *(datos._zarr_eje(url, meta, e) for e in ("time", "latitude", "longitude"))


def _medsea_recorte(t, filas, columnas):
    """(hora, latitudes, longitudes, °C) de un recorte, con NaN en tierra; None si no hay serie a esa hora. `filas` y `columnas`: del eje a sus índices."""
    versiones = datos._una_vez(("copernicus", MEDSEA_SERIE[1]), lambda: datos._versiones(*MEDSEA_SERIE))
    version = next((v for v in versiones if v[0] <= t <= v[1]), None)
    if not version:
        return None
    url = version[3]["timeChunked"]  # cada trozo es el Mediterráneo entero: no dice dónde es el caso
    m, minutos, lats, lons = datos._una_vez(("zarr", url), lambda: _medsea_abrir(url))
    k, i, j = int(np.abs(minutos - (t - datetime(1900, 1, 1)).total_seconds() / 60).argmin()), filas(lats), columnas(lons)
    if not len(i) or not len(j):
        return None
    n = m["chunks"][0]

    def bajar():
        z = datos._zarr_trozo(f"{url}/thetao/{k // n}.0.0", m["chunks"], m["dtype"])
        if z is None:
            raise OSError(f"{MEDSEA}: faltan horas")
        z = z[k % n, i[0]:i[-1] + 1, j[0]:j[-1] + 1]
        return np.where(np.abs(z) > 50, np.nan, z)
    return (datetime(1900, 1, 1) + timedelta(minutes=float(minutos[k])), lats[i], lons[j],
            datos._una_vez(("agua", url, version[2], k, i[0], j[0], len(i), len(j)), bajar))


def _medsea(t, lat, lon):
    fuera = []

    def filas(eje, v):
        fuera.append(not eje[0] <= v <= eje[-1])
        return _recuadro(eje, v)
    r = _medsea_recorte(t, lambda e: filas(e, lat), lambda e: filas(e, lon))
    if not r or any(fuera):
        return None
    _, lats, lons, z = r
    return _interpolar(lats, lons, _sin_tierra(z), lat, lon)


def agua_malla(t, sur, norte, oeste, este):
    """(hora, latitudes, longitudes, °C con NaN en tierra) de la superficie en un recuadro, o None."""
    entre = lambda a, b: lambda eje: np.flatnonzero((eje >= a) & (eje <= b))
    return _medsea_recorte(t, entre(sur, norte), entre(oeste, este))


def _socib(t, lat, lon):
    hoy = min(t, datos._ahora())
    for atras in range(3):  # la de hoy sale a media mañana
        dia = datetime(hoy.year, hoy.month, hoy.day) - timedelta(days=atras)
        paso = round((t - dia) / (3 * datos.HORA))
        if paso > 24:
            return None
        url = f"{datos.WMOP_RAIZ}{dia:%Y/%m}/roms_wmop_surface_{dia:%Y%m%d}.nc"
        try:
            lats, lons = datos._una_vez(("wmop", "rho"), lambda: [x.astype(float) for x in datos._opendap(url, ("lat_rho", (539,), ">f8"), ("lon_rho", (631,), ">f8"))])
            if not (lats[0] <= lat <= lats[-1] and lons[0] <= lon <= lons[-1]):
                return None
            i, j = _recuadro(lats, lat), _recuadro(lons, lon)

            def bajar():
                z = datos._opendap(url, (f"temp.temp[{paso}:1:{paso}][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]", (len(i), len(j)), ">f4"))[0].astype(float)
                return _sin_tierra(np.where((z > 50) | (z < -5) | (z == 0), np.nan, z))
            return _interpolar(lats[i], lons[j], datos._una_vez(("agua", url, paso, i[0], j[0]), bajar), lat, lon)
        except OSError:
            continue
    return None


def _de_open_meteo(modelo, variable):
    def leer(t, lat, lon):
        with ThreadPoolExecutor(4) as hilos:
            c = datos.descargar(modelo, (variable,) * 2, t, t, lat, lon, hilos)
        return float(c.en(t, lat, lon)[0][0]) * KT if c and c.cubre(t) and c.dentro(lat, lon) else None  # `descargar` lo pasa todo a nudos
    return leer


_mundial = _de_open_meteo(MUNDIAL, "sea_surface_temperature")
_aire = _de_open_meteo(datos.ECMWF, "temperature_2m")
FUENTES = ((MEDSEA, _medsea), (datos.WMOP, _socib), (MUNDIAL.nombre, _mundial))


def _todos(leer, puntos):
    def uno(p):
        try:
            return leer(*p)
        except (OSError, datos.SinDatos, KeyError):
            return None
    with ThreadPoolExecutor(8) as hilos:
        return list(hilos.map(uno, puntos))


def agua(puntos):
    """(fuente, [°C o None]) de la superficie en cada (hora, lat, lon). La primera fuente que tenga el primer punto, el de la caída."""
    for nombre, leer in FUENTES:
        valores = _todos(leer, puntos)
        if valores and valores[0] is not None:
            return nombre, valores
    return "", [None] * len(puntos)


def aire(puntos):
    return _todos(_aire, puntos)


def _boya_leer(d):
    if "TEMP" not in d.variables:
        return None
    z, qc = np.ma.filled(d["TEMP"][:].astype(float), np.nan), np.ma.filled(d["TEMP_QC"][:], 9)
    fondo = np.nanmedian(np.ma.filled(d["DEPH"][:].astype(float), np.nan).reshape(-1, z.shape[1]), 0)
    z[~np.isin(qc, (1, 2))] = np.nan
    cerca = [k for k in range(z.shape[1]) if 0 <= fondo[k] <= 5 and np.isfinite(z[:, k]).any()]
    if not cerca:
        return None
    lat, lon = (float(np.ravel(d[k][:])[0]) for k in ("LATITUDE", "LONGITUDE"))
    return lat, lon, {t: float(x) for t, x in zip(datos._insitu_horas(d), z[:, cerca[0]]) if np.isfinite(x)}


def boya(t, lat, lon):
    """(nombre, millas, hora, °C) de la boya de Puertos más próxima, o None. Se piden todas: no dice dónde es el caso."""
    ahora = datos._ahora()
    t = min(t, ahora)
    if (ahora - t).days >= datos.INSITU_DIAS - 1:
        return None
    dias = {f"{x:%Y%m%d}" for x in (t, t - BOYA_HORAS * datos.HORA)}

    def una(pedido):
        b, dia = pedido
        try:
            return b, datos._insitu(f"{datos.INSITU_BOYAS}latest/{dia}/IR_TS_MO_{b}_{dia}.nc", _boya_leer, "agua")
        except OSError:
            return b, None
    with ThreadPoolExecutor(12) as hilos:
        leidas = list(hilos.map(una, [(b, d) for b in datos.BOYAS_PUERTOS for d in dias]))
    vistas = []
    for b, x in leidas:
        if x:
            la, lo, medidas = x
            horas = [h for h in medidas if t - BOYA_HORAS * datos.HORA <= h <= t + datos.HORA]
            lejos = distancia([(lat, lon), (la, lo)])
            if horas and lejos <= BOYA_MN:
                vistas.append((lejos, -max(horas).timestamp(), datos.BOYAS_PUERTOS[b], max(horas), medidas[max(horas)]))
    if not vistas:
        return None
    lejos, _, nombre, hora, grados = min(vistas)
    return nombre, lejos, hora, grados
