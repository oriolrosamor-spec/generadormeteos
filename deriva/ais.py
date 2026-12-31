"""Barcos con AIS frente a un cálculo hacia atrás: cuáles pasaron por donde pudo estar el objeto, y a esa misma hora.

A cada hora la nube dice dónde pudo estar. Lo que suma un barco es la densidad de la nube en su posición, a lo largo del tiempo: es lo que
pesaría cada uno si hubiera podido caer de cualquiera, a cualquier hora por igual. Señala a quién preguntar; no dice quién fue.
"""
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from .geo import a_geo, a_plano

HUECO_MIN = 60         # sin señal más tiempo, no se supone por dónde fue
CADA_MIN = 5           # con un punto cada tantos minutos basta
PASO_MIN = 10
KT_MAX = 60            # un salto más rápido es un error de posición
COLUMNAS = {
    "id": ("mmsi", "userid", "sourcemmsi", "identificador", "id"),
    "hora": ("rxuxtime", "rxtime", "basedatetime", "timestamp", "datetime", "timestamputc", "timeutc", "fechahora", "fechahorautc", "receivedtime", "lastposupdate", "time", "fecha", "hora"),
    "lat": ("lat", "latitude", "latitud", "y"), "lon": ("lon", "lng", "long", "longitude", "longitud", "x"),
    "nombre": ("shipname", "vesselname", "nombre", "name", "buque", "barco"), "tipo": ("shiptypetext", "typename", "vesseltype", "shiptype", "tipo", "type")}


@dataclass
class Barco:
    id: str
    nombre: str = ""
    tipo: str = ""
    t: np.ndarray = field(default_factory=lambda: np.empty(0))      # segundos UTC, crecientes
    lat: np.ndarray = field(default_factory=lambda: np.empty(0))
    lon: np.ndarray = field(default_factory=lambda: np.empty(0))


def tipo_texto(v):
    """El código de la UIT (R M.1371), en palabras. Lo que ya viene escrito se deja."""
    v = "" if v is None or v != v else str(v).strip()
    try:
        n = int(float(v))
    except ValueError:
        return "" if v.lower() in ("nan", "none", "unknown") else v[:40]
    if n in (30, 31, 32, 33, 34, 35, 36, 37):
        return {30: "Pesquero", 31: "Remolcador", 32: "Remolcador", 33: "Draga", 34: "Buceo", 35: "Militar", 36: "Velero", 37: "Recreo"}[n]
    if n in (50, 51, 52, 53, 54, 55):
        return {50: "Práctico", 51: "Salvamento", 52: "Remolcador", 53: "Servicio de puerto", 54: "Anticontaminación", 55: "Policía"}[n]
    return {4: "Alta velocidad", 6: "Pasaje", 7: "Carga", 8: "Petrolero o quimiquero"}.get(n // 10, "")


# ---------- Leer ----------

def _tabla(datos):
    import pandas as pd
    texto = datos.decode("utf-8-sig", "replace")
    inicio = texto.lstrip()[:1]
    if not inicio:
        raise ValueError("El fichero está vacío")
    if inicio in "{[":
        try:
            filas = json.loads(texto) if inicio == "[" else [json.loads(l) for l in texto.splitlines() if l.strip().startswith("{")]
        except json.JSONDecodeError:
            raise ValueError("El fichero parece JSON, pero está cortado o estropeado") from None
        return pd.DataFrame([f for f in filas if isinstance(f, dict)]), False
    if inicio in "!$\\":
        raise ValueError("Son mensajes NMEA sin descifrar: hace falta el fichero ya descifrado, en CSV o en JSON")
    cabeza = texto.lstrip().split("\n", 1)[0]
    sep = max(";\t,|", key=cabeza.count)
    if not cabeza.count(sep):
        raise ValueError("No parece un CSV: no se encuentran columnas")
    return pd.read_csv(io.StringIO(texto), sep=sep, dtype=str, on_bad_lines="skip"), sep != ","


def _numero(c):
    import pandas as pd
    return pd.to_numeric(c.astype(str).str.strip().str.replace(",", ".", regex=False), errors="coerce")


def _horas(c, zona, avisos):
    """Segundos UTC. Sin zona escrita en el dato, la que diga quien carga el fichero."""
    import pandas as pd
    s = c.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    if s.str.fullmatch(r"\d{9,10}").mean() > 0.9:
        return pd.to_numeric(s, errors="coerce").to_numpy(float)
    if s.str.fullmatch(r"\d{13}").mean() > 0.9:
        return pd.to_numeric(s, errors="coerce").to_numpy(float) / 1000
    if s.str.fullmatch(r"\d{14}").mean() > 0.9:        # AIS-catcher: 20261231195500, siempre UTC
        t, con_zona = pd.to_datetime(s, format="%Y%m%d%H%M%S", errors="coerce"), True
    else:
        con_zona = s.str.contains(r"(?:Z|UTC|[+-]\d\d:?\d\d)$", regex=True).mean() > 0.9
        partes = s.str.extract(r"^(\d{1,2})[/.-](\d{1,2})[/.-]\d{4}").astype(float)
        dia_primero = True
        if partes[0].notna().mean() > 0.5:
            if partes[1].max() > 12 and partes[0].max() <= 12:
                dia_primero = False
            elif partes[0].max() <= 12:
                avisos.append("Las fechas del fichero se han leído como día/mes/año")
        else:
            dia_primero = False
        t = pd.to_datetime(s.str.replace(" UTC", "Z", regex=False), errors="coerce", dayfirst=dia_primero, format="mixed", utc=con_zona)
        if con_zona:
            t = t.dt.tz_localize(None)
    if not con_zona and zona == "local":
        t = t.dt.tz_localize(ZoneInfo("Europe/Madrid"), ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC").dt.tz_localize(None)
    return ((t - pd.Timestamp(1970, 1, 1)) / pd.Timedelta(seconds=1)).to_numpy(float)


def leer(datos, zona="utc", desde=None, hasta=None, caja=None):
    """([Barco], avisos). `caja`: (sur, norte, oeste, este); se queda quien la pise alguna vez entre las dos horas, con toda su traza."""
    import pandas as pd
    tabla, avisos = _tabla(datos)[0], []
    llano = {"".join(x for x in str(c).lower() if x.isalnum()): c for c in tabla.columns}
    col = {k: next((llano[n] for n in nombres if n in llano), None) for k, nombres in COLUMNAS.items()}
    # Fecha y hora en dos columnas.
    if "fecha" in llano and "hora" in llano and col["hora"] in (llano["fecha"], llano["hora"]):
        tabla["_hora"] = tabla[llano["fecha"]].astype(str) + " " + tabla[llano["hora"]].astype(str)
        col["hora"] = "_hora"
    faltan = [n for k, n in (("id", "identificador (MMSI)"), ("hora", "hora"), ("lat", "latitud"), ("lon", "longitud")) if col[k] is None]
    if faltan:
        raise ValueError(f"Al fichero le falta: {', '.join(faltan)}. Columnas que trae: {', '.join(map(str, tabla.columns[:12]))}")
    ident = tabla[col["id"]].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    d = pd.DataFrame({"id": ident, "t": _horas(tabla[col["hora"]], zona, avisos), "lat": _numero(tabla[col["lat"]]), "lon": _numero(tabla[col["lon"]])})
    # El nombre suele venir en otros mensajes, sin posición.
    fijo = {}
    for k in ("nombre", "tipo"):
        if col[k] is not None:
            v = pd.DataFrame({"id": ident, "v": tabla[col[k]]}).dropna()
            v = v[v.v.astype(str).str.strip().ne("")]
            fijo[k] = v.groupby("id").v.agg(lambda x: x.mode().iloc[0]).to_dict()
    bien = d.t.notna() & d.lat.between(-90, 90) & d.lon.between(-180, 180) & ~((d.lat == 0) & (d.lon == 0))
    # Estaciones de tierra y ayudas a la navegación: no son barcos.
    bien &= ~(d.id.str.zfill(9).str.startswith(("00", "99")) & d.id.str.fullmatch(r"\d{7,9}")) | d.id.str.startswith("INV")
    con_pos = tabla[col["lat"]].notna() & tabla[col["lon"]].notna()
    malas = int((con_pos & d.t.isna()).sum())
    if malas:
        avisos.append(f"{malas} filas sin hora legible: no se han usado")
    d = d[bien]
    if d.empty:
        raise ValueError("No hay ninguna posición con hora en el fichero")
    ini, fin = float(d.t.min()), float(d.t.max())
    if desde is not None:
        d = d[(d.t >= desde - 3600) & (d.t <= hasta + 3600)]
    if d.empty:
        raise ValueError(f"El fichero va del {_dia(ini)} al {_dia(fin)} UTC: no coincide con las horas del cálculo")
    barcos = []
    for i, g in d.sort_values("t").groupby("id", sort=False):
        if caja and not (g.lat.between(caja[0], caja[1]) & g.lon.between(caja[2], caja[3])).any():
            continue
        t, la, lo = (g[k].to_numpy(float) for k in ("t", "lat", "lon"))
        k = _limpia(t, la, lo)
        barcos.append(Barco(str(i)[:20], str(fijo.get("nombre", {}).get(i, "")).strip()[:40], tipo_texto(fijo.get("tipo", {}).get(i)), t[k], la[k], lo[k]))
    if desde is not None:
        if d.t.min() > desde + 3600:
            avisos.append(f"El fichero empieza el {_dia(d.t.min())} UTC: de antes no se puede decir nada")
        if d.t.max() < hasta - 3600:
            avisos.append(f"El fichero termina el {_dia(d.t.max())} UTC: de después no se puede decir nada")
    return barcos, avisos, int(d.id.nunique())


def _dia(s):
    return f"{datetime(1970, 1, 1) + timedelta(seconds=float(s)):%d/%m/%Y %H:%M}"


def _limpia(t, la, lo):
    """Un punto cada CADA_MIN, sin los saltos imposibles."""
    quedan, ultimo, fuera = [], None, 0
    for i in range(len(t)):
        if ultimo is not None:
            dt = t[i] - t[ultimo]
            if dt < CADA_MIN * 60 and i < len(t) - 1:
                continue
            if dt <= 0:
                continue
            mn = np.hypot(la[i] - la[ultimo], (lo[i] - lo[ultimo]) * np.cos(np.radians(la[i]))) * 60
            # Tres saltos seguidos: el malo era el de antes.
            if mn / (dt / 3600) > KT_MAX and mn > 1 and fuera < 3:
                fuera += 1
                continue
        quedan.append(i)
        ultimo, fuera = i, 0
    return np.array(quedan, int)


# ---------- Cruzar ----------

def _donde(b, t):
    """Posición a las horas `t`. NaN si no hay señal lo bastante cerca."""
    if len(b.t) < 2:
        la = np.where(np.abs(t - b.t[0]) <= PASO_MIN * 60, b.lat[0], np.nan) if len(b.t) else np.full(len(t), np.nan)
        return la, np.where(np.isnan(la), np.nan, b.lon[0] if len(b.t) else np.nan)
    j = np.clip(np.searchsorted(b.t, t), 1, len(b.t) - 1)
    vale = (t >= b.t[0]) & (t <= b.t[-1]) & (b.t[j] - b.t[j - 1] <= HUECO_MIN * 60)
    return tuple(np.where(vale, np.interp(t, b.t, v), np.nan) for v in (b.lat, b.lon))


def _nucleo(x, y, px, py):
    """Densidad por mn² en (px, py) de la nube de puntos (x, y): núcleo gaussiano con la forma de la nube."""
    c = np.cov(x, y) * len(x) ** (-1 / 3) + np.eye(2) * 0.15 ** 2
    inv, k = np.linalg.inv(c), 1 / (2 * np.pi * np.sqrt(np.linalg.det(c)))
    dx, dy = px[:, None] - x, py[:, None] - y
    return k * np.exp(-0.5 * (inv[0, 0] * dx ** 2 + 2 * inv[0, 1] * dx * dy + inv[1, 1] * dy ** 2)).mean(1)


def cruzar(barcos, t0, horas, lat, lon, desde_h=0.0, hasta_h=None):
    """[dict] de más a menos coincidencia. `lat`, `lon`: [hora, partícula], a `horas` hacia atrás desde `t0` (UTC, sin zona).
    `desde_h`, `hasta_h`: entre qué horas pudo caer al agua."""
    horas, lat, lon = (np.asarray(v, float) for v in (horas, lat, lon))
    hasta_h = float(horas[-1]) if hasta_h is None else min(hasta_h, float(horas[-1]))
    if not 0 <= desde_h < hasta_h:
        raise ValueError("Las horas en el agua no están en orden, o pasan de lo calculado")
    base = (t0 - datetime(1970, 1, 1)).total_seconds()
    n = max(int(np.ceil((hasta_h - desde_h) * 60 / PASO_MIN)), 1)
    paso = (hasta_h - desde_h) / n
    hs = desde_h + (np.arange(n) + 0.5) * paso
    t = base - hs * 3600
    pos = [_donde(b, t) for b in barcos]
    la = np.array([p[0] for p in pos]).reshape(len(barcos), n)
    lo = np.array([p[1] for p in pos]).reshape(len(barcos), n)
    dens, nivel = np.zeros((len(barcos), n)), np.ones((len(barcos), n))
    for k, h in enumerate(hs):
        hay = np.flatnonzero(~np.isnan(la[:, k]))
        if not len(hay):
            continue
        j = int(np.clip(np.searchsorted(horas, h), 1, len(horas) - 1))
        f = (h - horas[j - 1]) / (horas[j] - horas[j - 1])
        a, o = (m[j - 1] * (1 - f) + m[j] * f for m in (lat, lon))
        a0, o0 = float(np.median(a)), float(np.median(o))
        x, y = a_plano(a, o, a0, o0)
        px, py = a_plano(la[hay, k], lo[hay, k], a0, o0)
        d = _nucleo(x, y, px, py)
        dens[hay, k], suya = d, np.sort(_nucleo(x, y, x, y))
        # Parte de la nube que está en sitios más probables que ese: 0,5 es el borde del 50 %.
        nivel[hay, k] = 1 - np.searchsorted(suya, d) / len(suya)
    salida = []
    for i, b in enumerate(barcos):
        dentro = nivel[i] <= 0.9
        if not (nivel[i] <= 0.98).any():
            continue
        k = int(dens[i].argmax())
        ve = ~np.isnan(la[i])
        mn = np.hypot(np.diff(la[i]), np.diff(lo[i]) * np.cos(np.radians(la[i][:-1]))) * 60 / paso
        cerca = dentro if dentro.sum() > 2 else nivel[i] <= 0.98
        vel = mn[(cerca[:-1] & cerca[1:]) & ~np.isnan(mn)]
        salida.append({"id": b.id, "nombre": b.nombre, "tipo": b.tipo, "suma": float(dens[i].sum() * paso), "nivel": float(nivel[i, k]), "hace_h": float(hs[k]),
                       "lat": float(la[i, k]), "lon": float(lo[i, k]), "dentro_h": float(dentro.sum() * paso), "parado": bool(len(vel) and np.median(vel) < 0.5),
                       "huecos": _huecos(b, base, desde_h, hasta_h, hs, nivel[i]),
                       "traza": [[float(base - h * 3600), round(float(p), 4), round(float(q), 4)] for h, p, q, v in zip(hs[::-1], la[i][::-1], lo[i][::-1], ve[::-1]) if v]})
    salida.sort(key=lambda s: -s["suma"])
    mejor = salida[0]["suma"] if salida else 1
    for s in salida:
        s["relativa"] = s["suma"] / mejor
    return salida


def _huecos(b, base, desde_h, hasta_h, hs, nivel):
    """[(hace, hace)] sin señal, si al perderla o al recuperarla podía estar en la zona."""
    r = []
    for i in np.flatnonzero(np.diff(b.t) > HUECO_MIN * 60):
        a, z = (base - b.t[i]) / 3600, (base - b.t[i + 1]) / 3600
        if a < desde_h or z > hasta_h:
            continue
        borde = nivel[[int(np.abs(hs - (a + 0.1)).argmin()), int(np.abs(hs - (z - 0.1)).argmin())]]
        if (borde <= 0.9).any():
            r.append((float(a), float(max(z, 0))))
    return r


# ---------- Barcos inventados, para probar ----------

def inventados(t0, horas, lat, lon, cuantos=40, semilla=1):
    """Tráfico de mentira alrededor de la nube. El primero pasa a propósito por ella."""
    from opendrift.readers.reader_global_landmask import get_mask
    rng, horas = np.random.default_rng(semilla), np.asarray(horas, float)
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    base, fin = (t0 - datetime(1970, 1, 1)).total_seconds(), float(horas[-1])
    la0, lo0 = float(np.median(lat)), float(np.median(lon))
    lejos = max(float(np.hypot(*a_plano(lat[-1], lon[-1], la0, lo0)).max()), 25)
    barcos, tipos = [], ("Carga", "Pasaje", "Pesquero", "Recreo", "Velero", "Petrolero o quimiquero")
    for i in range(cuantos):
        tipo = tipos[i % len(tipos)]
        kt = {"Carga": 13, "Pasaje": 21, "Pesquero": 4, "Recreo": 9, "Velero": 5}.get(tipo, 12) * rng.uniform(0.8, 1.2)
        if i == 0:
            h = min(18.0, fin * 0.6)
            j, p = int(np.abs(horas - h).argmin()), int(rng.integers(lat.shape[1]))
            x, y = (float(v) for v in a_plano(np.median(lat[j]) * .7 + lat[j, p] * .3, np.median(lon[j]) * .7 + lon[j, p] * .3, la0, lo0))
        else:
            h, (x, y) = float(rng.uniform(0, fin)), rng.uniform(-lejos, lejos, 2)
        r, dura = rng.uniform(0, 2 * np.pi), min(2.2 * lejos / kt, 30)
        s = np.arange(max(h - dura / 2, 0), min(h + dura / 2, fin), CADA_MIN / 60)[::-1]
        if len(s) < 3:
            continue
        giro = np.cumsum(rng.normal(0, 0.02, len(s)))
        av = (h - s) * kt
        a, o = a_geo(x + av * np.sin(r + giro * 0.3), y + av * np.cos(r + giro * 0.3), la0, lo0)
        # Hasta que toca tierra, por los dos lados.
        en_tierra, medio = np.asarray(get_mask().contains_many(o, a)), int(np.abs(s - h).argmin())
        if en_tierra[medio]:
            continue
        antes, despues = np.flatnonzero(en_tierra[:medio]), np.flatnonzero(en_tierra[medio:])
        mar = slice(antes[-1] + 1 if len(antes) else 0, medio + despues[0] if len(despues) else None)
        s, a, o = s[mar], a[mar], o[mar]
        if len(s) < 3:
            continue
        k = np.ones(len(s), bool)
        if i % 9 == 4 and len(s) > 60:
            k[len(s) // 3:len(s) // 3 + 25] = False       # alguno se queda sin señal un par de horas
        barcos.append(Barco(f"INV{i + 1:03d}", f"INVENTADO {i + 1:02d}", tipo, base - s[k] * 3600, a[k], o[k]))
    return barcos
