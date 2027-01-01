"""Rutas de unidades y despliegue. No guarda nada: la pantalla manda la zona y las unidades."""
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from ..areas import Relieve, Zona
from ..despliegue import DE_NOCHE, Encargo, barrido_defecto, desplegar, poc_en, pod, solo_mar
from ..geo import KT, leer_posicion, texto_posicion
from ..limites import ADYACENTES, conocido, repartida
from ..limites import dentro as en_sar
from ..objetos import NOMBRES, propiedades, tabla
from ..oleaje import Automatico
from ..srutxt import srutxt
from ..sugerir import elegir
from ..tamano import optima, que_contenga
from ..unidades import FLOTA, TIPOS, Unidad, distancia, horizonte_mn, llegadas
from ..visibilidad import Automatica, Cielo

ruta = APIRouter()
# Los de menos de 10 m, para el factor meteorológico.
PEQUENOS = ("PIW", "LIFE-RAFT", "PERSON-POWERED", "SKIFF", "OTHER-PERSON")


class Medio(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nombre: str
    tipo: str
    base: str = ""
    posicion: str
    velocidad_kt: float
    busqueda_kt: float
    autonomia_h: float
    altura_m: float
    alistamiento_min: float = 0
    alcance_mn: float | None = None
    barrido_mn: float | None = None
    horas: float | None = None
    entrada: datetime | None = None

    def unidad(self):
        return Unidad(self.nombre.strip() or "Unidad", self.tipo, self.base, *leer_posicion(self.posicion), self.velocidad_kt,
                      self.busqueda_kt, self.autonomia_h, self.altura_m, self.alistamiento_min, alcance_mn=self.alcance_mn)


class Rectangulo(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lat: float
    lon: float
    largo: float
    ancho: float
    eje: float
    poc: float | None = None


class Densidad(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sur: float
    norte: float
    oeste: float
    este: float
    maximo: float
    filas: int
    columnas: int
    valores: list[int]


class Llegadas(BaseModel):
    zona: Rectangulo
    unidades: list[Medio]


class Plan(Llegadas):
    instante: datetime
    aviso: datetime
    viento_kt: float
    objetos: list[str]
    relieve: Densidad | None = None
    cobertura: float | None = None   # a mano; si falta, el tamaño que da más POS
    fatiga: float = 1
    ola_m: float | None = None    # a mano; si falta, se baja
    visibilidad_mn: float | None = None    # a mano; si falta, se baja
    caso: dict = {}
    respetar_sar: bool = False       # buscar solo dentro de la zona SAR de España
    sin_tierra: bool = True          # no buscar sobre tierra
    fija: bool = False               # la zona la ha puesto una persona: se busca entera


def _limite(respetar, lat, lon):
    if not respetar:
        return None
    if not conocido(lat, lon):
        raise ValueError("No están cargados los límites SAR de esta zona: solo los del Mediterráneo y el golfo de Cádiz. Desactivar «Respetar límites SAR»")
    return en_sar


def _utc(t):
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t and t.tzinfo else t


def _iso(t):
    return t.isoformat(timespec="seconds") + "Z" if t else None


def _claves(objetos):
    return [NOMBRES.get(o.strip().lower(), o.strip()) for o in objetos]


@ruta.get("/api/unidades")
def unidades():
    return {"tipos": TIPOS, "flota": [
        {**{k: getattr(u, k) for k in ("nombre", "tipo", "base", "velocidad_kt", "busqueda_kt", "autonomia_h", "altura_m",
                                       "alistamiento_min", "alcance_mn", "operativa", "revisar")}, "posicion": texto_posicion(u.lat, u.lon)}
        for u in FLOTA]}


@ruta.post("/api/llegadas")
def llegar(p: Llegadas):
    lista = [m.unidad() for m in p.unidades]
    return [None if v is None else {"millas": v[1], "horas": u.alistamiento_min / 60 + v[2]}
            for u, v in zip(lista, llegadas(lista, (p.zona.lat, p.zona.lon)))]


@ruta.post("/api/desplegar")
def desplegar_plan(p: Plan):
    z = p.zona
    if not (z.largo > 0 and z.ancho > 0):
        raise ValueError("La zona no tiene superficie")
    zona = Zona(z.lat, z.lon, z.largo, z.ancho, z.eje, z.poc)
    relieve = None
    if p.relieve:
        relieve = _leer_relieve(p.relieve)
    claves = _claves(p.objetos)
    return repartir(p, _encargos(p), zona, relieve, _utc(p.instante), claves, _cabecera(p, claves))[0]


def _leer_relieve(d):
    if d.filas < 2 or d.columnas < 2 or d.filas * d.columnas != len(d.valores) or d.norte <= d.sur or d.este <= d.oeste:
        raise ValueError("El mapa de probabilidad no es válido: vuelve a calcular el caso")
    return Relieve(d.sur, d.norte, d.oeste, d.este, 0, np.array(d.valores, float).reshape(d.filas, d.columnas) / 1000 * d.maximo)


def _encargos(p):
    encargos = [Encargo(m.unidad(), _utc(m.entrada), m.horas, m.barrido_mn) for m in p.unidades]
    if any((e.horas is not None and e.horas <= 0) or (e.barrido_mn is not None and e.barrido_mn <= 0) for e in encargos):
        raise ValueError("Las horas en zona y el ancho de barrido tienen que ser mayores que cero")
    return encargos


class Momento(BaseModel):
    zona: Rectangulo
    instante: datetime
    viento_kt: float
    relieve: Densidad


class Peticion(BaseModel):
    horizontes: list[Momento]
    unidades: list[Medio]
    aviso: datetime
    objetos: list[str]
    respetar_sar: bool = False
    sin_tierra: bool = True


@ruta.post("/api/sugerir")
def sugerir_unidades(p: Peticion):
    """Qué unidades mandar y a qué horizonte. Solo lo propone: el despliegue se calcula y se acepta aparte."""
    encargos, claves = _encargos(p), _claves(p.objetos)
    persona = bool(claves) and all(c.startswith("PIW") for c in claves)
    if not encargos:
        raise ValueError("No hay ninguna unidad operativa en la lista")
    if not persona:   # sin barrido en las tablas no hay POS que comparar
        faltan = [e.unidad.nombre for e in encargos if not e.barrido_mn]
        encargos = [e for e in encargos if e.barrido_mn]
        if not encargos:
            return {"falta_barrido": True}
    else:
        faltan = []
    momentos = [(Zona(h.zona.lat, h.zona.lon, h.zona.largo, h.zona.ancho, h.zona.eje, h.zona.poc), _utc(h.instante), _leer_relieve(h.relieve), h.viento_kt,
                 Automatico(h.zona.lat, h.zona.lon), Automatica(h.zona.lat, h.zona.lon)) for h in p.horizontes]
    limite = _limite(p.respetar_sar, momentos[0][0].lat, momentos[0][0].lon) if momentos else None
    r = elegir(encargos, momentos, _utc(p.aviso), dentro=limite, mar=p.sin_tierra, es_persona=persona, pequeno=any(c.startswith(PEQUENOS) for c in claves))
    fuera = [{"nombre": n, "por": "falta su ancho de barrido para este objeto"} for n in faltan]
    if not r:
        return {"horizonte": None, "elegidas": [], "fuera": fuera, "pos": 0}
    de = {id(b.unidad): b for b in r["busquedas"]}
    return {"horizonte": r["horizonte"], "pos": r["pos"], "area": sum(b.zona.area_mn2 for b in r["busquedas"]),
            "noche": any(a.startswith(DE_NOCHE) for b in r["busquedas"] for a in b.avisos),
            "elegidas": [{"nombre": encargos[i].unidad.nombre, "sube": sube, "salida": _iso(de[id(encargos[i].unidad)].salida), "entrada": _iso(de[id(encargos[i].unidad)].entrada)} for i, sube in r["elegidas"]],
            "fuera": [{"nombre": encargos[i].unidad.nombre, "por": por} for i, por in r["fuera"].items()] + fuera}


class Vecina(BaseModel):
    zona: Rectangulo
    relieve: Densidad
    objetos: list[str]


@ruta.post("/api/vecina")
def vecina(p: Vecina):
    """Búsqueda sugerida para la zona SAR de al lado, con la probabilidad que cae en ella. No se manda a nadie: es un texto para revisar."""
    if not conocido(p.zona.lat, p.zona.lon):
        return []
    relieve, claves, salida = _leer_relieve(p.relieve), _claves(p.objetos), []
    partes, persona = repartida(relieve), bool(claves) and all(c.startswith("PIW") for c in claves)
    for cual, suya in ADYACENTES.items():
        if partes[cual] < 0.02:
            continue
        # La frontera corta la nube en diagonal: se prueban varios ejes, y de los que llegan, la zona más pequeña.
        ejes = [que_contenga(relieve, (p.zona.eje + g) % 180, 0.7, solo_mar(suya)) for g in range(0, 180, 30)]
        ejes = [z for z in ejes if z]
        if not ejes:
            continue
        llegan = [z for z in ejes if z.poc >= 0.7 * partes[cual] * 0.999]
        z = min(llegan, key=lambda z: z.area_mn2) if llegan else max(ejes, key=lambda z: z.poc)
        salida.append({"cual": cual, "parte": partes[cual], **_entera(z), "poc": z.poc, "vertices_texto": [texto_posicion(*v) for v in z.vertices],
                       "barrido": {"superficie": barrido_defecto(_Sin(False), True), "aerea": barrido_defecto(_Sin(True), True)} if persona else None})
    return salida


class _Sin:
    """Una unidad de la que solo se sabe si vuela."""
    def __init__(self, aerea):
        self.aerea = aerea


def repartir(p, encargos, zona, relieve, instante, claves, cabecera):
    """(lo que ve la pantalla, [Busqueda]). `p`: aviso, viento, cobertura, fatiga, ola y visibilidad."""
    fija = getattr(p, "fija", False)
    if fija and relieve:
        zona = replace(zona, poc=poc_en(zona, relieve))
    limite = _limite(getattr(p, "respetar_sar", False), zona.lat, zona.lon)
    mar = getattr(p, "sin_tierra", True)
    persona = bool(claves) and all(c.startswith("PIW") for c in claves)
    if p.ola_m is not None and not 0 <= p.ola_m <= 20:
        raise ValueError("La altura de ola tiene que estar entre 0 y 20 m")
    ola = Automatico(zona.lat, zona.lon) if p.ola_m is None else lambda *_: p.ola_m
    if p.visibilidad_mn is not None and not 0 < p.visibilidad_mn <= 50:
        raise ValueError("La visibilidad tiene que estar entre 0 y 50 mn")
    cielo = Automatica(zona.lat, zona.lon) if p.visibilidad_mn is None else lambda *_: Cielo(p.visibilidad_mn, "puesta a mano")
    b = desplegar(encargos, zona, instante, _utc(p.aviso), relieve, p.viento_kt, persona,
                  any(c.startswith(PEQUENOS) for c in claves), p.cobertura, p.fatiga, ola=ola, cielo=cielo, fija=fija, dentro=limite, mar=mar)
    hechas = [x for x in b if not x.aviso]
    dentro = sum(poc_en(x.zona, relieve, zona) * x.pod for x in hechas) if relieve else 0
    doble = None
    if hechas and relieve and p.cobertura is None and not fija:
        ideal = all(x.factores[0] == 1 and x.factores[1] == 1 for x in hechas)
        z = optima(relieve, zona.eje, 2 * sum(x.esfuerzo_mn2 for x in hechas), ideal, solo_mar(limite) if mar else limite)
        doble = z and z.poc * pod(2 * sum(x.esfuerzo_mn2 for x in hechas) / z.area_mn2, ideal)
    return {"unidades": [_busqueda(x) for x in b], "ola": _ola(ola, hechas),
            "area": sum(x.zona.area_mn2 for x in hechas), "zona_area": zona.area_mn2,
            "poc": sum(x.poc for x in hechas), "pos": sum(x.pos for x in hechas),
            "queda": None if zona.poc is None else max(zona.poc - dentro, 0), "elegida": bool(hechas and relieve and p.cobertura is None and not fija), "respeta_sar": limite is not None, "sin_tierra": mar, "doble": doble,
            "entera": _entera(hechas[0].entera) if hechas else None,
            "srutxt": srutxt(cabecera, zona, instante, b) if hechas else None}, b


def _entera(z):
    return {"lat": z.lat, "lon": z.lon, "centro": texto_posicion(z.lat, z.lon), "largo": z.largo_mn, "ancho": z.ancho_mn, "eje": z.eje, "area": z.area_mn2, "poc": None, "vertices": z.vertices}


def _ola(ola, hechas):
    """De dónde sale la ola y qué mide la boya más próxima."""
    if not hechas:
        return None
    if not isinstance(ola, Automatico):
        return {"fuente": "puesta a mano", "faltan": False}
    d = {"fuente": None, "faltan": any(b.ola_m is None for b in hechas)}
    if o := ola.usado:
        d |= {"fuente": o.nombre, "pasada": _iso(o.campo.pasada)}
        if m := o.medida:
            d["boya"] = {"nombre": m.boya, "hora": _iso(m.hora), "altura": m.altura_m, "millas": m.distancia_mn, "modelo": m.modelo_m}
    return d


def _busqueda(b):
    u = b.unidad
    comun = {"nombre": u.nombre, "tipo": u.tipo, "aerea": u.aerea, "en_curso": b.en_curso, "base": u.base, "altura_m": u.altura_m, "error": b.aviso, "avisos": b.avisos, "llegada": _iso(b.llegada)}
    if b.aviso:
        return comun
    return {**comun, "salida": _iso(b.salida), "entrada": _iso(b.entrada), "fin": _iso(b.fin), "regreso": _iso(b.regreso),
            "busqueda_kt": u.busqueda_kt, "millas": b.millas, "traza_mn": distancia(b.puntos), "barrido": b.barrido_mn, "factores": b.factores, "ola": b.ola_m, "barrido_de": b.barrido_de,
            "visibilidad": b.cielo and {"mn": b.cielo.mn, "fuente": b.cielo.fuente, "techo_ft": b.cielo.techo_ft, "techo_de": b.cielo.techo_de},
            "separacion": b.separacion_mn, "cobertura": b.cobertura, "esfuerzo": b.esfuerzo_mn2, "area": b.zona.area_mn2,
            "poc": b.poc, "pod": b.pod, "pos": b.pos, "horizonte": horizonte_mn(u.altura_m), "ruta": b.ruta, "puntos": b.puntos,
            "vertices": b.zona.vertices, "comienzo": texto_posicion(*b.puntos[0]),
            "sol": [[_iso(t), h, az] for t, h, az in b.sol],
            "traza": [[_iso(t), la, lo, fase] for t, la, lo, fase in b.instantes()]}


def _cabecera(p, claves):
    c, objetos = p.caso, []
    for clave in claves:
        if clave not in tabla():
            raise ValueError(f"Objeto desconocido: {clave}")
        for x in propiedades(clave, c.get("abatimientos") or ()):
            traves = (abs(x["CWRSLOPE"]) + abs(x["CWLSLOPE"])) / 2
            objetos.append((x["Description"].lstrip("> "), float(np.hypot(x["DWSLOPE"], traves)) / 100,
                            float(np.degrees(np.arctan2(traves, x["DWSLOPE"]))), x["DWOFFSET"] / 100 / KT))
    return {"nombre": c.get("nombre") or "CASO", "inicio": _utc(datetime.fromisoformat(c["inicio"])) if c.get("inicio") else _utc(p.aviso),
            "corriente": c.get("corriente", ""), "viento": c.get("viento", ""), "objetos": objetos,
            "error_deriva": float(c.get("error_deriva", 0.125)), "fs": float(c.get("fs", 1.1)),
            "error_posicion": float(c.get("error_posicion", 0.1))}
