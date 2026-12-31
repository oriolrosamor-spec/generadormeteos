"""SAR REPORT de un caso. No guarda nada: el registro vive en el navegador y viaja en cada petición."""
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from ..reporte import Busqueda, Reporte, sar_report, texto
from ..unidades import TIPOS
from .acciones import Momento, Punto, Zona, nombre_objeto
from .frio import Frio
from .informes import Registro, _ahora
from .plan import _utc

ruta = APIRouter()
Largo = Annotated[str, Field(max_length=1200)]


class Contexto(BaseModel):
    """Lo que se sabía al registrar la salida."""
    model_config = ConfigDict(extra="ignore")
    tipo: str
    lkp: Punto
    hasta: Punto | None = None
    inicio: datetime
    ultima: datetime | None = None
    aviso: datetime
    instante: datetime
    zona: Zona
    tiempo: list[Momento] = Field([], max_length=5)
    ola: float | None = None
    frio: Frio | None = None


class Apunte(Registro):
    contexto: Contexto | None = None


class Campos(BaseModel):
    """Vacío sale como «Por rellenar»."""
    model_config = ConfigDict(extra="forbid")
    resumen: Largo = ""
    planes: Largo = ""
    hipotesis: Largo = ""
    comunicaciones: Largo = ""
    positivo: Largo = ""
    mejorar: Largo = ""


class Peticion(BaseModel):
    salidas: list[Apunte] = Field(min_length=1, max_length=100)
    numero: int = Field(1, ge=1, le=999)
    estado: str = "curso"
    campos: Campos = Campos()
    simulacion: bool = True
    formato: Literal["pdf", "texto"] = "pdf"


def _reporte(p):
    if len({s.caso for s in p.salidas}) > 1:
        raise ValueError("El SAR Report es de un solo caso")
    grupos = {}
    objetos = list(dict.fromkeys(o for s in p.salidas for o in s.objetos))
    for s in p.salidas:
        if s.contexto is None:
            raise ValueError(f"{s.unidad}: esa salida se registró antes de que existiera el SAR Report y le faltan datos del caso. Vuelve a desplegar y a registrarla")
        if s.contexto.tipo not in TIPOS:
            raise ValueError(f"{s.unidad}: tipo de unidad desconocido")
        grupos.setdefault(s.despliegue, []).append(s)
    busquedas = []
    for g in grupos.values():
        g.sort(key=lambda s: _utc(s.plan.entrada))
        c = g[0].contexto
        busquedas.append(Busqueda(tuple(s.salida() for s in g), tuple(s.contexto.tipo for s in g), c.lkp, _utc(c.inicio), _utc(c.aviso), _utc(c.instante), c.zona.model_dump(), c.hasta, _utc(c.ultima or c.inicio),
                                  tuple((_utc(m.hora), m.viento_desde, m.viento_kt, m.corriente_hacia, m.corriente_kt) for m in c.tiempo),
                                  tuple(s.contexto.ola for s in g if s.contexto.ola is not None), c.frio and c.frio.frio()))
    return Reporte(p.salidas[0].caso, p.numero, nombre_objeto(objetos), p.estado, tuple(busquedas), p.campos.model_dump(), p.simulacion)


@ruta.post("/api/reporte")
def reporte(p: Peticion):
    r, ahora = _reporte(p), _ahora()
    if p.formato == "texto":
        return {"texto": texto(r, ahora)}
    return Response(sar_report(r, ahora), media_type="application/pdf")
