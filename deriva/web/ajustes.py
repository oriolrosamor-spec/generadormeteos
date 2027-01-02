"""Ajustes de la pantalla y lista de unidades, en un fichero del ordenador: no dependen del navegador ni del puerto. Ningún dato de un caso."""
import json
import os
import signal
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

ruta = APIRouter()
CLAVES = {"garbi-capas", "garbi-vista", "deriva-menu", "deriva-fuentes", "deriva-unidades", "deriva-unidades-vistas", "deriva-unidades-cn235", "deriva-accion", "garbi-metricas", "garbi-respuesta"}
TOPE = 500_000
_cerrojo = threading.Lock()


def fichero():
    """Fuera de la carpeta del programa, que se renueva entera en cada versión."""
    return Path(os.environ.get("GARBI_CARPETA") or Path.home() / "GARBI") / "ajustes.json"


def leer():
    try:
        d = json.loads(fichero().read_text("utf-8"))
        return {k: v for k, v in d.items() if k in CLAVES} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


class Ajuste(BaseModel):
    clave: str
    valor: Any = None


@ruta.get("/api/ajustes")
def dar():
    return leer()


# PUT, y no POST: así otra página abierta en el navegador no puede cambiar nada ni cerrar GARBÍ.
@ruta.put("/api/ajustes")
def guardar(a: Ajuste):
    if a.clave not in CLAVES:
        raise ValueError("Ese ajuste no existe.")
    with _cerrojo:
        d = {**leer(), a.clave: a.valor}
        texto = json.dumps(d, ensure_ascii=False, indent=1)
        if len(texto) > TOPE:
            raise ValueError("Los ajustes ocupan demasiado.")
        f = fichero()
        f.parent.mkdir(parents=True, exist_ok=True)
        nuevo = f.with_suffix(".nuevo")          # entero o nada: un corte a medias no estropea lo guardado
        nuevo.write_text(texto, "utf-8")
        os.replace(nuevo, f)
    return {"guardado": True}


def _apagar():
    os.kill(os.getpid(), signal.SIGTERM)
    t = threading.Timer(5, os._exit, (0,))       # si queda un cálculo a medias, no se le espera más
    t.daemon = True
    t.start()


@ruta.put("/api/salir")
def salir():
    """Cierra el motor, con tiempo para que la pantalla reciba la respuesta."""
    threading.Timer(0.4, _apagar).start()
    return {"cerrado": True}
