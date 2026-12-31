"""AIS contra el cálculo hacia atrás. No guarda nada: el fichero se lee, se cruza y vuelve a la pantalla."""
from datetime import datetime
from typing import Literal

import numpy as np
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ..ais import Barco, cruzar, inventados, leer
from .plan import _utc

ruta = APIRouter()
TOPE = 400 * 2 ** 20
MARGEN = 0.35      # grados alrededor de la nube


class Nube(BaseModel):
    t0: datetime
    horas: list[float] = Field(min_length=2, max_length=400)
    lat: list[list[float]]
    lon: list[list[float]]

    def datos(self):
        lat, lon = np.array(self.lat, float), np.array(self.lon, float)
        if lat.shape != lon.shape or lat.ndim != 2 or len(lat) != len(self.horas) or lat.shape[1] < 10:
            raise ValueError("Al cálculo hacia atrás le faltan datos: vuelve a calcular")
        return _utc(self.t0), self.horas, lat, lon


class Traza(BaseModel):
    id: str = Field(max_length=20)
    nombre: str = Field("", max_length=40)
    tipo: str = Field("", max_length=40)
    puntos: list[tuple[float, float, float]]

    def barco(self):
        t, la, lo = np.array(self.puntos, float).reshape(-1, 3).T
        return Barco(self.id, self.nombre, self.tipo, t, la, lo)


class Cruce(BaseModel):
    nube: Nube
    barcos: list[Traza] = Field(max_length=5000)
    desde_h: float = 0
    hasta_h: float | None = None


def _fuera(barcos):
    return [{"id": b.id, "nombre": b.nombre, "tipo": b.tipo, "puntos": [[round(float(t)), round(float(a), 5), round(float(o), 5)] for t, a, o in zip(b.t, b.lat, b.lon)]} for b in barcos]


@ruta.post("/api/ais/leer")
async def leer_fichero(peticion: Request, desde: datetime, hasta: datetime, sur: float, norte: float, oeste: float, este: float, zona: Literal["utc", "local"] = "utc"):
    from starlette.concurrency import run_in_threadpool
    datos = bytearray()
    async for trozo in peticion.stream():
        datos += trozo
        if len(datos) > TOPE:
            raise ValueError("El fichero pasa de 400 MB: recórtalo a los días y la zona del caso")
    s = lambda t: (_utc(t) - datetime(1970, 1, 1)).total_seconds()
    barcos, avisos, total = await run_in_threadpool(leer, bytes(datos), zona, s(desde), s(hasta), (sur - MARGEN, norte + MARGEN, oeste - MARGEN, este + MARGEN))
    return {"barcos": _fuera(barcos), "avisos": avisos, "total": total}


@ruta.post("/api/ais/inventados")
def inventar(nube: Nube):
    barcos = inventados(*nube.datos())
    return {"barcos": _fuera(barcos), "avisos": ["Barcos inventados, para probar"], "total": len(barcos)}


@ruta.post("/api/ais/cruzar")
def cruzar_barcos(p: Cruce):
    return {"barcos": cruzar([b.barco() for b in p.barcos if b.puntos], *p.nube.datos(), p.desde_h, p.hasta_h)[:50]}
