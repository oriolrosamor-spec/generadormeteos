"""Qué datos automáticos hay ahora mismo y si han llegado a su hora."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import datos, oleaje

# Horas que puede tener la última pasada sin que sea un retraso: lo que tarda la siguiente más lo que
# suele tardar en llegar (percentil 95 de 2026, ver validacion/d1_puntualidad.py). El de MEDSEA es de un solo día: llegó a las 13:30 UTC.
# Puertos publica las dos pasadas del día juntas, hacia las 00:40 UTC del siguiente.
PLAZO_H = {"arome": 9, "arpege": 11, "ecmwf": 16, "socib": 34, "smoc": 37, "medsea": 39, "sapo": 18, "sapo_copia": 37, "ola_medsea": 39, "mfwam": 25}
MEDIDO_H = {"radar": 6, "boyas": 3, "boyas_puertos": 6, "radar_ebro": 14}
MODELOS = {"viento": {"arome", "arpege", "ecmwf"}, "corriente": {"socib", "medsea", "smoc", "ecmwf"}, "ola": {"sapo", "sapo_copia", "ola_medsea", "mfwam"}}
VALE_S = 600  # segundos que se guarda la respuesta
_guardado = {}


def _open_meteo(modelo):
    pasada, validos = datos._ultima(modelo)
    return pasada, max(validos)


def _socib():
    hoy = datos._ahora().replace(hour=0, minute=0, second=0, microsecond=0)
    for k in range(4):
        dia = hoy - timedelta(days=k)
        if _existe(f"{datos.WMOP_RAIZ}{dia:%Y/%m}/roms_wmop_surface_{dia:%Y%m%d}.nc"):
            return dia, dia + timedelta(hours=72)
    return None


def _sapo(copia=False):
    medio_dia, epoca = timedelta(hours=12), datetime(2020, 1, 1)
    ultima = epoca + (datos._ahora() - epoca) // medio_dia * medio_dia
    for k in range(6):
        pasada = ultima - k * medio_dia
        if _existe(oleaje._sapo_url(pasada, copia)):
            return pasada, pasada + timedelta(hours=72)
    return None


def _existe(url):
    r = datos._sesion().get(url + ".dds", timeout=15)
    if r.status_code >= 500:
        r.raise_for_status()
    return r.status_code == 200


def _medsea(producto=datos.MEDSEA_SERIES[0][0], serie=datos.MEDSEA_SERIES[0][1]):
    _, hasta, dia, _ = datos._una_vez(("copernicus", serie), lambda: datos._versiones(producto, serie))[0]
    return dia, hasta


def _radar():
    r = datos.descargar_radar(datos._ahora(), datos._ahora())
    return (r.ultima, None) if r else None


def _boyas(leer):
    leidas = [b for b in leer(datos._ahora(), datos._ahora()) if b.viento]
    return (max(b.ultima for b in leidas), None) if leidas else None


def _contraste():
    ahora = datos._ahora()
    _, lats, lons = datos.RADARES_CONTRASTE["DeltaEbro"]
    vistos = datos.descargar_contrastes(ahora, ahora, sum(lats) / 2, lons[0] + 0.5)
    return (max(vistos[0].medido), None) if vistos else None


FUENTES = (("arome", "Viento", datos.AROME.nombre, lambda: _open_meteo(datos.AROME)),
           ("arpege", "Viento", datos.ARPEGE.nombre, lambda: _open_meteo(datos.ARPEGE)),
           ("ecmwf", "Viento y corriente", datos.ECMWF.nombre, lambda: _open_meteo(datos.ECMWF)),
           ("boyas", "Viento medido", "Boyas fijas de SOCIB", lambda: _boyas(datos._boyas_socib)),
           ("boyas_puertos", "Viento y corriente medidos", "Boyas de Puertos del Estado", lambda: _boyas(datos._boyas_puertos)),
           ("socib", "Corriente", datos.WMOP, _socib),
           ("medsea", "Corriente", datos.MEDSEA, _medsea),
           ("smoc", "Corriente", datos.SMOC.nombre, lambda: _open_meteo(datos.SMOC)),
           ("radar", "Corriente medida", "Radar HF de Ibiza", _radar),
           ("radar_ebro", "Corriente medida", "Radar HF del Delta del Ebro", _contraste),
           ("sapo", "Ola", oleaje.SAPO, _sapo),
           ("sapo_copia", "Ola", oleaje.SAPO_COPIA, lambda: _sapo(True)),
           ("ola_medsea", "Ola", oleaje.MEDSEA, lambda: _medsea(*oleaje.MEDSEA_SERIE)),
           ("mfwam", "Ola", oleaje.MFWAM.nombre, lambda: _open_meteo(oleaje.MFWAM)))


def _mirar(fuente):
    clave, magnitud, nombre, leer = fuente
    ficha = {"clave": clave, "magnitud": magnitud, "nombre": nombre, "ultima": None, "hasta": None}
    try:
        leido = leer()
    except (OSError, ValueError):
        return ficha | {"luz": "mala", "motivo": "No responde"}
    if not leido:
        return ficha | {"luz": "mala", "motivo": "Sin datos recientes"}
    ultima, hasta = leido
    edad, plazo = max((datos._ahora() - ultima) / datos.HORA, 0), {**PLAZO_H, **MEDIDO_H}[clave]
    luz = "buena" if edad <= plazo else "regular" if edad <= 2 * plazo else "mala"
    motivo = f"{'Última medida' if clave in MEDIDO_H else 'Pasada'} de hace {edad:.0f} h"
    return ficha | {"ultima": ultima, "hasta": hasta, "luz": luz, "motivo": motivo + ("" if luz == "buena" else ": va con retraso")}


def _led(luces, faltan):
    """De las luces de las fuentes a una sola: negro, no responde nada; rojo, falta el viento o la corriente; naranja, falta la ola o
    uno de los dos solo tiene pasadas atrasadas; amarillo, falla alguna fuente con relevo; verde, todo al día."""
    if all(x == "mala" for x in luces.values()):
        return "negro"
    if {"viento", "corriente"} & set(faltan):
        return "rojo"
    if faltan or not all(any(luces[c] == "buena" for c in MODELOS[m]) for m in ("viento", "corriente")):
        return "naranja"
    return "verde" if all(x == "buena" for x in luces.values()) else "amarillo"


def estado():
    """{'mirado', 'led', 'fuentes': [{clave, magnitud, nombre, ultima, hasta, luz, motivo}], 'faltan': [magnitud sin ningún modelo]}"""
    if _guardado and time.monotonic() - _guardado["reloj"] < VALE_S:
        return _guardado["valor"]
    with ThreadPoolExecutor(len(FUENTES)) as hilos:
        fichas = list(hilos.map(_mirar, FUENTES))
    sirve = {f["clave"] for f in fichas if f["luz"] != "mala"}
    faltan = [m for m, claves in MODELOS.items() if not claves & sirve]
    valor = {"mirado": datos._ahora(), "led": _led({f["clave"]: f["luz"] for f in fichas}, faltan), "fuentes": fichas, "faltan": faltan}
    _guardado.update(reloj=time.monotonic(), valor=valor)
    return valor


if __name__ == "__main__":
    for f in estado()["fuentes"]:
        print(f"{f['luz']:8} {f['magnitud']:18} {f['nombre']:36} {f['motivo']}" + (f" · llega al {f['hasta']:%d/%m %H} UTC" if f["hasta"] else ""))
