"""Supervivencia en el agua de un caso ya calculado. Va aparte para no hacer esperar a las zonas."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import supervivencia as S
from .acciones import Punto
from .frio import Grados
from .plan import _claves, _iso, _utc

ruta = APIRouter()


class Hora(BaseModel):
    instante: datetime
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    viento_kt: float = Field(ge=0, le=200)


class Pregunta(BaseModel):
    objetos: list[str] = Field(min_length=1, max_length=20)
    lkp: Punto
    inicio: datetime
    ultima: datetime
    horas: list[Hora] = Field(min_length=1, max_length=12)
    agua_c: Grados | None = None       # a mano; si falta, se baja


@ruta.post("/api/supervivencia")
def supervivencia(p: Pregunta):
    claves, inicio, ultima = set(_claves(p.objetos)), _utc(p.inicio), _utc(p.ultima)
    normal, traje = claves & set(S.ROPA_NORMAL), claves & set(S.CON_TRAJE)
    if not normal and not traje:
        return {"aplica": False}
    horas = [h for h in p.horas if _utc(h.instante) >= ultima]
    if not horas:                      # hacia atrás no hay supervivencia que contar
        return {"aplica": False}
    puntos = [(_utc(h.instante), h.lat, h.lon) for h in horas]
    with ThreadPoolExecutor(3) as hilos:
        mar = hilos.submit(S.agua, [(inicio, *p.lkp), *puntos]) if p.agua_c is None else None
        aire, boya = hilos.submit(S.aire, puntos), hilos.submit(S.boya, max(ultima, inicio), *p.lkp)
        fuente, valores = mar.result() if mar else ("puesta a mano", [p.agua_c] * (len(puntos) + 1))
        aire, boya = aire.result(), boya.result()
    avisos = []
    if valores[0] is None and boya:
        fuente, valores = f"boya de {boya[0]}", [boya[3]] * len(valores)
    elif boya and valores[0] is not None and abs(valores[0] - boya[3]) > 1.5:
        avisos.append("La boya y la temperatura usada no coinciden: se recomienda confirmarla")
    if valores[0] is None:
        return {"aplica": True, "agua_c": None, "avisos": ["Sin temperatura del mar para ese sitio y hora: ponla a mano"], "puntos": []}
    if not S.curva():
        avisos.append("Falta la curva del IAMSAR II en este equipo: solo se indica la temperatura")
    if traje:
        avisos.append("Con traje de supervivencia o neopreno la supervivencia es mayor: la curva corresponde a ropa normal" + (" y solo es aplicable a los demás supuestos" if normal else " y no se aplica"))
    salida = []
    t = S.media_hasta_el_limite([inicio, *(x[0] for x in puntos)], valores)
    for h, a in zip(horas, aire):
        rango = tuple(max((_utc(h.instante) - x).total_seconds() / 3600, 0) for x in (ultima, inicio))
        x = S.limite(t) if normal else None
        c = S.casilla(a, h.viento_kt) if a is not None else None
        salida.append({"instante": _iso(_utc(h.instante)), "agua_c": t, "horas": rango, "limite_h": x and x[0], "fuera": x[1] if x else "", "limite": S.texto_limite(t) if normal else None,
                       "pasado": S.pasado(t, rango) if x else None,
                       "margen": S.margen(t, rango) if normal else None, "margen_texto": S.texto_margen(t, rango) if normal else None, "aire_c": a, "viento_kt": h.viento_kt,
                       "sensacion_c": None if a is None else S.sensacion(a, h.viento_kt), "peligro": c and S.PELIGROS[c[2]],
                       # Hasta cuándo, contando desde lo más tarde que pudo caer.
                       "hasta": _iso(ultima + timedelta(hours=x[0])) if x and not x[1] else None})
    b = boya and f"Boya de {boya[0]}: {boya[3]:.1f} °C".replace(".", ",") + f", a {boya[1]:.0f} mn, {boya[2]:%d/%m %H:%M} UTC"
    return {"aplica": True, "agua_c": salida[0]["agua_c"], "fuente": fuente, "boya": b or "", "a_mano": p.agua_c is not None, "normal": bool(normal), "avisos": avisos,
            "curva": S.curva() if normal else None, "puntos": salida}
