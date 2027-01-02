"""Lo que enseña el mapa sin ningún caso: viento, corriente, ola, radares y boyas de ahora. Siempre la zona entera."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime

import numpy as np
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .. import datos, oleaje, supervivencia
from .capas import Importar, importar
from .plan import _utc

ruta = APIRouter()
CENTRO = 39.4, 2.2         # cada fuente baja los grados enteros de alrededor
MAS = 6                    # grados de más, para todo el Mediterráneo occidental: lo que entra en la zona española viene de fuera
OESTE, ESTE, SUR, NORTE = -5.5, 10.0, 35.25, 44.5
MALLA = 0.125              # la pantalla enseña menos puntos cuanto más lejos
VALE_S = 600
COMUN = 40.9, 1.5          # un punto que ven los dos radares de contraste


def _rejilla():
    lats, lons = np.arange(SUR, NORTE, MALLA), np.arange(OESTE, ESTE, MALLA)
    lo, la = (x.ravel() for x in np.meshgrid(lons, lats))
    from opendrift.readers.reader_global_landmask import get_mask
    mar = ~np.asarray(get_mask().contains_many(lo, la))
    return la[mar], lo[mar]


def _rejilla_guardada():
    return datos._una_vez(("mapa", "mar"), _rejilla, 1e9)


def _ancho(modelo):
    return replace(modelo, margen=modelo.margen + MAS)


def _lista(la, lo, z):
    hay = np.isfinite(z)
    return [[round(float(a), 4), round(float(b), 4), round(float(c.real), 2), round(float(c.imag), 2)]
            for a, b, c in zip(la[hay], lo[hay], z[hay])]


def _en(campo, t, la, lo):
    """Valor en cada punto del mar; NaN fuera de la malla del modelo."""
    z, dentro = np.full(len(la), np.nan, complex), campo.dentro(la, lo)
    u, v = campo.en(t, la[dentro], lo[dentro])
    z[dentro] = u + 1j * v
    return z


def _hora():
    return datos._ahora().replace(minute=0, second=0, microsecond=0)


def _todos(pedidos):
    """Lo que contesten las fuentes; la que falle se queda fuera."""
    with ThreadPoolExecutor(len(pedidos)) as hilos:
        def uno(f):
            try:
                return f()
            except (OSError, datos.SinDatos):
                return None
        return [c for c in hilos.map(uno, pedidos) if c]


def viento():
    t = _hora()
    with ThreadPoolExecutor(16) as hilos:
        la, lo = _rejilla_guardada()
        z, nombres = np.full(len(la), np.nan, complex), []
        # Donde no llega el modelo fino, el siguiente.
        for modelo in (datos.AROME, datos.ARPEGE, datos.ECMWF):
            for c in _todos([lambda: datos.descargar(_ancho(modelo), datos.VIENTO, t, t + datos.HORA, *CENTRO, hilos)]):
                if c.cubre(t) and (pone := np.isnan(z) & np.isfinite(nuevo := _en(c, t, la, lo))).any():
                    z[pone] = nuevo[pone]
                    nombres.append(c.nombre)
            if np.isfinite(z).all():
                break
        if nombres:
            return {"hora": t, "nombre": "; donde no llega, ".join(nombres), "puntos": _lista(la, lo, z)}


def corriente():
    """La media de los modelos que el cálculo combina."""
    t = _hora()
    with ThreadPoolExecutor(16) as hilos:
        campos = _todos([lambda: datos.descargar_wmop(t, t + datos.HORA, *CENTRO, hilos),
                         lambda: datos.descargar_medsea(t, t + datos.HORA, *CENTRO, hilos, MAS),
                         lambda: datos.descargar(_ancho(datos.SMOC), datos.CORRIENTE, t, t + datos.HORA, *CENTRO, hilos)])
    campos = [c for c in campos if c.cubre(t)]
    if campos:
        la, lo = _rejilla_guardada()
        z = np.array([_en(c, t, la, lo) for c in campos])
        cuantos = np.isfinite(z).sum(0)
        z = np.where(cuantos > 0, np.nansum(z, 0) / np.maximum(cuantos, 1), np.nan)
        return {"hora": t, "nombre": ("Media de " if len(campos) > 1 else "") + ", ".join(c.corto if c.corto != "SOCIB" else "SOCIB WMOP" for c in campos),
                "puntos": _lista(la, lo, z)}


def ola():
    t = _hora()
    campos = _todos([lambda: oleaje._mfwam(t, t + datos.HORA, *CENTRO, MAS)])
    if campos and campos[0].cubre(t):
        la, lo = _rejilla_guardada()
        return {"hora": t, "nombre": campos[0].nombre, "puntos": _lista(la, lo, _en(campos[0], t, la, lo))}


def radares():
    t = _hora()
    leidos = _todos([lambda: [datos.descargar_radar(t, t)], lambda: datos.descargar_contrastes(t, t, *COMUN)])
    la, lo = _rejilla_guardada()
    salida = []
    for r in (r for grupo in leidos for r in grupo if r):
        if isinstance(r, datos.Radar):
            horas = [h for h, m in r._medido.items() if np.isfinite(m).any() and h > t - datos.Radar.OLVIDO_H * datos.HORA]
            if not horas:
                continue
            ultima, nombre = max(horas), "Radar HF de Ibiza"
            z = r.medido(ultima, la, lo)
        else:
            horas = [h for h, m in r.medido.items() if np.isfinite(m).any()]
            if not horas:
                continue
            ultima, nombre = max(horas), r.nombre
            i, j = (np.abs(eje[:, None] - x).argmin(0) for eje, x in ((r.lats, la), (r.lons, lo)))
            z = np.where(datos.Campo.dentro(r, la, lo), r.medido[ultima][i, j], np.nan)
        salida.append({"hora": ultima, "nombre": nombre, "puntos": _lista(la, lo, z)})
    return {"hora": t, "nombre": "Corriente medida", "radares": salida} if salida else None


def boyas():
    t = _hora()
    leidas = _todos([lambda: datos.descargar_boyas(t, datos._ahora())])
    olas = _todos([lambda: oleaje._boyas(datos._ahora())])
    if not leidas and not olas:
        return None
    par = lambda medido: None if not medido else {"hora": min(max(medido), datos._ahora()), "u": medido[max(medido)].real, "v": medido[max(medido)].imag}
    salida = [{"nombre": b.nombre, "lat": b.lat, "lon": b.lon, "viento": par(b.viento), "corriente": par(b.corriente), "ola": None}
              for b in (leidas[0] if leidas else [])]
    for nombre, lat, lon, hora, altura in (olas[0] if olas else []):
        cerca = [b for b in salida if abs(b["lat"] - lat) + abs(b["lon"] - lon) < 0.03]
        medida = {"hora": hora, "altura": float(altura)}
        if cerca:
            cerca[0]["ola"] = medida
        else:
            salida.append({"nombre": nombre, "lat": float(lat), "lon": float(lon), "viento": None, "corriente": None, "ola": medida})
    return {"hora": t, "nombre": "Boyas", "boyas": salida}


def agua(t=None):
    """Temperatura de la superficie del mar, a la hora del caso si lo hay. Siempre la zona entera: no dice dónde es."""
    r = supervivencia.agua_malla(t or _hora(), SUR, NORTE, OESTE, ESTE)
    if r:
        hora, lats, lons, z = r
        z, lats, lons = z[::2, ::2], lats[::2], lons[::2]
        return {"hora": hora, "nombre": supervivencia.MEDSEA, "lats": [round(float(x), 4) for x in lats], "lons": [round(float(x), 4) for x in lons],
                "grados": [[None if np.isnan(x) else round(float(x), 1) for x in fila] for fila in z]}


CAPAS = {"viento": viento, "corriente": corriente, "ola": ola, "radares": radares, "boyas": boyas, "agua": agua}


class _Nada(Exception):
    pass


def _iso(x):
    if isinstance(x, datetime):
        return x.isoformat() + "Z"
    if isinstance(x, dict):
        return {k: _iso(v) for k, v in x.items()}
    return [_iso(v) for v in x] if isinstance(x, list) and x and isinstance(x[0], dict) else x


def _costa():
    """Tierra de la zona entera como anillos [[lat, lon]…]: la misma GSHHG con la que el motor decide qué vara."""
    import roaring_landmask as rl
    from shapely import clip_by_rect, wkb
    oeste, sur, este, norte = -2, 36, 7, 43.5
    anillos = []
    for g in wkb.loads(bytes(rl.Shapes.wkb(rl.LandmaskProvider.Gshhg))).geoms:
        a, b, c, d = g.bounds
        if c < oeste or a > este or d < sur or b > norte:
            continue
        corte = clip_by_rect(g, oeste, sur, este, norte).simplify(0.003)
        for p in getattr(corte, "geoms", [corte]):
            if p.geom_type == "Polygon" and p.area > 2e-5:   # islotes de menos de 0,2 km², fuera
                anillos.append([[round(y, 4), round(x, 4)] for x, y in p.exterior.coords])
    return anillos


@ruta.get("/api/costa")
def costa():
    return datos._una_vez(("mapa", "costa"), _costa, 1e9)


@ruta.get("/api/mapa/{capa}")
def ahora(capa: str, hora: datetime | None = None):
    if capa not in CAPAS:
        return JSONResponse({"error": f"No existe la capa «{capa}»"}, 404)

    # Solo la temperatura del mar se pide a otra hora: las demás son de ahora.
    t = _utc(hora).replace(minute=0, second=0, microsecond=0) if hora and capa == "agua" else None

    def leer():
        valor = CAPAS[capa](t) if t else CAPAS[capa]()
        if not valor:
            raise _Nada  # sin guardar: el próximo intento vuelve a pedirla
        return _iso(valor)
    try:
        return datos._una_vez(("mapa", capa, t or _hora()), leer, VALE_S)
    except (_Nada, OSError, datos.SinDatos):
        return JSONResponse({"error": "Ahora mismo no hay datos"}, 503)


@ruta.post("/api/importar")
def importar_capas(p: Importar):
    return importar(p)
