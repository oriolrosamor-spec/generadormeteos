"""El puente con Claude: la persona pulsa, Claude lee la hipótesis con la extensión de su app de escritorio y propone. No hay clave ni sale nada por sí solo.

Solo se guarda, en memoria, el último texto que la persona ha decidido enseñar. Nada de lo propuesto se usa hasta que lo acepta en la pantalla.
"""
import io
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import hipotesis
from ..geo import leer_posicion, texto_posicion
from ..objetos import NOMBRES

ruta = APIRouter()
EXTENSION = Path(__file__).parents[1] / "claude"
_caso = {}


class Texto(BaseModel):
    texto: str = Field(min_length=1, max_length=4000)


class Hipotesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titulo: str = Field(min_length=1, max_length=80)
    porque: str = Field(min_length=1, max_length=600)
    posicion: str | None = Field(None, max_length=80)
    hora_utc: datetime | None = None
    hora_hasta_utc: datetime | None = None
    objetos: list[str] = Field([], max_length=4)
    hacia_atras: bool = False
    dudas: list[str] = Field([], max_length=6)

    def campos(self):
        """Lo mismo que da `hipotesis.leer`, comprobado."""
        c, ahora = {"hacia_atras": self.hacia_atras}, datetime.now(timezone.utc)
        if self.posicion:
            c["posicion"] = texto_posicion(*leer_posicion(self.posicion))
        if raros := [o for o in self.objetos if o.strip().lower() not in NOMBRES]:
            raise ValueError(f"Objeto desconocido: {', '.join(raros)}. Los que hay: {', '.join(NOMBRES)}")
        if self.objetos:
            c["objetos"] = [o.strip().lower() for o in self.objetos]
        horas = [t and (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc) for t in (self.hora_utc, self.hora_hasta_utc)]
        if any(t and t > ahora + timedelta(minutes=10) for t in horas):
            raise ValueError(f"Hora futura: ahora son las {ahora:%Y-%m-%dT%H:%M} UTC")
        if horas[1] and (not horas[0] or horas[1] <= horas[0]):
            raise ValueError("hora_hasta_utc tiene que ser posterior a hora_utc")
        if horas[0]:
            c |= {"hora": f"{horas[0]:%Y-%m-%dT%H:%M}", "hora_hasta": f"{horas[1]:%Y-%m-%dT%H:%M}" if horas[1] else ""}
        return c


class Propuesta(BaseModel):
    id: str
    hipotesis: list[Hipotesis] = Field(min_length=1, max_length=3)


@ruta.post("/api/claude/caso")
def ensenar(p: Texto):
    _caso.clear()
    _caso.update(id=uuid4().hex[:8], texto=p.texto, propuesta=None)
    return {"id": _caso["id"]}


@ruta.get("/api/claude/caso")
def leer():
    if not _caso:
        return {"id": None}
    ahora = datetime.now(timezone.utc)
    return {"id": _caso["id"], "texto": _caso["texto"], "ahora_utc": f"{ahora:%Y-%m-%dT%H:%M}", "ahora_local": f"{ahora.astimezone(hipotesis.LOCAL):%Y-%m-%dT%H:%M}",
            "objetos_admitidos": list(NOMBRES), "lectura_por_reglas": hipotesis.leer(_caso["texto"])}


@ruta.post("/api/claude/propuesta")
def proponer(p: Propuesta):
    if p.id != _caso.get("id"):
        raise ValueError("Ese caso ya no está en la pantalla: vuelve a leerlo")
    _caso["propuesta"] = [{"titulo": h.titulo, "porque": h.porque, "dudas": h.dudas, "campos": h.campos()} for h in p.hipotesis]
    return {"bien": True}


@ruta.get("/api/claude/propuesta/{caso}")
def recoger(caso: str):
    if caso != _caso.get("id"):
        return JSONResponse({"error": "Se ha empezado otra consulta"}, 404)
    return {"propuesta": _caso["propuesta"]}


@ruta.get("/api/claude/extension")
def extension():
    cubo = io.BytesIO()
    with zipfile.ZipFile(cubo, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ("manifest.json", "server/index.js"):
            z.writestr(f, (EXTENSION / f).read_text(encoding="utf-8"))
    return Response(cubo.getvalue(), media_type="application/octet-stream", headers={"Content-Disposition": 'attachment; filename="garbi.mcpb"'})
