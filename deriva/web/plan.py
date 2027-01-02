"""Rutas de unidades y despliegue. No guarda nada: la pantalla manda la zona y las unidades."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Literal

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from ..areas import Relieve, Zona
from ..despliegue import DE_NOCHE, Encargo, barrido_defecto, conjunto, poc_en, pod, solo_en_la_mar, solo_mar
from ..geo import KT, leer_posicion, texto_posicion
from ..limites import ADYACENTES, conocido, repartida
from ..limites import dentro as en_sar
from ..manuales import consulta, registro
from ..objetos import NOMBRES, propiedades, propio, se_ve, tabla
from ..oleaje import Automatico
from .. import tablas
from ..srutxt import srutxt
from ..patrones import NOMBRES as PATRONES
from ..sugerir import AJENA_MIN, con_patrones, elegir, en_ventana
from ..tamano import optima, que_contenga
from ..unidades import AEREAS, FLOTA, SISTEMAS, TIPOS, Unidad, distancia, horizonte_mn, llegadas
from ..visibilidad import Automatica, Cielo

ruta = APIRouter()
# Los de menos de 10 m, para el factor meteorológico.
PEQUENOS = ("PIW", "LIFE-RAFT", "PERSON-POWERED", "SKIFF", "OTHER-PERSON")

ALTURA_AEREA = 150       # m, mientras no se sabe qué se busca: `despliegue._altura` pone la que toca


class Medio(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nombre: str
    tipo: str
    base: str = ""
    posicion: str
    velocidad_kt: float
    busqueda_kt: float
    autonomia_h: float
    altura_m: float | None = None   # una aeronave, sin ella, a la que convenga
    alistamiento_min: float = 0
    alistamiento_noche_min: float | None = None
    alcance_mn: float | None = None
    organismo: str = Field("", max_length=60)
    solo_costa: bool = False
    confirmar: str = Field("", max_length=200)
    sistemas: dict[str, Literal["si", "no"]] = {}
    patron: Literal["auto", "PS", "CS", "SS", "VS", "TSR", "TSN", "OS"] | None = None
    barrido_mn: float | None = None
    horas: float | None = None
    entrada: datetime | None = None

    @property
    def altura_auto(self):
        return self.altura_m is None and self.tipo in AEREAS

    def unidad(self):
        if self.altura_m is None and self.tipo not in AEREAS:
            raise ValueError(f"{self.nombre}: falta la altura de ojos")
        return Unidad(self.nombre.strip() or "Unidad", self.tipo, self.base, *leer_posicion(self.posicion), self.velocidad_kt,
                      self.busqueda_kt, self.autonomia_h, ALTURA_AEREA if self.altura_m is None else self.altura_m, self.alistamiento_min, alcance_mn=self.alcance_mn,
                      alistamiento_noche_min=self.alistamiento_noche_min, organismo=self.organismo.strip(), solo_costa=self.solo_costa, confirmar=self.confirmar,
                      sistemas=tuple((k, v) for k, v in self.sistemas.items() if k in SISTEMAS))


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
    aviso: datetime | None = None


Punto = tuple[float, float]


class Plan(Llegadas):
    instante: datetime
    aviso: datetime
    viento_kt: float
    objetos: list[str]
    relieve: Densidad | None = None
    cobertura: float | None = None   # a mano; si falta, el tamaño que da más POS
    fatiga: float = 1
    eslora_m: float | None = Field(None, gt=0, le=400)   # de la embarcación que se busca: con ella se elige la fila de las tablas
    ola_m: float | None = None    # a mano; si falta, se baja
    visibilidad_mn: float | None = None    # a mano; si falta, se baja
    caso: dict = {}
    respetar_sar: bool = False       # buscar solo dentro de la zona SAR de España
    sin_tierra: bool = True          # no buscar sobre tierra
    fija: bool = False               # la zona la ha puesto una persona: se busca entera
    hasta: datetime | None = None    # fin de la ventana común de la propuesta: cada una busca desde que llega hasta entonces
    desde: datetime | None = None
    linea: list[Punto] = Field([], max_length=400)      # la derrota, si el caso es una
    es_ruta: bool = True             # si no, es la línea de deriva y solo se sigue si se pide a mano
    costa: list[Punto] = Field([], max_length=500)      # partículas pegadas a tierra
    varadas: float = Field(0, ge=0, le=1)
    viento_de: float | None = None
    hacia: float | None = None


def _limite(respetar, lat, lon):
    if not respetar:
        return None
    return en_sar if conocido(lat, lon) else None       # Cantábrico, Galicia y Canarias: sin límites cargados, no se recorta


def _utc(t):
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t and t.tzinfo else t


def _iso(t):
    return t.isoformat(timespec="seconds") + "Z" if t else None


def _claves(objetos):
    return [NOMBRES.get(propio(o), o.strip()) for o in objetos]


def _a_la_vista(objetos, eslora_m):
    """(si se busca a una persona en el agua, fila de las tablas si no, si es pequeño). Con varios supuestos a la vez se cuenta el que peor se ve."""
    objetos = [o for o in objetos if o != "radiobaliza suelta"] or objetos      # a ella se va por la señal: a la vista se busca lo que la llevaba
    claves, filas = _claves(objetos), [se_ve(o, eslora_m) for o in objetos]
    pequeno = any(f["pequeno"] if f else c.startswith(PEQUENOS) for f, c in zip(filas, claves))
    persona = [c.startswith("PIW") for c in claves]
    if not claves or not all(f or x for f, x in zip(filas, persona)):
        return False, None, pequeno
    if any(persona):
        return True, None, pequeno
    d = tablas.leer()
    return False, d and min(filas, key=lambda f: d["avion"]["300"][f["aerea"]][3] * (0.5 if f["pequeno"] else 1)), pequeno


def _con_chaleco(objetos):
    """Solo si en todos los supuestos lo lleva: ante la duda, el barrido de quien no lo lleva."""
    return bool(objetos) and all(o.strip().lower().startswith("persona con chaleco") for o in objetos)


@ruta.get("/api/tablas")
def las_tablas():
    """Qué tablas de los manuales se usan y cuáles no, y por qué."""
    return registro() | {"cargadas": tablas.leer() is not None}


@ruta.get("/api/tablas/consulta")
def consultar_tablas():
    return consulta()


@ruta.get("/api/unidades")
def unidades():
    return {"tipos": TIPOS, "sistemas": SISTEMAS, "patrones": PATRONES, "flota": [
        {**{k: getattr(u, k) for k in ("nombre", "tipo", "base", "velocidad_kt", "busqueda_kt", "autonomia_h", "altura_m",
                                       "alistamiento_min", "alistamiento_noche_min", "alcance_mn", "operativa", "revisar", "organismo", "solo_costa", "confirmar")}, **({"altura_m": None} if u.aerea else {}), "sistemas": dict(u.sistemas), "posicion": texto_posicion(u.lat, u.lon)}
        for u in FLOTA]}


@ruta.post("/api/llegadas")
def llegar(p: Llegadas):
    lista = [m.unidad() for m in p.unidades]
    aviso = _utc(p.aviso or datetime.now(timezone.utc))
    return [None if v is None else {"millas": v[1], "horas": u.respuesta(aviso).total_seconds() / 3600 + v[2]}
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
    hasta, desde = _utc(getattr(p, "hasta", None)), _utc(getattr(p, "desde", None))
    _, vista, _ = _a_la_vista(p.objetos, p.eslora_m)
    encargos = [Encargo(m.unidad(), _utc(m.entrada), m.horas, m.barrido_mn, altura_auto=m.altura_auto, patron="auto" if m.solo_costa else m.patron, se_ve=vista, chaleco=_con_chaleco(p.objetos)) for m in p.unidades]
    if hasta:
        encargos = [en_ventana(e, desde or _utc(p.aviso), hasta) for e in encargos]
    if any((e.horas is not None and e.horas <= 0) or (e.barrido_mn is not None and e.barrido_mn <= 0) for e in encargos):
        raise ValueError("Las horas en zona y el ancho de barrido tienen que ser mayores que cero")
    return encargos


class Momento(BaseModel):
    zona: Rectangulo
    instante: datetime
    viento_kt: float
    relieve: Densidad
    viento_de: float | None = None
    hacia: float | None = None
    costa: list[Punto] = Field([], max_length=500)
    varadas: float = Field(0, ge=0, le=1)


class Peticion(BaseModel):
    horizontes: list[Momento]
    unidades: list[Medio]
    aviso: datetime
    objetos: list[str]
    eslora_m: float | None = Field(None, gt=0, le=400)
    respetar_sar: bool = False
    sin_tierra: bool = True
    linea: list[Punto] = Field([], max_length=400)


@ruta.post("/api/sugerir")
def sugerir_unidades(p: Peticion):
    """Qué unidades mandar y a qué horizonte. Solo lo propone: el despliegue se calcula y se acepta aparte."""
    encargos, (persona, vista, pequeno) = _encargos(p), _a_la_vista(p.objetos, p.eslora_m)
    if not encargos:
        raise ValueError("No hay ninguna unidad operativa en la lista")
    if not persona and not vista:   # sin barrido en las tablas no hay POS que comparar
        faltan = [e.unidad.nombre for e in encargos if not e.barrido_mn]
        encargos = [e for e in encargos if e.barrido_mn]
        if not encargos:
            return _por_llegada(p)
    else:
        faltan = []
    momentos = [(Zona(h.zona.lat, h.zona.lon, h.zona.largo, h.zona.ancho, h.zona.eje, h.zona.poc), _utc(h.instante), solo_en_la_mar(_leer_relieve(h.relieve), h.costa, h.varadas), h.viento_kt,
                 Automatico(h.zona.lat, h.zona.lon), Automatica(h.zona.lat, h.zona.lon)) for h in p.horizontes]
    limite = _limite(p.respetar_sar, momentos[0][0].lat, momentos[0][0].lon) if momentos else None
    r = elegir(encargos, momentos, _utc(p.aviso), dentro=limite, mar=p.sin_tierra, es_persona=persona, pequeno=pequeno,
               costa=[(h.costa, h.varadas) for h in p.horizontes], linea=p.linea or None, viento_de=[h.viento_de for h in p.horizontes], hacia=[h.hacia for h in p.horizontes])
    fuera = [{"nombre": n, "por": "falta su ancho de barrido para este objeto"} for n in faltan]
    if not r:
        todo_fuera = limite is not None and all(repartida(m[2])["espana"] < 0.001 for m in momentos)
        return {"horizonte": None, "elegidas": [], "fuera": fuera, "pos": 0, "todo_fuera": todo_fuera}
    de = dict(zip([i for i, _ in r["elegidas"]], r["busquedas"]))
    return {"horizonte": r["horizonte"], "pos": r["pos"], "area": sum(b.zona.area_mn2 for b in r["busquedas"]),
            "noche": any(a.startswith(DE_NOCHE) for b in r["busquedas"] for a in b.avisos),
            "desde": _iso(r["desde"]), "hasta": _iso(r["hasta"]),
            "elegidas": [{**_ficha(de[i]), "sube": sube, "primera": n < r["primeras"]} for n, (i, sube) in enumerate(r["elegidas"])],
            "costeo": [_ficha(b) for _, b in r["costeo"]],
            "fuera": [{"nombre": encargos[i].unidad.nombre, "por": por} for i, por in r["fuera"].items()] + fuera}


def _ficha(b):
    """Una unidad propuesta, en corto."""
    u = b.unidad
    return {"nombre": u.nombre, "tipo": u.tipo, "organismo": u.organismo, "confirmar": u.confirmar, "salida": _iso(b.salida), "entrada": _iso(b.entrada), "fin": _iso(b.fin),
            "patron": b.patron, "patron_nombre": PATRONES[b.patron], "porque": b.porque, "descartados": [{"patron": PATRONES[k], "por": x} for k, x in b.descartados],
            "pos": b.pos, "area": b.zona.area_mn2, "medida": b.medida, "avisos": b.avisos}


def _por_llegada(p):
    """Sin ancho de barrido no hay POS que comparar: la aérea y las dos de superficie que antes llegan, y el resto por orden."""
    aviso, z = _utc(p.aviso), p.horizontes[0].zona
    todas = [m.unidad() for m in p.unidades]
    lista = [u for u in todas if not u.solo_costa]
    llegan = sorted(((aviso + u.respuesta(aviso) + timedelta(hours=v[2]), bool(u.organismo), u, v[1]) for u, v in zip(lista, llegadas(lista, (z.lat, z.lon)))
                     if v and not (u.alcance_mn and v[1] > u.alcance_mn) and 2 * v[2] < u.autonomia_h), key=lambda x: x[0] + timedelta(minutes=AJENA_MIN * x[1]))
    si = [*[x for x in llegan if x[2].aerea][:1], *[x for x in llegan if not x[2].aerea][:2]]
    ficha = lambda x: {"nombre": x[2].nombre, "tipo": x[2].tipo, "organismo": x[2].organismo, "confirmar": x[2].confirmar, "salida": _iso(aviso + x[2].respuesta(aviso)), "entrada": _iso(x[0])}
    return {"falta_barrido": True, "horizonte": 0 if si else None, "elegidas": [ficha(x) for x in sorted(si, key=lambda x: x[0])], "costeo": [], "pos": None,
            "fuera": [{"nombre": x[2].nombre, "por": f"en zona a las {x[0]:%H:%M} UTC"} for x in llegan if x not in si]}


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
    relieve = solo_en_la_mar(relieve, getattr(p, "costa", ()), getattr(p, "varadas", 0.0))
    limite = _limite(getattr(p, "respetar_sar", False), zona.lat, zona.lon)
    mar = getattr(p, "sin_tierra", True)
    objetos = p.objetos if hasattr(p, "objetos") else p.caso.objetos
    persona, vista, pequeno = _a_la_vista(objetos, getattr(p, "eslora_m", None))
    encargos = [replace(e, se_ve=vista, chaleco=_con_chaleco(objetos)) for e in encargos]
    if p.ola_m is not None and not 0 <= p.ola_m <= 20:
        raise ValueError("La altura de ola tiene que estar entre 0 y 20 m")
    ola = Automatico(zona.lat, zona.lon) if p.ola_m is None else lambda *_: p.ola_m
    if p.visibilidad_mn is not None and not 0 < p.visibilidad_mn <= 50:
        raise ValueError("La visibilidad tiene que estar entre 0 y 50 mn")
    cielo = Automatica(zona.lat, zona.lon) if p.visibilidad_mn is None else lambda *_: Cielo(p.visibilidad_mn, "puesta a mano")
    b = con_patrones(encargos, zona, instante, _utc(p.aviso), relieve, p.viento_kt, es_persona=persona, pequeno=pequeno,
                     cobertura=p.cobertura, fatiga=p.fatiga, ola=ola, cielo=cielo, fija=fija, dentro=limite, mar=mar, linea=getattr(p, "linea", None) or None, es_ruta=getattr(p, "es_ruta", True),
                     costa=getattr(p, "costa", ()), varadas=getattr(p, "varadas", 0.0), viento_de=getattr(p, "viento_de", None), hacia=getattr(p, "hacia", None))
    hechas = [x for x in b if not x.aviso]
    poc, pos = conjunto(b, relieve)
    dentro = sum(poc_en(x.zona, relieve, zona) * x.pod for x in hechas) if relieve else 0
    doble = None
    if hechas and relieve and p.cobertura is None and not fija:
        ideal = all(x.factores[0] == 1 and x.factores[1] == 1 for x in hechas)
        z = optima(relieve, zona.eje, 2 * sum(x.esfuerzo_mn2 for x in hechas), ideal, solo_mar(limite) if mar else limite)
        doble = z and z.poc * pod(2 * sum(x.esfuerzo_mn2 for x in hechas) / z.area_mn2, ideal)
    return {"unidades": [_busqueda(x) for x in b], "ola": _ola(ola, hechas),
            "area": sum(x.zona.area_mn2 for x in hechas), "zona_area": zona.area_mn2,
            "poc": poc, "pos": pos,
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
    comun = {"nombre": u.nombre, "tipo": u.tipo, "aerea": u.aerea, "en_curso": b.en_curso, "base": u.base, "organismo": u.organismo, "confirmar": u.confirmar, "altura_m": u.altura_m, "altura_de": b.altura_de, "error": b.aviso, "avisos": b.avisos, "llegada": _iso(b.llegada)}
    if b.aviso:
        return comun
    return {**comun, "salida": _iso(b.salida), "entrada": _iso(b.entrada), "fin": _iso(b.fin), "regreso": _iso(b.regreso),
            "busqueda_kt": u.busqueda_kt, "millas": b.millas, "traza_mn": distancia(b.puntos), "barrido": b.barrido_mn, "factores": b.factores, "ola": b.ola_m, "barrido_de": b.barrido_de,
            "visibilidad": b.cielo and {"mn": b.cielo.mn, "fuente": b.cielo.fuente, "techo_ft": b.cielo.techo_ft, "techo_de": b.cielo.techo_de},
            "separacion": b.separacion_mn, "cobertura": b.cobertura, "esfuerzo": b.esfuerzo_mn2, "area": b.zona.area_mn2,
            "poc": b.poc, "pod": b.pod, "pos": b.pos, "horizonte": horizonte_mn(u.altura_m), "ruta": b.ruta, "puntos": b.puntos,
            "patron": b.patron, "patron_nombre": PATRONES[b.patron], "medida": b.medida, "porque": b.porque, "descartados": [{"patron": PATRONES[k], "por": x} for k, x in b.descartados],
            "vertices": b.contorno, "comienzo": texto_posicion(*b.puntos[0]),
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
