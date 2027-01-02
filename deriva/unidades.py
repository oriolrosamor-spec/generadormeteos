"""Unidades SAR y cuánto tardan en llegar. La lista es un punto de partida: todo se edita en pantalla."""
from dataclasses import dataclass
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from .derrota import sin_agua


TIPOS = {"helicoptero": "Helicóptero", "avion": "Avión", "salvamar": "Salvamar", "guardamar": "Guardamar", "remolcador": "Remolcador", "lancha": "Lancha"}
AEREAS = {"helicoptero", "avion"}
LOCAL, DIURNO = ZoneInfo("Europe/Madrid"), (9, 17)     # el tiempo de respuesta cambia a las 9 y a las 17, hora local (Manual SAR I, capítulo 2)
# Lo que puede llevar una unidad. El estado de cada sistema: "si" operativo, "no" fuera de servicio; sin él, sin confirmar.
SISTEMAS = {"flir": "Cámara térmica (FLIR)", "nvg": "Gafas de visión nocturna", "foco": "Foco de búsqueda", "radar": "Radar", "df": "Radiogoniómetro (DF)", "ais": "AIS",
            "grua": "Grúa de rescate", "nadador": "Nadador de rescate", "auxiliar": "Embarcación auxiliar", "balsas": "Balsas lanzables", "boya": "Boya de deriva (marcar el dátum)"}


@dataclass(frozen=True)
class Unidad:
    nombre: str
    tipo: str
    base: str
    lat: float
    lon: float
    velocidad_kt: float         # en tránsito
    busqueda_kt: float
    autonomia_h: float          # útil, ya descontada la reserva
    altura_m: float             # de vuelo, o de los ojos del vigía sobre el agua
    alistamiento_min: float = 20              # de 9 a 17, hora local
    alistamiento_noche_min: float | None = None    # de 17 a 9; sin él, el mismo
    operativa: bool = True
    alcance_mn: float | None = None   # lo más lejos que va de su base; sin él, lo que dé la autonomía
    revisar: str = ""           # qué datos son provisionales
    organismo: str = ""         # si no es de Salvamento Marítimo, a quién hay que pedirla
    solo_costa: bool = False    # no hace áreas: solo costeo
    confirmar: str = ""         # lo que hay que saber antes de contar con ella
    sistemas: tuple = ()        # ((clave, estado), ...)

    def __post_init__(self):
        if self.tipo not in TIPOS:
            raise ValueError(f"{self.nombre}: tipo de unidad desconocido")
        if not (abs(self.lat) <= 90 and abs(self.lon) <= 180):
            raise ValueError(f"{self.nombre}: revisar la posición de la base")
        if not all(np.isfinite(v) and v > 0 for v in (self.velocidad_kt, self.busqueda_kt, self.autonomia_h, self.altura_m)):
            raise ValueError(f"{self.nombre}: velocidad, autonomía y altura tienen que ser mayores que cero")
        if self.alcance_mn is not None and not self.alcance_mn > 0:
            raise ValueError(f"{self.nombre}: el alcance tiene que ser mayor que cero, o ir vacío")
        if not all(0 <= v < 1e5 for v in (self.alistamiento_min, self.alistamiento_noche_min or 0)):
            raise ValueError(f"{self.nombre}: revisar el alistamiento")

    @property
    def aerea(self):
        return self.tipo in AEREAS

    def respuesta(self, aviso):
        """Lo que tarda en salir si se la avisa a esa hora (UTC)."""
        de_dia = DIURNO[0] <= aviso.replace(tzinfo=timezone.utc).astimezone(LOCAL).hour < DIURNO[1]
        return timedelta(minutes=self.alistamiento_min if de_dia or self.alistamiento_noche_min is None else self.alistamiento_noche_min)

    def lleva(self, sistema):
        """True, False o None si no está confirmado."""
        return {"si": True, "no": False}.get(dict(self.sistemas).get(sistema))


# Tiempos máximos de respuesta: Manual SAR I, capítulo 2. Equipo: Manual SAR II, 2.5.6 (todas las unidades propias, AIS y DF) y 2.5.23 (ala fija del SAR aéreo).
PROPIO = (("df", "si"), ("ais", "si"))


# Publicado por Salvamento Marítimo: salvamar de 21 m, 400 mn y más de 30 kt; guardamar, 27 kt y 1.000 mn;
# AW139, crucero de hasta 165 kt y 5 h 12 min. Lo demás es provisional y va en `revisar`.
def _salvamar(nombre, base, lat, lon):
    return Unidad(nombre, "salvamar", base, lat, lon, 28, 15, 13, 3.5, 20, alistamiento_noche_min=30, sistemas=PROPIO, revisar="velocidad de búsqueda, altura de ojos, autonomía")


def _helicoptero(nombre, base, lat, lon):
    return Unidad(nombre, "helicoptero", base, lat, lon, 145, 60, 4.5, 150, 15, alistamiento_noche_min=15, sistemas=(*PROPIO, ("grua", "si")), revisar="velocidades, reserva de combustible, guardia presencial o localizada (45 min de 17 a 9)")


def _avion(nombre, base, lat, lon, **mas):
    return Unidad(nombre, "avion", base, lat, lon, 210, 150, 7, 300, 60, **{"alistamiento_noche_min": 60, "sistemas": PROPIO, "revisar": "todos los datos", **mas})


def _lancha(nombre, base, lat, lon):
    return Unidad(nombre, "lancha", base, lat, lon, 28, 15, 4, 2, 20, alistamiento_noche_min=30, alcance_mn=15, organismo="Cruz Roja", solo_costa=True,
                  confirmar="tripulación voluntaria: confirmar si sale y cuándo", revisar="puerto base, tiempo de salida, velocidades, autonomía y alcance")


FLOTA = (
    _helicoptero("Helimer Palma (AW139)", "Aeropuerto de Palma", 39.5517, 2.7388),
    _helicoptero("Helimer Valencia (AW139)", "Aeropuerto de Valencia", 39.4893, -0.4816),
    _helicoptero("Helimer Reus (AW139)", "Aeropuerto de Reus", 41.1474, 1.1672),
    _salvamar("Salvamar Libertas", "Port Portals", 39.531, 2.566),
    _salvamar("Salvamar Mimosa", "Portocolom", 39.415, 3.270),
    _salvamar("Salvamar Saiph", "Alcúdia", 39.835, 3.140),
    _salvamar("Salvamar Markab", "Ciutadella", 39.995, 3.826),
    _salvamar("Salvamar Antares", "Mahón", 39.873, 4.306),
    _salvamar("Salvamar Naos", "Ibiza", 38.903, 1.448),
    Unidad("Guardamar", "guardamar", "Sant Antoni de Portmany", 38.977, 1.293, 25, 15, 40, 6, sistemas=PROPIO,
           revisar="nombre, velocidad de búsqueda, altura de ojos"),
    Unidad("María Zambrano", "remolcador", "Palma", 39.553, 2.632, 12, 10, 72, 9, sistemas=PROPIO, revisar="todos los datos"),
    # De otros organismos. Las fuentes públicas dicen la isla de las lanchas, no siempre el puerto.
    _lancha("Cruz Roja Ibiza", "Ibiza", 38.908, 1.440),
    _lancha("Cruz Roja Formentera", "La Savina", 38.735, 1.418),
    _lancha("Cruz Roja Menorca", "Maó", 39.878, 4.298),
    Unidad("Cuco (Guardia Civil)", "helicoptero", "Aeropuerto de Palma", 39.5517, 2.7388, 125, 60, 2.5, 150, 15, alistamiento_noche_min=45, organismo="Guardia Civil", revisar="velocidades, autonomía y alistamiento del EC135"),
    # Los CN-235 casi nunca están disponibles: de serie, no. Se activan en Unidades.
    _avion("CN-235 (801 Escuadrón)", "Base aérea de Son Sant Joan", 39.5517, 2.7388, organismo="ARCC Palma", operativa=False, sistemas=(("radar", "si"), ("flir", "si"), ("df", "si"))),
    _avion("SASEMAR 101 (CN-235)", "Aeropuerto de Valencia", 39.4893, -0.4816, operativa=False),
    _avion("SASEMAR 102 (CN-235)", "Aeropuerto de Santiago", 42.8963, -8.4151, operativa=False),
    _avion("SASEMAR 103 (CN-235)", "Aeropuerto de Gran Canaria", 27.9319, -15.3866, operativa=False),
)


def distancia(puntos):
    """Millas a lo largo de una lista de (lat, lon)."""
    p = np.asarray(puntos, float)
    if len(p) < 2:
        return 0.0
    media = np.radians((p[1:, 0] + p[:-1, 0]) / 2)
    return float(np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1]) * np.cos(media)).sum() * 60)


_mallas = {}                # al comparar despliegues se pregunta muchas veces por la misma malla


def _tierra(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    lat, lon = np.ascontiguousarray(np.atleast_1d(lat), float), np.ascontiguousarray(np.atleast_1d(lon), float)
    if lat.size < 2000:
        return np.asarray(get_mask().contains_many(lon, lat)) | sin_agua(lat, lon)
    k = lat.shape, lat.tobytes(), lon.tobytes()
    r = _mallas.get(k)
    if r is None:
        if len(_mallas) > 100:
            _mallas.clear()
        r = _mallas[k] = np.asarray(get_mask().contains_many(lon, lat)) | sin_agua(lat, lon)
    return r.copy()


def _libre(a, b):
    n = max(int(distancia((a, b)) / 0.02), 2)       # más separados, se cuela la punta de un cabo
    t = np.linspace(0, 1, n)
    return not _tierra(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t).any()


PASO = 0.01  # grados
LEJOS = 5    # mn de tierra adentro a partir de las que no hay paso


_rutas = {}                 # las ya calculadas: al comparar despliegues se piden muchas veces las mismas


def rutas_por_mar(origenes, destino):
    """`_rutas_por_mar`, sin repetir las que ya se saben."""
    destino = (float(destino[0]), float(destino[1]))
    faltan = [o for o in dict.fromkeys(map(tuple, origenes)) if (o, destino) not in _rutas]
    if faltan:
        if len(_rutas) > 2000:
            _rutas.clear()
        for o, r in zip(faltan, _rutas_por_mar(faltan, destino)):
            _rutas[o, destino] = r
    return [r and list(r) for r in (_rutas[tuple(o), destino] if (tuple(o), destino) in _rutas else _rutas_por_mar([o], destino)[0] for o in origenes)]


def _rutas_por_mar(origenes, destino):
    """[lista de (lat, lon)] de cada origen al destino sin cruzar tierra, o None si no hay paso.

    Es para estimar la llegada, no para navegar: no conoce sondas, tráfico ni zonas prohibidas.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    from .navegacion import sobran
    salida, pendientes = [None] * len(origenes), []
    for i, o in enumerate(origenes):
        if _libre(o, destino):
            salida[i] = [o, destino]
        else:
            pendientes.append(i)
    if not pendientes:
        return salida
    p = np.array([origenes[i] for i in pendientes] + [destino])
    (la0, lo0), (la1, lo1) = p.min(0) - 0.6, p.max(0) + 0.6
    paso = max(PASO, np.sqrt((la1 - la0) * (lo1 - lo0) / 400_000))
    lats, lons = np.arange(la0, la1, paso), np.arange(lo0, lo1, paso)
    lo, la = np.meshgrid(lons, lats)
    mar = ~_tierra(la.ravel(), lo.ravel()).reshape(la.shape)
    n, m = mar.shape
    ids, coseno = np.arange(n * m).reshape(n, m), np.cos(np.radians(lats.mean()))
    filas, columnas, pesos = [], [], []
    for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = (slice(0, n - di), slice(max(0, -dj), m - max(0, dj)))
        b = (slice(di, n), slice(max(0, dj), m + min(0, dj)))
        ok = mar[a] & mar[b]
        # Que los dos extremos sean mar no basta: el tramo puede cortar un cabo.
        for f in (0.25, 0.5, 0.75):
            ok[ok] = ~_tierra(la[a][ok] + (la[b][ok] - la[a][ok]) * f, lo[a][ok] + (lo[b][ok] - lo[a][ok]) * f)
        filas.append(ids[a][ok])
        columnas.append(ids[b][ok])
        pesos.append(np.full(ok.sum(), np.hypot(di, dj * coseno) * paso * 60))
    grafo = coo_matrix((np.concatenate(pesos), (np.concatenate(filas), np.concatenate(columnas))), (n * m, n * m)).tocsr()

    def cercano(punto, valido):
        d = np.hypot(la - punto[0], (lo - punto[1]) * coseno)
        d[~valido] = np.inf
        return int(d.argmin()), float(d.min() * 60)
    meta, lejos = cercano(destino, mar)
    if lejos > LEJOS:
        return salida
    dist, previo = dijkstra(grafo, directed=False, indices=meta, return_predecessors=True)
    alcanza = np.isfinite(dist).reshape(n, m)
    for i in pendientes:
        nodo, lejos = cercano(origenes[i], alcanza)
        if lejos > LEJOS:
            continue
        nodos = [nodo]
        while nodos[-1] != meta:
            nodos.append(int(previo[nodos[-1]]))
        camino = [(float(la.flat[k]), float(lo.flat[k])) for k in nodos] + [destino]
        # Tensa la cuerda: de cada punto, al más lejano que se vea sin tierra por medio.
        recta, k = [origenes[i], camino[0]], 0
        while k < len(camino) - 1:
            j, salto = k + 1, len(camino) - 1 - k
            while salto:
                if k + salto > j and _libre(camino[k], camino[k + salto]):
                    j = k + salto
                    break
                salto //= 2
            recta.append(camino[j])
            k = j
        salida[i] = sobran(recta, lambda u, v, w: _libre(u, w))
    return salida


def llegadas(unidades, destino):
    """[(ruta, millas, horas de tránsito)] por unidad; None si no puede llegar por mar."""
    mar = iter(rutas_por_mar([(u.lat, u.lon) for u in unidades if not u.aerea], destino))
    salida = []
    for u in unidades:
        ruta = [(u.lat, u.lon), destino] if u.aerea else next(mar)
        millas = distancia(ruta) if ruta else None
        salida.append((ruta, millas, millas / u.velocidad_kt) if ruta else None)
    return salida


def horizonte_mn(altura_m):
    """Distancia al horizonte visible."""
    return 2.08 * float(np.sqrt(altura_m))
