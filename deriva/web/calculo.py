"""Del formulario al resultado que pinta la pantalla."""
import threading
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .. import navegacion
from ..buscado import pesca
from ..caso import Ajustes, Caso, Serie, a_utc, con_horizontes
from ..datos import preparar
from ..geo import leer_posicion, texto_posicion
from ..gpx import gpx
from ..motor import alrededor, calcular, corrientes
from ..parametros import recomendar
from ..semaforo import sugerir, valorar
from ..travesia import Travesia

# OpenDrift usa el azar global de NumPy: los casos se calculan de uno en uno.
TURNO = threading.Lock()


class Ruta(BaseModel):
    """Una travesía: de cada cosa, uno o dos valores. Con dos, vale cualquiera de los que hay en medio."""
    model_config = ConfigDict(extra="forbid")
    origen: list[str] = Field(min_length=1, max_length=8)
    destino: list[Annotated[list[str], Field(min_length=1, max_length=2)]] = Field(min_length=1, max_length=8)
    nombres: list[Annotated[str, Field(max_length=80)]] = []   # de los destinos, para contarlo
    salida: list[datetime] = Field(min_length=1, max_length=2)
    nudos: list[float] = Field(min_length=1, max_length=2)
    desvio: float = 0.15
    gobierno: Literal["incierto", "rumbo", "gps"] = "incierto"
    navega: Literal["", "cabotaje", "altura"] = ""      # a qué distancia de la costa suele ir
    abrigo: bool = False       # en automático: más peso a la ruta más abrigada
    sin: list[str] = Field([], max_length=4)       # rutas descartadas
    previa: list[tuple[float, float]] = Field([], max_length=80)     # lo navegado hasta el último contacto
    tope: datetime                             # ahora o, si se sabe, cuando se le echó en falta
    visto: datetime | None = None              # la última vez que se le vio a bordo o se habló con la embarcación

    @field_validator("destino", mode="before")
    @classmethod
    def _un_destino(cls, v):
        return [v] if isinstance(v, list) and v and isinstance(v[0], str) else v      # como se guardaba antes

    def travesia(self):
        dos = lambda x: (x[0], x[-1])
        tramo = lambda t: dos([leer_posicion(p) for p in t])
        costa = [leer_posicion(p) for p in self.origen]
        return Travesia(tuple(costa) if len(costa) > 1 else dos(costa), tuple(map(tramo, self.destino)), dos([a_utc(t) for t in self.salida]), dos(self.nudos), a_utc(self.tope), self.gobierno, self.desvio, self.visto and a_utc(self.visto), navega=self.navega, abrigo=self.abrigo, sin=tuple(self.sin), previa=tuple(self.previa))


def _viaje(ruta, t):
    """Lo que cuenta el informe: con los nombres que se escribieron."""
    de = lambda sitios: " – ".join(dict.fromkeys(sitios))
    return {"salida": [x.isoformat() + "Z" for x in t.salida], "nudos": t.nudos, "origen": de(ruta.origen)[:200], "destino": " o ".join(ruta.nombres or map(de, ruta.destino))[:300],
            "destinos": [[round(x, 4) for x in t.medio(d)] for d in t.destino][:10]}


class Baliza(BaseModel):
    """Alerta de una radiobaliza. `error95_mn`: el radio que contiene el 95 %, como lo dan los mensajes; si falta, uno de partida."""
    model_config = ConfigDict(extra="forbid")
    tipo: Literal["EPIRB", "ELT", "PLB"]
    por: Literal["gnss", "doppler", "meosar"]
    error95_mn: float | None = Field(None, ge=0, le=100)

    def error(self):
        """(error probable en millas, motivo)."""
        r = self.error95_mn if self.error95_mn is not None else 0.24 if self.por == "gnss" else 2.7
        como = {"gnss": "GNSS codificada", "doppler": "Doppler", "meosar": "MEOSAR"}[self.por]
        return round(r * 0.481, 3), f"{self.tipo}, posición {como}: {'los' if self.error95_mn is not None else 'supuestas'} {r:g} mn al 95 %, pasadas a error probable".replace(".", ",", 1).replace("los ", "")


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    posicion: str
    hora: datetime
    objetos: list[str]
    viento: tuple[float, float] | None = None      # (desde, nudos); si falta, automático
    corriente: tuple[float, float] | None = None   # (hacia, nudos); si falta, automática
    hora_hasta: datetime | None = None
    posicion_hasta: str | None = None
    travesia: Ruta | None = None                   # manda sobre las posiciones y las horas
    baliza: Baliza | None = None                   # la posición es la de su alerta
    ajustes: dict = {}
    combinar: Literal["auto", "corriente", "todo", "nada"] = "corriente"  # lo que no se combina usa la fuente recomendada
    experiencia: dict[str, str] = {}               # {fuente: fiable, normal, dudosa o no_usar}
    elegir: bool = False                           # lo que no venga en `ajustes` lo elige GARBÍ y dice por qué

    def preparar(self, mas=()):
        """(caso con sus datos, avisos, campos, parámetros elegidos). `mas`: ver `caso.con_horizontes`."""
        if self.elegir:
            return recomendar(self.caso(), self.posicion, set(self.ajustes), self.combinar, self.experiencia, mas=mas, posicion=self.baliza and self.baliza.error())
        caso = self.caso()
        if mas:
            caso = replace(caso, ajustes=replace(caso.ajustes, horizontes_h=con_horizontes(caso.ajustes.horizontes_h, mas)))
        return *preparar(caso, "corriente" if self.combinar == "auto" else self.combinar, self.experiencia), []

    def caso(self):
        desconocidos = set(self.ajustes) - set(Ajustes.__dataclass_fields__)
        if desconocidos:
            raise ValueError(f"Ajuste desconocido: {', '.join(sorted(desconocidos))}")
        lat, lon = leer_posicion(self.posicion)
        lat2, lon2 = leer_posicion(self.posicion_hasta) if self.posicion_hasta else (None, None)
        try:
            ajustes = Ajustes(**({"error_posicion_mn": self.baliza.error()[0]} if self.baliza else {}) | self.ajustes)
        except TypeError as e:
            raise ValueError("Hay un ajuste avanzado con un valor que no es del tipo esperado") from e
        return Caso(lat, lon, self.hora, tuple(self.objetos),
                    Serie.constante(*self.viento) if self.viento else None,
                    Serie.constante(*self.corriente) if self.corriente else None,
                    self.hora_hasta, lat2, lon2, ajustes, self.travesia and self.travesia.travesia())


def _etiqueta(signo, horas):
    h, m = divmod(round(horas * 60), 60)
    return f"{signo}{h} h" if not m else f"{signo}{h}:{m:02d} h"


def _zona(nombre, capa, z):
    return {"nombre": nombre, "capa": capa, "lat": z.lat, "lon": z.lon, "centro": texto_posicion(z.lat, z.lon),
            "largo": z.largo_mn, "ancho": z.ancho_mn, "eje": z.eje, "area": z.area_mn2, "poc": z.poc,
            "vertices": z.vertices, "vertices_texto": [texto_posicion(*v) for v in z.vertices]}


def _relieve(r, maximo=None):
    """Densidad en milésimas del máximo y tierra (1) o mar (0) en cada punto."""
    if r is None:
        return None
    from opendrift.readers.reader_global_landmask import get_mask
    lats, lons = r.centros
    lo, la = np.meshgrid(lons, lats)
    maximo = maximo or float(r.densidad.max())
    tierra = np.asarray(get_mask().contains_many(lo.ravel(), la.ravel()))
    return {"sur": r.sur, "norte": r.norte, "oeste": r.oeste, "este": r.este, "maximo": maximo,
            "filas": r.densidad.shape[0], "columnas": r.densidad.shape[1],
            "valores": np.rint(r.densidad.ravel() / maximo * 1000).astype(int).tolist(),
            "tierra": "".join("1" if t else "0" for t in tierra)}


def _nacimiento(marcos):
    """Los relieves de una derrota, en milésimas del máximo de todos y con la malla una sola vez."""
    if not marcos:
        return None
    maximo = max(float(r.densidad.max()) for _, r in marcos)
    return {**_relieve(marcos[0][1], maximo), "valores": None,
            "marcos": [{"t": t.isoformat() + "Z", "valores": np.rint(r.densidad.ravel() / maximo * 1000).astype(int).tolist()}
                       for t, r in marcos]}


def _nube_atras(n, muestra=400):
    """Una muestra de las partículas, hora a hora, para cruzarla con otras trazas."""
    if n is None:
        return None
    k = np.linspace(0, len(n.lat) - 1, min(muestra, len(n.lat))).astype(int)
    return {"t0": n.t0.isoformat() + "Z", "horas": n.s.tolist(), "lat": np.round(n.lat[k].T, 4).tolist(), "lon": np.round(n.lon[k].T, 4).tolist()}


def _particulas(n, pasadas, atras, muestra=500, pasos=37):
    """Una muestra de las partículas a lo largo del tiempo, para verlas en el mapa. Lo ya buscado pesa como en las zonas; sin soltar, nulo."""
    if n is None:
        return None
    k = pesca(n.pesos(pasadas)) if pasadas else np.arange(len(n.lat))
    k, h = k[np.linspace(0, len(k) - 1, min(muestra, len(k))).astype(int)], np.unique(np.linspace(0, len(n.s) - 1, min(pasos, len(n.s))).astype(int))
    de = lambda m: [[None if x != x else x for x in fila] for fila in np.round(m[k][:, h].T, 4).tolist()]
    return {"tiempos": [(n.t0 + timedelta(hours=float(-s if atras else s))).isoformat() + "Z" for s in n.s[h]], "lat": de(n.lat), "lon": de(n.lon)}


def _corrientes(c):
    return {**c, "tiempos": [t.isoformat() + "Z" for t in c["tiempos"]]}


def resolver(entrada, pasadas=(), mas=()):
    """(caso, Resultado, lo que ve la pantalla)"""
    caso, avisos, campos, parametros = entrada.preparar(mas)
    with TURNO:
        r = calcular(caso, pasadas)
    r.avisos[:0] = avisos + ([f"La posición es la de una {entrada.baliza.tipo}: puede ir suelta, lejos de quien se busca"] if entrada.baliza else [])
    if entrada.travesia and len(entrada.travesia.destino) > 1:
        r.avisos.insert(0, f"Destinos posibles, a partes iguales: {', '.join(entrada.travesia.nombres) or len(entrada.travesia.destino)}. En los informes, el fin de la derrota es el punto medio")
    if entrada.travesia:
        r.avisos[:0] = navegacion.avisos(caso.travesia)
    signo = "-" if caso.ajustes.hacia_atras else "+"
    horizontes = []
    for h in r.horizontes:
        zonas = [_zona(n, c, z) for n, c, z in (("Prioritaria", "prioritaria", h.prioritaria),
                                                ("Amplia", "amplia", h.amplia)) if z]
        for objeto, m in h.iamsar.items():
            zonas.append({**_zona(f"IAMSAR · {objeto}", "iamsar", m["zona"]), "datums": m["datums"],
                          "error": m["error_probable_mn"], "tres": {k: texto_posicion(*v[-1][1:]) for k, v in m["tres"].items()}})
        horizontes.append({
            "etiqueta": _etiqueta(signo, h.horas), "instante": h.instante.isoformat() + "Z", "varadas": h.varadas, "pegadas": h.pegadas,
            "viento": h.viento, "corriente": h.corriente, "zonas": zonas,
            "separacion": h.separacion_mn,
            "combinaciones": [{"nombre": n, "peso": p, "lat": la, "lon": lo} for n, p, la, lo in h.combinaciones], "gpx": gpx(h, signo),
            "relieve": _relieve(h.relieve), "horas": h.horas, "hacia": r.nube.hacia((h.instante - r.nube.t0).total_seconds() / 3600) if r.nube and signo == "+" else None, "en_costa": [[round(la, 4), round(lo, 4)] for la, lo in h.en_costa],
            "mar": h.mar and {"prioritaria": _zona("Prioritaria", "prioritaria", h.mar[0]), "amplia": _zona("Amplia", "amplia", h.mar[1]), "relieve": _relieve(h.mar[2])},
            "celdas": [{"poc": c.poc, "vertices": c.vertices} for c in h.celdas]})
    return caso, r, {"lkp": [caso.lat, caso.lon], "hasta": [caso.lat_hasta, caso.lon_hasta] if caso.es_derrota else None, "derrota": r.derrota(),
            "travesia": caso.travesia and {"viaje": _viaje(entrada.travesia, caso.travesia), "origen": caso.travesia.origen, "destino": caso.travesia.destino, "giros": caso.travesia.giros, "otras": caso.travesia.otras, "pasos": caso.travesia.pasos, "abrigada": caso.travesia.abrigada, "parte": float(caso.travesia.parte[0][0]), "traza": r.traza and [[[round(la, 4), round(lo, 4)] for la, lo in t] for t, _ in r.traza]}, "parametros": parametros,
            "nube_atras": _nube_atras(r.nube) if caso.ajustes.hacia_atras else None,
            "particulas": _particulas(r.nube, pasadas, caso.ajustes.hacia_atras),
            "horizontes": horizontes, "avisos": r.avisos, "texto": r.texto(), "fuentes": r.fuentes(),
            "objetos": list(caso.objetos),
            "datums": [{"objeto": objeto, "lado": k, "ruta": [[t.isoformat() + "Z", round(la, 5), round(lo, 5)] for t, la, lo in v]}
                       for objeto, m in r.horizontes[-1].iamsar.items() for k, v in m["tres"].items()],
            "campo": _corrientes(corrientes(caso, r.horizontes)), "lejos": _corrientes(alrededor(caso, r.horizontes)), "pista": [[t.isoformat() + "Z", *x] for t, *x in sorted(r.pista)],
            "nacimiento": _nacimiento(r.nacimiento), "calidad": valorar(caso, campos, entrada.experiencia), "sugerencia": sugerir(caso, campos, entrada.experiencia),
            "caso": {"inicio": caso.t0.isoformat() + "Z", "ultima": caso.t1.isoformat() + "Z", "abatimientos": caso.ajustes.abatimientos, **r.fuentes_sru(),
                     "error_deriva": caso.ajustes.error_deriva, "fs": caso.ajustes.fs, "error_posicion": caso.ajustes.x_mn}}
