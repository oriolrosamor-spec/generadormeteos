"""El dato de supervivencia tal como viaja de la pantalla a los informes."""
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .. import supervivencia as S
from .plan import _utc

Grados = Annotated[float, Field(ge=-2, le=40)]


class Frio(BaseModel):
    """Lo que la pantalla guarda y manda a los informes."""
    model_config = ConfigDict(extra="ignore")
    agua_c: Grados
    fuente: str = Field(max_length=80)
    horas: tuple[Annotated[float, Field(ge=0)], Annotated[float, Field(ge=0)]]
    hora: datetime
    aire_c: Annotated[float, Field(ge=-60, le=60)] | None = None
    viento_kt: Annotated[float, Field(ge=0, le=200)] | None = None
    boya: str = Field("", max_length=160)

    def frio(self):
        return S.Frio(self.agua_c, self.fuente, self.horas, _utc(self.hora), self.aire_c, self.viento_kt, self.boya)
