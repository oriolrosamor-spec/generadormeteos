"""Sirve la pantalla y calcula. No guarda ningún caso."""
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import derrota, hipotesis, interpretar, nomenclator, toponimia
from ..geo import leer_posicion, texto_posicion
from ..objetos import NOMBRES, grupos
from ..vigilancia import estado
from .acciones import ruta as ruta_acciones
from .hoja_deriva import ruta as ruta_deriva
from .ais import ruta as ruta_ais
from .ajustes import ruta as ruta_ajustes
from .actualizar import ruta as ruta_actualizar
from .claude import ruta as ruta_claude
from .calculo import TURNO, Entrada, resolver
from .informes import ruta as ruta_informes
from .mapa import ruta as ruta_mapa
from .metricas import parar as parar_metricas
from .metricas import ruta as ruta_metricas
from .plan import ruta
from .reportes import ruta as ruta_reportes
from .supervivencia import ruta as ruta_supervivencia

ESTATICO = Path(__file__).parent / "estatico"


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
    parar_metricas()


app = FastAPI(lifespan=_vida, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def _cabeceras(peticion, siguiente):
    r = await siguiente(peticion)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: https://www.ign.es https://ideihm.covam.es https://tiles.emodnet-bathymetry.eu https://tiles.openseamap.org; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'")
    r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(Exception)
async def _fallo(_, e):
    # El detalle sale por la consola; en pantalla, algo que se entienda.
    return JSONResponse({"error": "El motor ha fallado. El detalle está en la ventana desde la que se abrió, o en registro.txt"}, 500)


@app.exception_handler(ValueError)
async def _dato_malo(_, e):
    return JSONResponse({"error": str(e)}, 422)


@app.exception_handler(RequestValidationError)
async def _peticion_mala(_, e):
    campos = sorted({str(x["loc"][1]) if len(x["loc"]) > 1 else "petición" for x in e.errors()})
    return JSONResponse({"error": f"Revisar: {', '.join(campos)}"}, 422)


@app.get("/api/objetos")
def objetos():
    return {"nombres": list(NOMBRES), "grupos": grupos()}


@app.get("/api/posicion")
def posicion(texto: str):
    lat, lon = leer_posicion(texto)
    return {"lat": lat, "lon": lon, "texto": texto_posicion(lat, lon)}


@app.get("/api/sitio")
def sitio(texto: str):
    """Como `posicion`, y además conoce los nombres de la costa de Baleares y de Argelia."""
    if tramo := hipotesis.costa(texto):
        return {"tramo": tramo, "destinos": hipotesis.destinos(texto)}
    if r := toponimia.region(texto):
        return r
    nombre, lat, lon = hipotesis.situar(texto)
    return {"lat": lat, "lon": lon, "texto": texto_posicion(lat, lon), "nombre": nombre}


@app.get("/api/derrota")
def por_mar(de: str, a: str, navega: Literal["", "cabotaje", "altura"] = ""):
    """Los puntos de giro para ir por mar de un sitio a otro."""
    p, q = leer_posicion(de), leer_posicion(a)
    r = derrota.rutas(p, q, navega)
    otra = derrota.parte_otra(p, q, r, navega) if len(r) > 1 else 0
    return [{"nombre": n, "giros": g, "millas": round(derrota._largo((p, *g, q))), "parte": x} for (n, g), x in zip(r, (1 - otra, otra))]


@app.get("/api/nomenclator")
def nombres(texto: str):
    return nomenclator.buscar(texto[:60])


@app.get("/api/nomenclator/mapa")
def nombres_mapa(sur: float, norte: float, oeste: float, este: float, tipos: str = ""):
    return nomenclator.en(sur, norte, oeste, este, set(tipos.split(",")) & set(nomenclator.TIPOS))


@app.get("/api/nomenclator/cerca")
def nombre_cerca(lat: float, lon: float):
    x = nomenclator.cercano(lat, lon)
    return x and {**x[0], "millas": x[1]}


class Hipotesis(BaseModel):
    dichos: list[Annotated[str, Field(min_length=1, max_length=4000)]] = Field(min_length=1, max_length=40)     # lo contado y cada contestación
    atras: bool = False     # en pantalla está elegido BACKTRACK


@app.post("/api/hipotesis")
def leer_hipotesis(p: Hipotesis):
    """Lo contado con palabras, en hipótesis con sus campos. Ni se guarda ni sale de este equipo."""
    return interpretar.interpretar(p.dichos, atras=p.atras)


@app.get("/api/estado")
def estado_de_los_datos():
    iso = lambda t: t and t.isoformat() + "Z"
    e = estado()
    return {"mirado": iso(e["mirado"]), "led": e["led"], "faltan": e["faltan"],
            "fuentes": [{**f, "ultima": iso(f["ultima"]), "hasta": iso(f["hasta"])} for f in e["fuentes"]]}


@app.post("/api/recomendar")
def recomendar_parametros(entrada: Entrada):
    return entrada.preparar()[3]


@app.post("/api/calcular")
def calcular_caso(entrada: Entrada):
    return resolver(entrada)[2]


app.include_router(ruta)
app.include_router(ruta_ajustes)
app.include_router(ruta_actualizar)
app.include_router(ruta_informes)
app.include_router(ruta_acciones)
app.include_router(ruta_deriva)
app.include_router(ruta_ais)
app.include_router(ruta_reportes)
app.include_router(ruta_mapa)
app.include_router(ruta_metricas)
app.include_router(ruta_claude)
app.include_router(ruta_supervivencia)


@app.get("/")
def inicio():
    return FileResponse(ESTATICO / "index.html")


app.mount("/", StaticFiles(directory=ESTATICO))
