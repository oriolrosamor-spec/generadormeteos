"""Geometría en un plano local en millas náuticas (x al este, y al norte)."""
import re

import numpy as np

KT = 1852 / 3600  # m/s por nudo


def a_plano(lat, lon, lat0, lon0):
    x = (np.asarray(lon) - lon0) * 60 * np.cos(np.radians(lat0))
    return x, (np.asarray(lat) - lat0) * 60


def a_geo(x, y, lat0, lon0):
    return lat0 + np.asarray(y) / 60, lon0 + np.asarray(x) / (60 * np.cos(np.radians(lat0)))


def componentes(rumbo, velocidad):
    """(este, norte) de un vector que va HACIA `rumbo`."""
    r = np.radians(rumbo)
    return velocidad * np.sin(r), velocidad * np.cos(r)


def rumbo(x, y):
    return float(np.degrees(np.arctan2(x, y)) % 360)


def girar(x, y, eje):
    """Coordenadas (a lo largo, a estribor) respecto a un eje con ese rumbo."""
    s, c = np.sin(np.radians(eje)), np.cos(np.radians(eje))
    x, y = np.asarray(x), np.asarray(y)
    return x * s + y * c, x * c - y * s


def desgirar(largo, traves, eje):
    s, c = np.sin(np.radians(eje)), np.cos(np.radians(eje))
    return largo * s + traves * c, largo * c - traves * s


def leer_coordenada(texto):
    """Acepta 39.55, 39°33,56'N, 39 33.56 N, 002°37'30\"W."""
    t = str(texto).strip().upper().replace(",", ".")
    m = re.fullmatch(
        r"([NSEWO])?\s*([+-]?\d+(?:\.\d+)?)[°º\s-]*(?:(\d+(?:\.\d+)?)['’′\s-]*)?(?:(\d+(?:\.\d+)?)[\"”″\s]*)?([NSEWO])?", t)
    if not m or (m[1] and m[5]):
        raise ValueError(f"Coordenada no reconocida: {texto!r}")
    grados, minutos, segundos = float(m[2]), float(m[3] or 0), float(m[4] or 0)
    if minutos >= 60 or segundos >= 60:
        raise ValueError(f"Minutos o segundos fuera de rango: {texto!r}")
    valor = abs(grados) + minutos / 60 + segundos / 3600
    # «O» es oeste, como en las cartas españolas.
    negativo = m[2].startswith("-") or (m[1] or m[5]) in ("S", "W", "O")
    return -valor if negativo else valor


def texto_posicion(lat, lon):
    def uno(v, ancho, letras):
        decimas = round(abs(v) * 600)
        return f"{decimas // 600:0{ancho}d}°{decimas % 600 / 10:04.1f}'{letras[v < 0]}"
    return f"{uno(lat, 2, 'NS')} {uno(lon, 3, 'EW')}"
