"""El período y la carpeta de un informe de métricas. Vienen del entorno: cada informe se hace en su propio proceso."""
import os
import pickle
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

HORA = timedelta(hours=1)
MINIMO, MAXIMO = 21, 120  # días: menos de tres semanas no dibuja una evolución; más no cabe en las gráficas

D0 = datetime.fromisoformat(os.environ.get("GARBI_DESDE", "2026-10-01"))
FIN = datetime.fromisoformat(os.environ.get("GARBI_HASTA", "2026-12-31"))
ND = (FIN - D0).days + 1
if not MINIMO <= ND <= MAXIMO:
    raise ValueError(f"El período tiene que ser de {MINIMO} a {MAXIMO} días.")
NS = ND // 7
DIAS = [D0 + timedelta(days=i) for i in range(ND)]
SEM = np.minimum(np.arange(ND) // 7, NS - 1)  # los días que sobran van a la última semana

CARPETA = Path(os.environ.get("GARBI_METRICAS") or Path(os.environ.get("GARBI_CARPETA") or Path.home() / "GARBI") / "metricas")
ESTE = CARPETA / f"{D0:%Y%m%d}_{FIN:%Y%m%d}"  # lo calculado de este período; lo descargado, por días, sirve para otros


def leer(nombre):
    with open(ESTE / nombre, "rb") as f:
        return pickle.load(f)


def dejar(nombre, x, carpeta=ESTE):
    """Entero o nada: un corte a medias no deja un fichero que parezca bueno."""
    carpeta.mkdir(parents=True, exist_ok=True)
    nuevo = carpeta / (nombre + ".nuevo")
    with open(nuevo, "wb") as f:
        pickle.dump(x, f)
    os.replace(nuevo, carpeta / nombre)
    return x


def paso(texto):
    """Lo lee la pantalla para decir por dónde va."""
    print("PASO", texto, flush=True)
