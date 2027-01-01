"""SAR Action en PDF. No guarda nada: la pantalla manda el despliegue y lo que ha escrito quien coordina."""
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from ..accion import Caso, Unidad, sar_action
from ..objetos import NOMBRES, tabla
from .frio import Frio
from .informes import Horas, _ahora
from .plan import _utc

ruta = APIRouter()
Punto = tuple[Annotated[float, Field(ge=-90, le=90)], Annotated[float, Field(ge=-180, le=180)]]
Texto = Annotated[str, Field(max_length=300)]
Parte = Annotated[float, Field(ge=0, le=1)]


class Zona(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nombre: str = Field(max_length=80)
    vertices: list[Punto] = Field(min_length=3, max_length=20)
    largo: float
    ancho: float
    eje: float
    area: float


class Momento(BaseModel):
    hora: datetime
    viento_desde: float
    viento_kt: float
    corriente_hacia: float | None = None
    corriente_kt: float | None = None


class Medio(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nombre: str = Field(max_length=60)
    tipo: str
    base: str = Field("", max_length=80)
    altura_m: float
    horas: Horas
    puntos: list[Punto] = Field(max_length=5000)
    vertices: list[Punto] = Field(max_length=1000)
    busqueda_kt: float
    separacion: float
    barrido: float
    cobertura: float
    area: float
    poc: Parte
    pod: Parte
    pos: Parte
    avisos: list[Texto] = Field([], max_length=20)
    sol: tuple[float, float] | None = None
    tiempo: list[Momento] = Field([], max_length=5)
    deriva: tuple[float, float] | None = None
    en_curso: bool = False
    cambios: list[Texto] = Field([], max_length=10)
    patron: Literal["PS", "CS", "SS", "VS", "TSR", "TSN", "OS"] = "PS"
    medida: Texto = ""
    equipo: Texto = ""

    def unidad(self):
        horas = self.horas.tupla()
        if None in horas:
            raise ValueError(f"{self.nombre}: faltan horas, vuelve a desplegar")
        return Unidad(self.nombre, self.tipo, self.base, self.altura_m, horas, tuple(self.puntos), tuple(self.vertices), self.busqueda_kt, self.separacion, self.barrido,
                      self.cobertura, self.area, self.poc, self.pod, self.pos, tuple(self.avisos), self.sol or (),
                      tuple((_utc(m.hora), m.viento_desde, m.viento_kt, m.corriente_hacia, m.corriente_kt) for m in self.tiempo), self.deriva,
                      self.en_curso, tuple(self.cambios), self.patron, self.medida, self.equipo)


class Campos(BaseModel):
    """Lo que el motor no sabe. Vacío sale como «Por rellenar»."""
    model_config = ConfigDict(extra="forbid")
    descripcion: Texto = ""
    mar: Texto = ""
    coordina: Texto = ""
    osc: Texto = ""
    canal: Texto = ""
    canal2: Texto = ""
    partes: Texto = ""
    separacion: Texto = ""
    hallazgo: Texto = ""
    al_salir: Texto = ""
    alturas: dict[str, Annotated[str, Field(max_length=60)]] = {}


class Accion(BaseModel):
    caso: str = Field(max_length=60)
    objetos: list[str] = Field(min_length=1, max_length=20)
    lkp: Punto
    hasta: Punto | None = None
    inicio: datetime
    ultima: datetime | None = None
    aviso: datetime
    instante: datetime
    zona: Zona
    unidades: list[Medio] = Field(min_length=1, max_length=30)
    poc: Parte
    pos: Parte
    campos: Campos = Campos()
    simulacion: bool = True
    solo: str | None = None
    frio: Frio | None = None
    version: int = Field(1, ge=1, le=99)
    actualizado: datetime | None = None
    cambios: list[Texto] = Field([], max_length=20)


def _objeto(o):
    """Los nombres propios, tal cual; las claves de la tabla de abatimiento, con su descripción."""
    if o.strip().lower() in NOMBRES:
        return o.strip().lower()
    if o.strip() in tabla():
        return tabla()[o.strip()]["Description"].lstrip("> ")
    raise ValueError(f"Objeto desconocido: {o}")


def nombre_objeto(objetos):
    objeto = " / ".join(map(_objeto, objetos))
    return "Persona en el agua" if objeto == "persona" else objeto[0].upper() + objeto[1:]


@ruta.post("/api/accion")
def accion(p: Accion):
    caso = Caso(p.caso, nombre_objeto(p.objetos), p.lkp, _utc(p.inicio), _utc(p.aviso), _utc(p.instante), p.zona.model_dump(), p.poc, p.pos, p.campos.model_dump(),
                p.simulacion, p.hasta, _utc(p.ultima or p.inicio), p.frio and p.frio.frio(),
                p.version, _utc(p.actualizado), tuple(p.cambios))
    return Response(sar_action(caso, [m.unidad() for m in p.unidades], _ahora(), p.solo), media_type="application/pdf")
