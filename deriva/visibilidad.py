"""Visibilidad y techo de nubes a las horas de búsqueda, del METAR y el TAF del aeropuerto próximo.

Se piden siempre todos los aeropuertos: no dice dónde es el caso. No se usa ningún modelo: el de UKMO, el único al día con visibilidad,
no acierta la baja (validacion/v1_visibilidad.py).
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import datos
from .unidades import distancia

AEROPUERTOS = {"LEPA": ("Palma", 39.5517, 2.7388), "LEIB": ("Ibiza", 38.8729, 1.3731), "LEMH": ("Mahón", 39.8626, 4.2186),
               "LEVC": ("Valencia", 39.4893, -0.4816), "LERS": ("Reus", 41.1474, 1.1672), "LEBL": ("Barcelona", 41.2971, 2.0785),
               "LEAL": ("Alicante", 38.2822, -0.5582)}
AVWX = "https://aviationweather.gov/api/data/"
NOAA = "https://tgftp.nws.noaa.gov/data/"
CERCA_MN = 40       # más lejos, el aeropuerto no dice nada de la zona
SIN_DATO_MN = 5
ESPERA_S = 12       # los partes a veces tardan: no se hace esperar más
MN = 1852
H = timedelta(hours=1)
_partes_guardados = {}


@dataclass(frozen=True)
class Cielo:
    """Lo que hay a unas horas. `mn` es lo que se usa para el barrido."""
    mn: float
    fuente: str
    techo_ft: float | None = None
    techo_de: str = ""
    avisos: tuple = ()


@dataclass
class Taf:
    desde: datetime
    hasta: datetime
    base: tuple                                    # (metros, techo en pies o None)
    cambios: list = field(default_factory=list)    # (desde, hasta, metros o None, techo, trae nubes)
    ratos: list = field(default_factory=list)      # (desde, hasta, %, metros o None, techo): TEMPO y PROB

    def en(self, t):
        """(metros, techo) que mandan a esa hora. Un BECMG a peor vale desde que empieza; a mejor, desde que acaba."""
        vis, techo = self.base
        for a, b, v, c, nubes in self.cambios:
            if v is not None and t >= (a if v < vis else b):
                vis = v
            if nubes and t >= (a if (c or 1e9) < (techo or 1e9) else b):
                techo = c
        return vis, techo


def _grupo(palabras):
    """(metros o None, techo en pies o None, si dice algo de nubes)"""
    vis = techo = None
    nubes = False
    for p in palabras:
        if p == "CAVOK":
            vis, nubes = 10000, True
        elif re.fullmatch(r"\d{4}(NDV)?", p) and vis is None:
            vis = 10000 if p.startswith("9999") else int(p[:4])
        elif m := re.fullmatch(r"(FEW|SCT|BKN|OVC|VV)(\d{3}).*", p):
            nubes = True
            if m[1] in ("BKN", "OVC", "VV"):
                techo = min(techo or 1e9, int(m[2]) * 100)
        elif p in ("NSC", "NCD", "SKC", "CLR"):
            nubes = True
    return vis, techo, nubes


def _fecha(ddhh, cerca, minuto=0):
    """El día y la hora (0 a 24) más próximos a `cerca`."""
    dia, hora = int(ddhh[:2]), int(ddhh[2:4])
    candidatas = []
    for k in range(-20, 21):
        d = datetime(cerca.year, cerca.month, cerca.day) + timedelta(days=k)
        if d.day == dia:
            candidatas.append(d + timedelta(hours=hora, minutes=minuto))
    return min(candidatas, key=lambda t: abs(t - cerca)) if candidatas else None


def leer_metar(texto, ahora):
    """(aeropuerto, hora, metros, techo) o None."""
    m = re.search(r"\b([A-Z]{4}) (\d{4})(\d{2})Z (.*)", re.sub(r"\s+", " ", texto))
    if not m:
        return None
    vis, techo, _ = _grupo(re.split(r"\b(?:TEMPO|BECMG|NOSIG|RMK)\b", m[4])[0].split())
    hora = _fecha(m[2], ahora, int(m[3]))
    return None if vis is None or hora is None else (m[1], hora, vis, techo)


def leer_taf(texto, ahora):
    """(aeropuerto, Taf) o None."""
    m = re.search(r"\b([A-Z]{4}) \d{6}Z (\d{4})/(\d{4}) (.*)", re.sub(r"\s+", " ", texto))
    if not m or re.search(r"\b(NIL|CNL)\b", m[4]):
        return None
    desde, hasta = _fecha(m[2], ahora), _fecha(m[3], ahora)
    if not desde or not hasta:
        return None
    trozos = re.split(r"\b(?=(?:PROB\d\d|FM\d{6}|BECMG)\b|(?<!PROB30 )(?<!PROB40 )TEMPO\b)", m[4])
    vis, techo, _ = _grupo(trozos[0].split())
    if vis is None:
        return None
    t = Taf(desde, hasta, (vis, techo))
    for trozo in trozos[1:]:
        p = trozo.split()
        vis, techo, nubes = _grupo(p)
        if p[0].startswith("FM"):
            a = _fecha(p[0][2:6], ahora, int(p[0][6:8]))
            t.cambios.append((a, a, vis, techo, nubes))
            continue
        horas = next((x for x in p if re.fullmatch(r"\d{4}/\d{4}", x)), None)
        a, b = (_fecha(x, ahora) for x in horas.split("/")) if horas else (desde, hasta)
        if p[0] == "BECMG":
            t.cambios.append((a, b, vis, techo, nubes))
        else:
            t.ratos.append((a, b, int(p[0][4:]) if p[0].startswith("PROB") else None, vis, techo))
    return m[1], t


def _partes():
    """({aeropuerto: (hora, metros, techo)}, {aeropuerto: Taf}). Guardados 10 minutos; si no contesta nadie, 2."""
    if _partes_guardados and time.monotonic() < _partes_guardados["hasta"]:
        return _partes_guardados["valor"]
    valor = _partes_leer(datos._ahora())
    _partes_guardados.update(valor=valor, hasta=time.monotonic() + (600 if valor[0] or valor[1] else 120))
    return valor


def _partes_leer(ahora):
    def pedir(url):
        r = datos._sesion().get(url, timeout=(5, ESPERA_S))
        r.raise_for_status()
        return r.text
    todos = ",".join(AEROPUERTOS)
    pedidos = {("metar", None): f"{AVWX}metar?ids={todos}&format=raw&hours=2", ("taf", None): f"{AVWX}taf?ids={todos}&format=raw"}
    for a in AEROPUERTOS:
        pedidos["metar", a] = f"{NOAA}observations/metar/stations/{a}.TXT"
        pedidos["taf", a] = f"{NOAA}forecasts/taf/stations/{a}.TXT"
    metar, taf = {}, {}
    hilos = ThreadPoolExecutor(len(pedidos))
    futuros = {hilos.submit(pedir, u): k for k, u in pedidos.items()}
    fin = time.monotonic() + ESPERA_S
    # Dos servidores con lo mismo: basta con que conteste uno.
    pendientes = set(futuros)
    while pendientes and time.monotonic() < fin and not (len(metar) == len(AEROPUERTOS) == len(taf)):
        hechos, pendientes = wait(pendientes, max(fin - time.monotonic(), 0), "FIRST_COMPLETED")
        for f in hechos:
            clase, _ = futuros[f]
            if f.exception():
                continue
            if clase == "metar":
                for linea in f.result().splitlines():
                    m = leer_metar(linea, ahora)
                    if m and m[0] in AEROPUERTOS and m[1] <= ahora + H and (m[0] not in metar or m[1] > metar[m[0]][0]):
                        metar[m[0]] = m[1:]
            else:
                for parte in re.split(r"\n(?=TAF\b)|\n\s*\n", f.result()):
                    x = leer_taf(parte, ahora)
                    if x and x[0] in AEROPUERTOS and (x[0] not in taf or x[1].desde > taf[x[0]].desde):
                        taf[x[0]] = x[1]
    hilos.shutdown(wait=False, cancel_futures=True)
    return metar, taf


def _pasos(t0, t1):
    n = max(int((t1 - t0) / (H / 2)), 1)
    return [t0 + (t1 - t0) * k / n for k in range(n + 1)]


def juntar(t0, t1, lat, lon, metar, taf):
    """El `Cielo` de t0 a t1: lo peor que digan el METAR y el TAF del aeropuerto próximo."""
    partes, avisos = [], []
    lejos, a = min((distancia([(lat, lon), AEROPUERTOS[k][1:]]), k) for k in AEROPUERTOS)
    if lejos <= CERCA_MN:
        nombre = AEROPUERTOS[a][0]
        if a in metar and t0 <= metar[a][0] + 2 * H and t1 >= metar[a][0] - H:
            partes.append((metar[a][1], metar[a][2], f"METAR de {nombre} de las {metar[a][0]:%H:%M}"))
        if a in taf and taf[a].desde <= t0 and t1 <= taf[a].hasta:
            horas = [taf[a].en(t) for t in _pasos(t0, t1)]
            partes.append((min(v for v, _ in horas), min((c for _, c in horas if c), default=None), f"TAF de {nombre}"))
            for r0, r1, prob, v, c in taf[a].ratos:
                dice = [f"visibilidad de {v} m"] if v is not None and v < 5000 else []
                dice += [f"techo a {c} ft"] if c is not None and c < 1500 else []
                if dice and r0 < t1 and r1 > t0:
                    avisos.append(f"TAF de {nombre}: {f'{prob} % de probabilidad de ' if prob else 'de forma intermitente, '}{' y '.join(dice)}, de {r0:%H} a {r1:%H} UTC")
    techo, techo_de = min(((c, de) for _, c, de in partes if c), default=(None, ""))
    if not partes:
        return Cielo(SIN_DATO_MN, "", None, "", (f"Sin METAR ni TAF para esa zona y horas: se suponen {SIN_DATO_MN} mn de visibilidad. Ponla a mano si la sabes",))
    metros, _, de = min(partes, key=lambda x: x[0])
    return Cielo(metros / MN, f"{de}, a {lejos:.0f} mn" + (" (10 km o más)" if metros >= 10000 else ""), techo, techo_de, tuple(avisos))


class Automatica:
    """El cielo de las horas que pida cada unidad."""

    def __init__(self, lat, lon):
        self.lat, self.lon = lat, lon

    def __call__(self, t0, t1):
        ahora = datos._ahora()
        # Los partes de ahora no dicen nada de un caso antiguo ni de pasado mañana.
        partes = _partes() if t1 > ahora - 3 * H and t0 < ahora + 36 * H else ({}, {})
        return juntar(t0, t1, self.lat, self.lon, *partes)
