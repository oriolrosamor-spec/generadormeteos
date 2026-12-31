"""Sirve la pantalla y calcula. No guarda ningún caso."""
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..caso import Ajustes, Caso, Serie
from ..datos import preparar
from ..geo import leer_posicion, texto_posicion
from ..gpx import gpx
from ..motor import calcular, corrientes, flechas
from ..objetos import NOMBRES, tabla
from ..parametros import recomendar
from ..semaforo import sugerir, valorar
from ..vigilancia import estado
from .acciones import ruta as ruta_acciones
from .informes import ruta as ruta_informes
from .mapa import ruta as ruta_mapa
from .plan import ruta
from .reportes import ruta as ruta_reportes
from .supervivencia import ruta as ruta_supervivencia

ESTATICO = Path(__file__).parent / "estatico"
# OpenDrift usa el azar global de NumPy: los casos se calculan de uno en uno.
TURNO = threading.Lock()


def _preparar():
    """Paga al arrancar los ~10 s de carga, para que el primer caso no los sufra."""
    with TURNO:
        from opendrift.models.leeway import Leeway  # noqa: F401
        from opendrift.readers.reader_global_landmask import get_mask
        get_mask()


@asynccontextmanager
async def _vida(_):
    threading.Thread(target=_preparar, daemon=True).start()
    yield


app = FastAPI(lifespan=_vida, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    posicion: str
    hora: datetime
    objetos: list[str]
    viento: tuple[float, float] | None = None      # (desde, nudos); si falta, automático
    corriente: tuple[float, float] | None = None   # (hacia, nudos); si falta, automática
    hora_hasta: datetime | None = None
    posicion_hasta: str | None = None
    ajustes: dict = {}
    combinar: Literal["auto", "corriente", "todo", "nada"] = "corriente"  # lo que no se combina usa la fuente recomendada
    experiencia: dict[str, str] = {}               # {fuente: fiable, normal, dudosa o no_usar}
    elegir: bool = False                           # lo que no venga en `ajustes` lo elige GARBÍ y dice por qué

    def preparar(self):
        """(caso con sus datos, avisos, campos, parámetros elegidos)"""
        if self.elegir:
            return recomendar(self.caso(), self.posicion, set(self.ajustes), self.combinar, self.experiencia)
        return *preparar(self.caso(), "corriente" if self.combinar == "auto" else self.combinar, self.experiencia), []

    def caso(self):
        desconocidos = set(self.ajustes) - set(Ajustes.__dataclass_fields__)
        if desconocidos:
            raise ValueError(f"Ajuste desconocido: {', '.join(sorted(desconocidos))}")
        lat, lon = leer_posicion(self.posicion)
        lat2, lon2 = leer_posicion(self.posicion_hasta) if self.posicion_hasta else (None, None)
        try:
            ajustes = Ajustes(**self.ajustes)
        except TypeError as e:
            raise ValueError("Hay un ajuste avanzado con un valor que no es del tipo esperado") from e
        return Caso(lat, lon, self.hora, tuple(self.objetos),
                    Serie.constante(*self.viento) if self.viento else None,
                    Serie.constante(*self.corriente) if self.corriente else None,
                    self.hora_hasta, lat2, lon2, ajustes)


@app.middleware("http")
async def _cabeceras(peticion, siguiente):
    r = await siguiente(peticion)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: https://www.ign.es https://tiles.openseamap.org; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(ValueError)
async def _dato_malo(_, e):
    return JSONResponse({"error": str(e)}, 422)


@app.exception_handler(RequestValidationError)
async def _peticion_mala(_, e):
    campos = sorted({str(x["loc"][1]) if len(x["loc"]) > 1 else "petición" for x in e.errors()})
    return JSONResponse({"error": f"Revisar: {', '.join(campos)}"}, 422)


@app.get("/api/objetos")
def objetos():
    return {"nombres": list(NOMBRES),
            "tabla": [{"clave": k, "texto": p["Description"].lstrip("> ")} for k, p in tabla().items()]}


@app.get("/api/posicion")
def posicion(texto: str):
    lat, lon = leer_posicion(texto)
    return {"lat": lat, "lon": lon, "texto": texto_posicion(lat, lon)}


@app.get("/api/estado")
def estado_de_los_datos():
    iso = lambda t: t and t.isoformat() + "Z"
    e = estado()
    return {"mirado": iso(e["mirado"]), "faltan": e["faltan"],
            "fuentes": [{**f, "ultima": iso(f["ultima"]), "hasta": iso(f["hasta"])} for f in e["fuentes"]]}


def _etiqueta(signo, horas):
    h, m = divmod(round(horas * 60), 60)
    return f"{signo}{h} h" if not m else f"{signo}{h}:{m:02d} h"


def _zona(nombre, capa, z):
    return {"nombre": nombre, "capa": capa, "lat": z.lat, "lon": z.lon, "centro": texto_posicion(z.lat, z.lon),
            "largo": z.largo_mn, "ancho": z.ancho_mn, "eje": z.eje, "area": z.area_mn2, "poc": z.poc,
            "vertices": z.vertices, "vertices_texto": [texto_posicion(*v) for v in z.vertices]}


def _relieve(r, maximo=None):
    """Densidad en milésimas del máximo y tierra (1) o mar (0) en cada punto."""
    if r is None:
        return None
    from opendrift.readers.reader_global_landmask import get_mask
    lats, lons = r.centros
    lo, la = np.meshgrid(lons, lats)
    maximo = maximo or float(r.densidad.max())
    tierra = np.asarray(get_mask().contains_many(lo.ravel(), la.ravel()))
    return {"sur": r.sur, "norte": r.norte, "oeste": r.oeste, "este": r.este, "maximo": maximo,
            "filas": r.densidad.shape[0], "columnas": r.densidad.shape[1],
            "valores": np.rint(r.densidad.ravel() / maximo * 1000).astype(int).tolist(),
            "tierra": "".join("1" if t else "0" for t in tierra)}


def _nacimiento(marcos):
    """Los relieves de una derrota, en milésimas del máximo de todos y con la malla una sola vez."""
    if not marcos:
        return None
    maximo = max(float(r.densidad.max()) for _, r in marcos)
    return {**_relieve(marcos[0][1], maximo), "valores": None,
            "marcos": [{"t": t.isoformat() + "Z", "valores": np.rint(r.densidad.ravel() / maximo * 1000).astype(int).tolist()}
                       for t, r in marcos]}


def _corrientes(c):
    return {**c, "tiempos": [t.isoformat() + "Z" for t in c["tiempos"]]}


@app.post("/api/recomendar")
def recomendar_parametros(entrada: Entrada):
    return entrada.preparar()[3]


@app.post("/api/calcular")
def calcular_caso(entrada: Entrada):
    caso, avisos, campos, parametros = entrada.preparar()
    with TURNO:
        r = calcular(caso)
    r.avisos[:0] = avisos
    signo = "-" if caso.ajustes.hacia_atras else "+"
    horizontes = []
    for h in r.horizontes:
        zonas = [_zona(n, c, z) for n, c, z in (("Prioritaria", "prioritaria", h.prioritaria),
                                                ("Amplia", "amplia", h.amplia)) if z]
        for objeto, m in h.iamsar.items():
            zonas.append({**_zona(f"IAMSAR · {objeto}", "iamsar", m["zona"]), "datums": m["datums"],
                          "error": m["error_probable_mn"], "tres": {k: texto_posicion(*v[-1][1:]) for k, v in m["tres"].items()}})
        horizontes.append({
            "etiqueta": _etiqueta(signo, h.horas), "instante": h.instante.isoformat() + "Z", "varadas": h.varadas,
            "viento": h.viento, "corriente": h.corriente, "zonas": zonas,
            "flechas": flechas(caso, h), "separacion": h.separacion_mn,
            "combinaciones": [{"nombre": n, "peso": p, "lat": la, "lon": lo} for n, p, la, lo in h.combinaciones], "gpx": gpx(h, signo),
            "relieve": _relieve(h.relieve),
            "celdas": [{"poc": c.poc, "vertices": c.vertices} for c in h.celdas]})
    return {"lkp": [caso.lat, caso.lon], "hasta": [caso.lat_hasta, caso.lon_hasta] if caso.es_derrota else None, "derrota": r.derrota(), "parametros": parametros,
            "horizontes": horizontes, "avisos": r.avisos, "texto": r.texto(), "fuentes": r.fuentes(),
            "objetos": list(caso.objetos),
            "datums": [{"objeto": objeto, "lado": k, "ruta": [[t.isoformat() + "Z", round(la, 5), round(lo, 5)] for t, la, lo in v]}
                       for objeto, m in r.horizontes[-1].iamsar.items() for k, v in m["tres"].items()],
            "campo": _corrientes(corrientes(caso, r.horizontes)), "pista": [[t.isoformat() + "Z", *x] for t, *x in sorted(r.pista)],
            "nacimiento": _nacimiento(r.nacimiento), "calidad": valorar(caso, campos, entrada.experiencia), "sugerencia": sugerir(caso, campos, entrada.experiencia),
            "caso": {"inicio": caso.t0.isoformat() + "Z", "ultima": caso.t1.isoformat() + "Z", "abatimientos": caso.ajustes.abatimientos, **r.fuentes_sru(),
                     "error_deriva": caso.ajustes.error_deriva, "fs": caso.ajustes.fs, "error_posicion": caso.ajustes.x_mn}}


app.include_router(ruta)
app.include_router(ruta_informes)
app.include_router(ruta_acciones)
app.include_router(ruta_reportes)
app.include_router(ruta_mapa)
app.include_router(ruta_supervivencia)


@app.get("/")
def inicio():
    return FileResponse(ESTATICO / "index.html")


app.mount("/", StaticFiles(directory=ESTATICO))
