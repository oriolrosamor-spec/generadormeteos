"""Informe backtrack o forward en PDF. No guarda nada: la pantalla manda el resultado que ya tiene."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..hoja_deriva import Deriva, Paso, informe_deriva
from .acciones import Parte, Punto, Texto, nombre_objeto
from .informes import _ahora
from .plan import _utc

ruta = APIRouter()


class Recuadro(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lat: float
    lon: float
    area: float
    vertices: list[Punto] = Field(min_length=3, max_length=20)

    def tupla(self):
        return self.lat, self.lon, self.area, tuple(self.vertices)


class Malla(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sur: float
    norte: float
    oeste: float
    este: float
    filas: int = Field(ge=2, le=400)
    columnas: int = Field(ge=2, le=400)
    valores: list[Annotated[int, Field(ge=0, le=1000)]]

    @model_validator(mode="after")
    def cuadra(self):
        if len(self.valores) != self.filas * self.columnas:
            raise ValueError("El mapa de probabilidad está incompleto")
        return self


class Hora(BaseModel):
    horas: float = Field(gt=0)
    instante: datetime
    costa: Parte
    viento: tuple[float, float]
    corriente: tuple[float, float]
    prioritaria: Recuadro | None = None
    amplia: Recuadro | None = None
    relieve: Malla | None = None
    puntos: list[Punto] = Field([], max_length=400)

    def paso(self):
        return Paso(self.horas, _utc(self.instante), self.costa, self.viento, self.corriente, self.prioritaria and self.prioritaria.tupla(),
                    self.amplia and self.amplia.tupla(), self.relieve and self.relieve.model_dump(), tuple(self.puntos))


class Informe(BaseModel):
    caso: str = Field(max_length=60)
    objetos: list[str] = Field(min_length=1, max_length=20)
    atras: bool
    lkp: Punto
    hasta: Punto | None = None
    inicio: datetime
    ultima: datetime
    horizontes: list[Hora] = Field(min_length=1, max_length=24)
    fuentes: dict[str, Texto] = Field({}, max_length=4)
    avisos: list[Annotated[str, Field(max_length=600)]] = Field([], max_length=30)
    simulacion: bool = True


@ruta.post("/api/deriva")
def deriva(p: Informe):
    d = Deriva(p.caso, nombre_objeto(p.objetos), p.atras, p.lkp, _utc(p.inicio), _utc(p.ultima), tuple(h.paso() for h in p.horizontes),
               p.fuentes, tuple(p.avisos), p.simulacion, p.hasta)
    return Response(informe_deriva(d, _ahora()), media_type="application/pdf")
