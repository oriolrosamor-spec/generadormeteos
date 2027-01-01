"""Control de calidad de las medidas, con el método y los códigos de SeaDataNet (Data Quality Control Procedures, v2.0, 2010).

Del manual: los códigos, el orden de las pruebas y las fórmulas de pico y gradiente. El manual solo da umbrales para temperatura y salinidad: los de viento
y corriente son de GARBÍ, y se declaran en el informe. Seguir el método no es una certificación de SeaDataNet.
"""
from datetime import datetime

import numpy as np

BUENO, CASI, DUDOSO, MALO, FALTA = 1, 2, 3, 4, 9
CODIGOS = {BUENO: "Bueno", CASI: "Probablemente bueno", DUDOSO: "Probablemente malo", MALO: "Malo", FALTA: "Sin dato"}
VALEN = (BUENO, CASI)
# En nudos, sobre medias horarias. global: imposible; zona: nunca visto aquí; fijo: horas seguidas con el mismo valor.
UMBRALES = {"viento": {"global": 97.0, "zona": 65.0, "pico": 15.0, "gradiente": 20.0, "fijo": 4},
            "corriente": {"global": 6.0, "zona": 3.0, "pico": 1.0, "gradiente": 1.5, "fijo": 4}}
IGUAL = 1e-4  # nudos: una media horaria de verdad no se repite con esta exactitud
# Aparatos que se sabe que medían mal: (clave, desde, hasta, motivo). Hasta no incluido.
LISTA_GRIS = (("portocolom", datetime(2026, 10, 1), datetime(2026, 11, 1), "fallo del sensor"),)
PRUEBAS = ("lista gris", "intervalo global", "intervalo regional", "pico", "gradiente", "valor fijo")


def revisar(z, que):
    """Códigos de una serie horaria compleja [hora, ...] y cuántas medidas ha señalado cada prueba.

    Pico y gradiente comparan con la hora anterior y la siguiente; si falta alguna, la prueba no se puede hacer y la medida queda en 2."""
    u, n = UMBRALES[que], len(z)
    hay = np.isfinite(z)
    q = np.where(hay, BUENO, FALTA).astype("i1")
    v = np.where(hay, z, np.nan)
    antes, despues = np.full(v.shape, np.nan + 0j), np.full(v.shape, np.nan + 0j)
    antes[1:], despues[:-1] = v[:-1], v[1:]
    completo = np.isfinite(antes) & np.isfinite(despues)
    salto = np.abs(v - (antes + despues) / 2)
    fijo = np.zeros(v.shape, bool)
    igual = np.zeros((n + 1, *v.shape[1:]), bool)
    with np.errstate(invalid="ignore"):
        igual[1:n] = np.abs(v[1:] - v[:-1]) < IGUAL
        seguidas = np.zeros(v.shape, int)
        for i in range(1, n):
            seguidas[i] = np.where(igual[i], seguidas[i - 1] + 1, 0)
        largo = seguidas.copy()
        for i in range(n - 2, -1, -1):
            largo[i] = np.where(igual[i + 1], largo[i + 1], seguidas[i])
        fijo = hay & (largo + 1 >= u["fijo"])
        fallos = {"intervalo global": np.abs(v) > u["global"], "intervalo regional": (np.abs(v) > u["zona"]) & (np.abs(v) <= u["global"]),
                  "pico": completo & (salto - np.abs(despues - antes) / 2 > u["pico"]), "gradiente": completo & (salto > u["gradiente"]), "valor fijo": fijo}
    q[hay & ~completo] = CASI
    q[fallos["intervalo regional"]] = DUDOSO
    for p in ("intervalo global", "pico", "gradiente", "valor fijo"):
        q[fallos[p]] = MALO
    return q, {p: int(x.sum()) for p, x in fallos.items()}


def vetar(q, horas, clave):
    """Pone en 4 lo medido mientras el aparato está en la lista gris. Devuelve cuántas."""
    n = 0
    for c, desde, hasta, _ in LISTA_GRIS:
        if c == clave:
            k = np.array([desde <= t < hasta for t in horas]) & (q != FALTA)
            q[k] = MALO
            n += int(k.sum())
    return n


def limpiar(z, q):
    return np.where(np.isin(q, VALEN), z, np.nan)


def cuentas(q):
    return {c: int((q == c).sum()) for c in CODIGOS}
