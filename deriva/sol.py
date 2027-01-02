"""Altura y azimut del sol, orto, ocaso y tramos que se hacen mirando al sol (algoritmo de baja precisión del almanaque, error menor de 0,1°)."""
from datetime import datetime, timedelta

import numpy as np

DESLUMBRA_ALTURA, DESLUMBRA_ANGULO = 30, 30     # grados: sol más bajo que eso y a menos de eso de la proa


def sol(t, lat, lon):
    """(altura, azimut) en grados, sin refracción. `t` en UTC."""
    d = (t - datetime(2000, 1, 1, 12)).total_seconds() / 86400
    g, q = np.radians(357.529 + 0.98560028 * d), 280.459 + 0.98564736 * d
    l = np.radians(q + 1.915 * np.sin(g) + 0.020 * np.sin(2 * g))
    e = np.radians(23.439 - 0.00000036 * d)
    ar, dec = np.arctan2(np.cos(e) * np.sin(l), np.cos(l)), np.arcsin(np.sin(e) * np.sin(l))
    h, f = np.radians((280.46061837 + 360.98564736629 * d + lon) % 360) - ar, np.radians(lat)
    altura = np.arcsin(np.sin(f) * np.sin(dec) + np.cos(f) * np.cos(dec) * np.cos(h))
    azimut = np.arctan2(-np.sin(h), np.tan(dec) * np.cos(f) - np.sin(f) * np.cos(h))
    return float(np.degrees(altura)), float(np.degrees(azimut) % 360)


def orto_ocaso(dia, lat, lon):
    """(orto, ocaso) en UTC del día solar que contiene `dia`; None si no hay."""
    medio = datetime(dia.year, dia.month, dia.day, 12) - timedelta(hours=lon / 15)
    alto = lambda t: sol(t, lat, lon)[0] > -0.833
    if not alto(medio):
        return None, None

    def cruce(sentido):
        dentro, fuera = 0.0, 12.0
        if alto(medio + timedelta(hours=sentido * fuera)):
            return None
        while fuera - dentro > 0.005:
            m = (dentro + fuera) / 2
            dentro, fuera = (m, fuera) if alto(medio + timedelta(hours=sentido * m)) else (dentro, m)
        return medio + timedelta(hours=sentido * dentro)
    return cruce(-1), cruce(1)


def de_frente(puntos, desde, hasta):
    """Trozos de la traza con el sol bajo por la proa: [(punto, punto, rumbo, minutos)]. Se recorre a velocidad constante de `desde` a `hasta`."""
    p = np.array(puntos, float)
    norte, este = np.diff(p[:, 0]) * 60, np.diff(p[:, 1]) * 60 * np.cos(np.radians(p[:, 0].mean()))
    largo = np.hypot(norte, este)
    if not largo.sum():
        return []
    horas, salida, t = (hasta - desde).total_seconds() / 3600 * largo / largo.sum(), [], desde
    for a, b, r, h in zip(p, p[1:], np.degrees(np.arctan2(este, norte)) % 360, horas):
        n = max(1, int(np.ceil(h * 6)))             # cada diez minutos se vuelve a mirar el sol
        for i in range(n if h else 0):
            alto, az = sol(t + timedelta(hours=h * (i + .5) / n), *a)
            if 0 < alto < DESLUMBRA_ALTURA and abs((az - r + 180) % 360 - 180) < DESLUMBRA_ANGULO:
                salida.append((tuple(a + (b - a) * i / n), tuple(a + (b - a) * (i + 1) / n), float(r), h * 60 / n))
        t += timedelta(hours=float(h))
    return salida


def aviso_de_frente(trozos):
    """En una línea; vacío si es menos de cinco minutos."""
    minutos, rumbos = sum(x[3] for x in trozos), []
    if minutos < 5:
        return ""
    for r in (x[2] for x in trozos):
        if all(abs((r - o + 180) % 360 - 180) > 10 for o in rumbos):
            rumbos.append(r)
    donde = "los tramos al " + " y al ".join(f"{round(r) % 360:03d}°" for r in rumbos) if len(rumbos) < 3 else "parte de la traza"
    return f"Sol bajo de frente en {donde}, {minutos:.0f} min en total: relevar vigías o modificar la hora"
