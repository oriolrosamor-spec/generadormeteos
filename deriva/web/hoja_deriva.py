"""Informe backtrack o forward en PDF. No guarda nada: la pantalla manda el resultado que ya tiene."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..hoja_deriva import Aceptada, Deriva, Paso, Trafico, Viaje, informe_deriva
from .acciones import Parte, Punto, Texto, nombre_objeto
from .informes import _ahora
from .plan import _utc

ruta = APIRouter()


class Recuadro(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lat: float
    lon: float
    area: float
    poc: Parte | None = None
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
                    self.amplia and self.amplia.tupla(), self.relieve and self.relieve.model_dump(), tuple(self.puntos),
                    tuple(x if (x := z and z.poc) is not None else y for z, y in ((self.prioritaria, 0.5), (self.amplia, 0.9))))


class Tarea(BaseModel):
    nombre: str = Field(max_length=60)
    entrada: datetime
    fin: datetime
    area: float
    poc: Parte
    pod: Parte
    pos: Parte


class Busqueda(BaseModel):
    horas: float
    aceptada: datetime
    propia: bool
    elegida: bool
    vertices: list[Punto] = Field(min_length=3, max_length=20)
    area: float
    poc: Parte
    pos: Parte
    optima: Parte | None = None
    unidades: list[Tarea] = Field(min_length=1, max_length=30)

    def aceptado(self):
        return Aceptada(self.horas, _utc(self.aceptada), self.propia, self.elegida, tuple(self.vertices), self.area, self.poc, self.pos, self.optima,
                        tuple((u.nombre, _utc(u.entrada), _utc(u.fin), u.area, u.poc, u.pod, u.pos) for u in self.unidades))


class Barco(BaseModel):
    id: str = Field(max_length=20)
    nombre: str = Field("", max_length=40)
    tipo: str = Field("", max_length=40)
    instante: datetime
    hace_h: float
    lat: float
    lon: float
    nivel: Parte
    relativa: Parte
    hueco: bool = False


class Ais(BaseModel):
    ventana: tuple[float, float]
    total: int
    inventado: bool
    avisos: list[Annotated[str, Field(max_length=200)]] = Field([], max_length=10)
    barcos: list[Barco] = Field([], max_length=8)

    def trafico(self):
        return Trafico(self.ventana, self.total, self.inventado, tuple((b.id, b.nombre, b.tipo, _utc(b.instante), b.hace_h, b.lat, b.lon, b.nivel, b.relativa, b.hueco) for b in self.barcos), tuple(self.avisos))


class Salida(BaseModel):
    salida: tuple[datetime, datetime]
    nudos: tuple[float, float]
    origen: str = Field(max_length=200)
    destino: str = Field(max_length=300)
    destinos: list[Punto] = Field(min_length=1, max_length=10)

    def viaje(self):
        return Viaje(tuple(map(_utc, self.salida)), self.nudos, self.origen, self.destino, tuple(self.destinos))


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
    busqueda: Busqueda | None = None
    ais: Ais | None = None
    viaje: Salida | None = None


@ruta.post("/api/deriva")
def deriva(p: Informe):
    d = Deriva(p.caso, nombre_objeto(p.objetos), p.atras, p.lkp, _utc(p.inicio), _utc(p.ultima), tuple(h.paso() for h in p.horizontes),
               p.fuentes, tuple(p.avisos), p.simulacion, p.hasta, p.busqueda and p.busqueda.aceptado(), p.ais and p.ais.trafico(), p.viaje and p.viaje.viaje())
    return Response(informe_deriva(d, _ahora()), media_type="application/pdf")
