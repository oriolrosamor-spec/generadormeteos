"""Actualizar el plan de acción, antes de salir o en vuelo. Propone y compara; no cambia nada hasta que alguien lo acepta."""
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from ..buscado import Pasada, pos
from ..despliegue import Encargo
from ..geo import leer_posicion
from ..patrones import util
from .acciones import Parte, Punto
from .calculo import Entrada, resolver
from .plan import Medio, _cabecera, _claves, _iso, _utc, repartir

ruta = APIRouter()
HORA = timedelta(hours=1)


def _consejo(seguir, nuevo):
    """Mover unidades tiene que ganar algo: un 10 % más de POS y 0,2 puntos. Sin datos nuevos, en seis repeticiones nunca ganó más de 0,1."""
    mejor = lambda a, b: a > b * 1.1 + 0.002
    return "actualizar" if mejor(nuevo, seguir) else "seguir" if mejor(seguir, nuevo) else "igual"


class Hecha(BaseModel):
    """Una pasada ya hecha, de esta versión o de las anteriores. Viaja con el plan."""
    model_config = ConfigDict(extra="forbid")
    puntos: list[Punto] = Field(min_length=2, max_length=5000)
    desde: datetime
    hasta: datetime
    ancho_mn: float
    pod: Parte
    de: Parte = 0
    a: Parte = 1

    def pasada(self):
        return Pasada(tuple(self.puntos), _utc(self.desde), _utc(self.hasta), self.ancho_mn, self.pod, self.de, self.a)


class EnCurso(Medio):
    """Una unidad del plan en vigor. `sale`, `entra` y `deja`: las reales si se saben; si no, las previstas."""
    estado: Literal["base", "fuera", "fin"]
    sale: datetime
    entra: datetime
    deja: datetime
    puntos: list[Punto] = Field(min_length=2, max_length=5000)
    separacion: float
    pod: Parte
    hecho: Parte = 0
    donde: Punto | Annotated[str, Field(max_length=60)] | None = None
    restan_h: float | None = Field(None, ge=0, le=500)

    def hechas(self, ahora):
        """Lo que lleva buscado, como lista de `Hecha`."""
        hasta = min(ahora, _utc(self.deja))
        if self.estado == "base" or not self.hecho or hasta <= _utc(self.entra):
            return []
        return [Hecha(puntos=util(self.patron or "PS", self.puntos), desde=self.entra, hasta=hasta, ancho_mn=self.separacion, pod=self.pod, a=self.hecho)]

    def resto(self, ahora):
        """Lo que le queda si nadie cambia nada."""
        desde, hasta = max(ahora, _utc(self.entra)), _utc(self.deja)
        if self.estado == "fin" or self.hecho >= 1 or hasta <= desde:
            return []
        return [Pasada(tuple(util(self.patron or "PS", self.puntos)), desde, hasta, self.separacion, self.pod, self.hecho if self.estado == "fuera" else 0)]

    def busca(self, ahora, aviso):
        """(desde, hasta) aproximados de lo que le queda por buscar, para elegir la hora de la zona."""
        entra, deja = _utc(self.entra), _utc(self.deja)
        if self.estado == "fuera":
            return max(ahora, entra), max(deja, ahora)
        llega = max(ahora, aviso + self.unidad().respuesta(aviso)) + (entra - _utc(self.sale))
        desde = max(entra, llega)
        return desde, desde + (deja - entra)

    def encargo(self, ahora, aviso):
        u = self.unidad()
        if self.estado == "base":
            return Encargo(u, horas=(_utc(self.deja) - _utc(self.entra)) / HORA, barrido_mn=self.barrido_mn, altura_auto=self.altura_auto,
                           listo=max(ahora, aviso + u.respuesta(aviso)), no_antes=_utc(self.entra), patron=self.patron)
        if self.donde is None:
            raise ValueError(f"{self.nombre}: falta dónde está ahora")
        donde = leer_posicion(self.donde) if isinstance(self.donde, str) else self.donde
        queda = u.autonomia_h - max(ahora - _utc(self.sale), 0 * HORA) / HORA if self.restan_h is None else self.restan_h
        return Encargo(u, barrido_mn=self.barrido_mn, altura_auto=self.altura_auto, listo=ahora, posicion=tuple(donde), restan_h=queda, hasta=_utc(self.deja), patron=self.patron)


class Peticion(BaseModel):
    caso: Entrada
    ahora: datetime
    aviso: datetime
    zona: str = Field(max_length=80)
    unidades: list[EnCurso] = Field(min_length=1, max_length=30)
    hechas: list[Hecha] = Field([], max_length=200)
    cobertura: float | None = None
    fatiga: float = 1
    ola_m: float | None = None
    visibilidad_mn: float | None = None
    respetar_sar: bool = False
    sin_tierra: bool = True
    eslora_m: float | None = Field(None, gt=0, le=400)
    viento_kt: float = 0           # esto y lo que sigue lo pone el cálculo nuevo
    linea: list[Punto] = Field([], max_length=400)
    es_ruta: bool = True
    costa: list[Punto] = []
    varadas: float = 0
    viento_de: float | None = None
    hacia: float | None = None


@ruta.post("/api/actualizar")
def actualizar(p: Peticion):
    ahora, aviso = _utc(p.ahora), _utc(p.aviso)
    for u in p.unidades:
        if not _utc(u.sale) <= _utc(u.entra) < _utc(u.deja):
            raise ValueError(f"{u.nombre}: revisa sus horas, no están en orden")
    siguen = [u for u in p.unidades if u.estado != "fin"]
    if not siguen:
        raise ValueError("Todas las unidades han terminado: ya no hay plan que actualizar")
    # La zona, para la mitad de lo que queda por buscar, a medias horas.
    medios = [a + (b - a) / 2 for a, b in (u.busca(ahora, aviso) for u in siguen)]
    medio, final = medios[0] + sum((m - medios[0] for m in medios), 0 * HORA) / len(medios), max(u.busca(ahora, aviso)[1] for u in siguen)
    ultima = p.caso.caso().t1
    h = max(round((medio - ultima) / HORA * 2) / 2, 0.5)
    hechas = [*p.hechas, *(x for u in p.unidades for x in u.hechas(ahora))]
    pasadas = [x.pasada() for x in hechas]
    if p.caso.ajustes.get("hacia_atras"):
        raise ValueError("Un cálculo hacia atrás no tiene plan que actualizar")
    caso, r, pantalla = resolver(p.caso, pasadas, (h, (final - ultima) / HORA))
    if r.nube is None:
        raise ValueError("Para actualizar el plan hace falta el método Monte Carlo")
    i = next(k for k, x in enumerate(r.horizontes) if x.horas == h)
    hz, zonas = r.horizontes[i], pantalla["horizontes"][i]["zonas"]
    nombre = next((z["nombre"] for z in zonas if z["nombre"] == p.zona), "Prioritaria")
    # IAMSAR lleva el nombre del objeto; las otras dos salen de las partículas que quedan.
    zona = next((m["zona"] for o, m in hz.iamsar.items() if nombre == f"IAMSAR · {o}"), hz.amplia if nombre == "Amplia" else hz.prioritaria)
    (p.viento_de, p.viento_kt), claves = hz.viento, _claves(p.caso.objetos)
    p.costa, p.varadas, p.hacia = hz.en_costa, hz.pegadas, pantalla["horizontes"][i]["hacia"]
    cabecera = _cabecera(_Cabecera(pantalla["caso"], p.aviso), claves)
    plan, busquedas = repartir(p, [u.encargo(ahora, aviso) for u in siguen], zona, hz.relieve, hz.instante, claves, cabecera)
    pesos = r.nube.pesos(pasadas)
    seguir = pos(r.nube, [x for u in siguen for x in u.resto(ahora)], pesos)
    nuevo = pos(r.nube, [Pasada(tuple(util(b.patron, b.puntos)), b.entrada, b.fin, b.separacion_mn, b.pod) for b in busquedas if not b.aviso], pesos)
    hecho = float(1 - pesos.mean())
    if hecho > 0:
        pantalla["avisos"].insert(0, f"Las zonas y el mapa ya descuentan lo buscado sin éxito: tenía una POS del {hecho * 100:.0f} %")
    return {"resultado": pantalla, "horizonte": i, "zona": next(z for z in zonas if z["nombre"] == nombre), "plan": plan, "ahora": _iso(ahora),
            "hecho": hecho, "seguir": seguir, "nuevo": nuevo, "consejo": _consejo(seguir, nuevo),
            "hechas": [x.model_dump(mode="json") for x in hechas]}


class _Cabecera:
    """Lo que `_cabecera` mira de un `Plan`."""
    def __init__(self, caso, aviso):
        self.caso, self.aviso = caso, aviso
