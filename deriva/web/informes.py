"""Informes en PDF. No guarda nada: el registro de salidas vive en el navegador y viaja en cada petición."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from ..informe import Salida, cierres, informe_unidad, informe_ventana
from .plan import _iso, _utc

ruta = APIRouter()


class Horas(BaseModel):
    salida: datetime | None = None
    entrada: datetime | None = None
    fin: datetime | None = None
    regreso: datetime | None = None

    def tupla(self):
        return tuple(map(_utc, (self.salida, self.entrada, self.fin, self.regreso)))


class Registro(BaseModel):
    model_config = ConfigDict(extra="ignore")
    caso: str = Field(max_length=60)
    despliegue: str = Field(max_length=40)
    unidad: str = Field(max_length=60)
    zona: str = Field(max_length=80)
    objetos: list[str]
    plan: Horas
    real: Horas = Horas()
    busqueda_kt: float = Field(gt=0)
    barrido_mn: float = Field(gt=0)
    area_mn2: float = Field(gt=0)
    cobertura: float
    poc: float = Field(ge=0, le=1)
    pod: float = Field(ge=0, le=1)
    ideal: bool
    hecho: float | None = None
    hallazgo: bool = False
    notas: str = Field("", max_length=1500)
    avisos: list[str] = []
    vertices: list[tuple[float, float]] = []
    puntos: list[tuple[float, float]] = Field([], max_length=5000)
    viene: bool = False
    sigue: bool = False

    def salida(self):
        plan = self.plan.tupla()
        if None in plan or list(plan) != sorted(plan) or plan[1] == plan[2]:
            raise ValueError(f"{self.unidad}: el plan de esa salida está incompleto")
        datos = {k: getattr(self, k) for k in Registro.model_fields if k not in ("plan", "real")}
        return Salida(**{k: tuple(v) if isinstance(v, list) else v for k, v in datos.items()}, real=self.real.tupla(), plan=plan)


class Diario(BaseModel):
    salidas: list[Registro] = Field(max_length=500)
    corte: Literal[0, 8] = 8


class Peticion(Diario):
    ventana: str | None = None     # clave de `cierres`; sin ella, informe de la única salida


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@ruta.post("/api/cierres")
def ver_cierres(p: Diario):
    ahora = _ahora()
    return [{"clave": v.clave, "tipo": v.tipo, "nombre": v.nombre, "inicio": _iso(v.inicio), "fin": _iso(v.fin), "cerrada": v.fin <= ahora}
            for v in cierres([s.salida() for s in p.salidas], ahora, p.corte)]


@ruta.post("/api/informe")
def informe(p: Peticion):
    salidas, ahora = [s.salida() for s in p.salidas], _ahora()
    if p.ventana is None:
        if len(salidas) != 1:
            raise ValueError("El informe de salida es de una sola unidad")
        pdf = informe_unidad(salidas[0], ahora)
    else:
        v = next((v for v in cierres(salidas, ahora, p.corte) if v.clave == p.ventana), None)
        if v is None:
            raise ValueError("No hay salidas en ese periodo")
        pdf = informe_ventana(salidas, v, ahora)
    return Response(pdf, media_type="application/pdf")
