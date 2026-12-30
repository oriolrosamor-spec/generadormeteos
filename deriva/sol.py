"""Altura y azimut del sol (algoritmo de baja precisión del almanaque, error menor de 0,1°)."""
from datetime import datetime, timedelta

import numpy as np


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
