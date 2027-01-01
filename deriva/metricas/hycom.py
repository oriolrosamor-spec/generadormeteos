"""HYCOM en la zona del radar de Ibiza, para modelos.py. Es el análisis, no la previsión de cada día: HYCOM no la conserva."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import numpy as np
import requests

from .periodo import D0, FIN, HORA, dejar, paso

RAIZ = "https://tds.hycom.org/thredds/dodsC/ESPC-D-V02/"
EPOCA = datetime(2000, 1, 1)
KT = 0.514444


def _pedir(url, que, forma, tipo):
    for intento in range(3):
        try:
            r = requests.get(f"{RAIZ}{url}.dods?{que}".replace("[", "%5B").replace("]", "%5D"), timeout=90)
            r.raise_for_status()
            break
        except requests.RequestException as e:
            if intento == 2:
                raise OSError("HYCOM no responde") from e
    b = r.content.partition(b"\nData:\n")[2]
    n = int(np.prod(forma))
    if b[:8] != n.to_bytes(4, "big") * 2:
        raise OSError("HYCOM ha contestado algo inesperado")
    return np.frombuffer(b, tipo, n, 8).reshape(forma)


def _horas(anyo):
    r = requests.get(f"{RAIZ}u3z/{anyo}.dds", timeout=60)
    r.raise_for_status()
    n = int(r.text.split("time = ")[1].split("]")[0])
    return _pedir(f"u3z/{anyo}", "time", (n,), ">f8").astype(float)


def todo():
    paso("Corriente HYCOM")
    la, lo = (_pedir(f"u3z/{D0.year}", v, (n,), ">f8").astype(float) for v, n in (("lat", 4251), ("lon", 4500)))
    i, j = np.flatnonzero((la >= 38) & (la <= 39.5)), np.flatnonzero((lo >= 0.2) & (lo <= 1.8))
    desde, hasta = (D0 - EPOCA) / HORA, (FIN + timedelta(days=4) - EPOCA) / HORA
    horas, partes = [], []
    for anyo in range(D0.year, (FIN + timedelta(days=3)).year + 1):
        try:
            t = _horas(anyo)
        except (OSError, requests.RequestException, IndexError):
            if anyo == D0.year:
                raise
            continue  # el fichero del año nuevo tarda en aparecer
        k = np.flatnonzero((t >= desde) & (t <= hasta))
        if len(k):
            horas.append(t[k])
            partes += [(anyo, q) for q in np.array_split(k, max(1, len(k) // 56))]

    def trozo(a):
        anyo, k = a
        w = []
        for v in "uv":
            x = _pedir(f"{v}3z/{anyo}", f"water_{v}.water_{v}[{k[0]}:1:{k[-1]}][0:1:0][{i[0]}:1:{i[-1]}][{j[0]}:1:{j[-1]}]", (len(k), 1, len(i), len(j)), ">i4")[:, 0].astype(float)
            x[x <= -29999] = np.nan
            w.append(x * 0.001 / KT)
        return w[0] + 1j * w[1]
    with ThreadPoolExecutor(4) as p:
        z = np.concatenate(list(p.map(trozo, partes)))
    return dejar("hycom.pkl", ([EPOCA + timedelta(hours=float(x)) for x in np.concatenate(horas)], la[i], lo[j], z.astype("complex64")))
