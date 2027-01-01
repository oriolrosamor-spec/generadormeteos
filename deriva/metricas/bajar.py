"""Previsiones tal como se emitieron y medidas del período. Cada día descargado se guarda: las de Open-Meteo se borran a los tres meses."""
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import numpy as np
from omfiles import OmFileReader

from .. import datos as D
from .periodo import CARPETA, D0, DIAS, FIN, HORA, dejar, paso

PASADAS = "https://openmeteo.s3.amazonaws.com/data_run/"
VIENTO = {"arome": D.AROME, "arpege": D.ARPEGE, "ecmwf": D.ECMWF}
BOYAS = ("canaldeibiza", "bahiadepalma", "portocolom")  # la de Sóller queda al abrigo de la sierra
CANAL = (38.0, 39.4, 0.2, 1.7)  # alrededor del radar; fijo, no depende de ningún caso


def smoc(d, zona=CANAL, n=96):
    """(horas, lats, lons, z en nudos) de la pasada de las 00 UTC del día d."""
    i0, i1, j0, j1 = (round((v + o) * 12) + k for v, o, k in zip(zona, (80, 80, 180, 180), (0, 1, 0, 1)))
    r = []
    for v in D.CORRIENTE:
        u = f"{PASADAS}{D.SMOC.clave}/{d:%Y/%m/%d}/0000Z/{v}.om"
        r.append(OmFileReader.from_fsspec(D._fichero(u), u)[i0:i1, j0:j1, :n])
    z = np.moveaxis((r[0] + 1j * r[1]) / D.KT, -1, 0).astype("complex64")
    return [d + k * HORA for k in range(len(z))], -80 + np.arange(i0, i1) / 12, -180 + np.arange(j0, j1) / 12, z


def socib(d):
    url = f"{D.WMOP_RAIZ}{d:%Y/%m}/roms_wmop_surface_{d:%Y%m%d}.nc"
    s, la, lo = D._opendap(url, ("ocean_time[0:1:24]", (25,), ">f8"), ("lat_uv", (539,), ">f8"), ("lon_uv", (631,), ">f8"))
    i, j = np.flatnonzero((la >= 38.1) & (la <= 39.3)), np.flatnonzero((lo >= 0.3) & (lo <= 1.6))
    forma, corte = (25, len(i), len(j)), f"[0:1:24][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]"
    u, v = D._opendap(url, *((f"{k}.{k}{corte}", forma, ">f4") for k in "uv"))
    z = (u + 1j * v) / D.KT
    z[abs(z) > 20] = np.nan  # los huecos vienen con un número enorme
    return [D.WMOP_EPOCA + x * timedelta(seconds=1) for x in s.astype(float)], la[i].astype(float), lo[j].astype(float), z.astype("complex64")


def _punto(x, m, lat, lon):
    a, b = (lat - m.sur) / m.malla, (lon - m.oeste) / m.malla
    i, j = int(a), int(b)
    f, g = a - i, b - j
    return np.tensordot(np.outer([1 - f, f], [1 - g, g]), x[i:i + 2, j:j + 2, :], ([0, 1], [0, 1]))


def viento(modelo, sitios):
    m = VIENTO[modelo]

    def de(d):
        o = []
        for v in "uv":
            u = f"{PASADAS}{m.clave}/{d:%Y/%m/%d}/0000Z/wind_{v}_component_10m.om"
            x = OmFileReader.from_fsspec(D._fichero(u), u)
            o.append({b: _punto(x, m, *p) for b, p in sitios.items()})
        return {b: (o[0][b] + 1j * o[1][b]) / D.KT for b in sitios}
    return de


def por_dias(nombre, f, titulo, hilos=8):
    """{día: lo que da f}, de lo guardado o de la red. Lo que no llega se vuelve a pedir en el próximo informe."""
    caja = CARPETA / nombre

    def uno(d):
        sitio = caja / f"{d:%Y%m%d}.pkl"
        if sitio.exists():
            with open(sitio, "rb") as g:
                return pickle.load(g)
        for intento in range(3):
            try:
                return dejar(sitio.name, f(d), caja)
            except FileNotFoundError:
                return None
            except Exception as e:  # noqa: BLE001: cada servidor falla a su manera, y un día perdido no para el informe
                if "404" in str(e):
                    return None
                fallo = e
        print(nombre, f"{d:%d/%m}", repr(fallo)[:120], file=sys.stderr)
        return None
    r = {}
    with ThreadPoolExecutor(hilos) as p:
        for k, (d, x) in enumerate(zip(DIAS, p.map(uno, DIAS)), 1):
            if x is not None:
                r[d] = x
            if k % 10 == 0 or k == len(DIAS):
                paso(f"{titulo}: {k} de {len(DIAS)} días")
    return r


def _meses():
    ultimo = min(FIN + 3 * 24 * HORA, datetime.utcnow())
    t = D0.replace(day=1)
    while t <= ultimo:
        sig = (t + timedelta(days=32)).replace(day=1)
        yield t, sig
        t = sig


def _mensual(nombre, t, sig, f):
    """Un mes se guarda cuando ya está cerrado; el corriente se pide cada vez."""
    sitio = CARPETA / nombre / f"{t:%Y%m}.pkl"
    if sitio.exists():
        with open(sitio, "rb") as g:
            return pickle.load(g)
    x = f()
    return dejar(sitio.name, x, sitio.parent) if datetime.utcnow() > sig + timedelta(days=3) else x


def radar():
    """(horas, lats, lons, z): lo que SOCIB da por bueno o casi bueno, aún sin nuestro control."""
    p = []
    for t, sig in _meses():
        paso(f"Radar de Ibiza: {t:%m/%Y}")
        try:
            x = _mensual("radar", t, sig, lambda: D._radar_mes(t.year, t.month, t, sig - HORA))
        except OSError:
            continue
        if x[0]:
            p.append(x)
    if not p:
        raise SystemExit("No hay medidas del radar de Ibiza en ese período.")
    return [t for x in p for t in x[0]], p[0][1], p[0][2], np.concatenate([x[3] for x in p]).astype("complex64")


def boyas():
    """{boya: {lat, lon, z: {hora: viento a 10 m}}}."""
    W = {}
    for t, sig in _meses():
        paso(f"Boyas de SOCIB: {t:%m/%Y}")

        def mes():
            return [(b, D._boya_leer(D.BOYAS_RAIZ + u, t, sig - HORA)) for b, us in D._boyas_ficheros(t.year, t.month).items() if b in BOYAS for u in us]
        try:
            partes = _mensual("boyas", t, sig, mes)
        except OSError:
            continue
        for b, x in partes:
            if x:
                w = W.setdefault(b, {"lat": x[0], "lon": x[1], "z": {}})
                w["z"].update(x[3])
    return W


def todo():
    """Lo que necesitan los cálculos, en la carpeta del período."""
    dejar("radar.pkl", radar())
    w = dejar("boyas.pkl", boyas())
    dejar("socib.pkl", por_dias("socib", socib, "Corriente SOCIB"))
    dejar("smoc.pkl", por_dias("smoc", smoc, "Corriente SMOC"))
    sitios = {b: (x["lat"], x["lon"]) for b, x in w.items()}
    dejar("viento.pkl", {k: por_dias(k, viento(k, sitios), f"Viento {k.upper()}", 12) if sitios else {} for k in VIENTO})
