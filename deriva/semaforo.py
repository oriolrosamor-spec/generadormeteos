"""Calidad de cada fuente de viento y corriente, y qué conviene usar en este caso.

Los umbrales son supuestos de trabajo, no cifras de un manual: hay que afinarlos con observaciones y casos reales.
"""
from datetime import datetime, timezone

import numpy as np

from .caso import Conjunto, flujo
from .datos import FUENTES, HORA, OBSERVADO, WMOP, ConRadar, Relevo, _ventana, discrepancia
from .geo import a_plano, rumbo
from .objetos import abatimiento_kt, propiedades
from .unidades import _tierra

LUCES = ("mala", "regular", "buena")
MALLA_WMOP, CICLO_WMOP = 0.02, 24
BOYA_MN = 60  # más lejos, la boya ya no dice nada del caso


def _es(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _errores(caso):
    return {"viento": caso.ajustes.error_viento_kt, "corriente": caso.ajustes.error_corriente_kt}


def valorar(caso, campos, experiencia=None):
    """[{magnitud, clave, nombre, luz, motivos, experiencia, usada}]"""
    experiencia, salida = experiencia or {}, []
    t0, t1 = _ventana(caso)
    ahora = min(datetime.now(timezone.utc).replace(tzinfo=None), t1)
    boya, distancia = boya_proxima(caso, campos)
    for magnitud, todos in campos.items():
        if magnitud == OBSERVADO:
            if "radar" in todos:
                salida.append(_valorar_radar(caso, todos["radar"], experiencia.get("radar", "normal"), ahora))
            if "boyas" in todos:
                salida.append(_valorar_boya(boya, distancia, ahora))
            continue
        error = _errores(caso)[magnitud]
        for clave, campo in todos.items():
            modelo, nota = FUENTES[magnitud][clave], experiencia.get(clave, "normal")
            ficha = {"magnitud": magnitud, "clave": clave, "nombre": modelo.nombre if modelo else WMOP, "experiencia": nota,
                     "usada": campo is not None and _usa(getattr(caso, magnitud), campo)}
            salida.append(ficha)
            if campo is None or not campo.cubre(t0):
                ficha |= {"luz": "mala", "motivos": ["No hay datos para este sitio y esta hora"]}
                continue
            nivel, motivos = 2, []
            otros = [d for k, c in todos.items() if k != clave and c and (d := discrepancia(campo, c, caso)) is not None]
            if not otros:
                nivel = 1
                motivos.append("No hay otro modelo con que contrastarla")
            elif min(otros) > error:
                # Lo que la separa de la que más se le parece.
                nivel = 0 if min(otros) > 2 * error else 1
                motivos.append(f"Se aparta al menos {_es(min(otros))} kt de las demás")
            else:
                motivos.append(f"Coincide con otra: {_es(min(otros))} kt de diferencia")
            malla, ciclo = (modelo.malla, modelo.ciclo_h) if modelo else (MALLA_WMOP, CICLO_WMOP)
            edad = (ahora - campo.pasada) / HORA
            if edad > max(12, 2 * ciclo):
                nivel = min(nivel, 1)
                motivos.append(f"Pasada de hace {edad:.0f} h")
            a = np.radians(np.arange(0, 360, 45))
            if malla > 0.05 and _tierra(caso.lat + malla * np.cos(a), caso.lon + malla * np.sin(a) / np.cos(np.radians(caso.lat))).any():
                nivel = min(nivel, 1)
                motivos.append(f"Malla de {malla * 111:.0f} km junto a la costa")
            if magnitud == "viento" and boya and (e := boya.error(campo)):
                # Solo quita el verde: en validacion/README.md, acertar ahora en la boya no anuncia ser luego el mejor.
                nivel = min(nivel, 1) if e[0] > error else nivel
                motivos.append(f"Falla {_es(e[0])} kt en la boya de {boya.nombre} ({e[1]} h)")
            if not campo.cubre(t1):
                motivos.append(f"Llega hasta el {campo.tiempos[-1]:%d/%m %H:%M} UTC")
            if nota == "no_usar":
                motivos.append("Descartada por ti")
            elif nota != "normal":
                nivel = min(max(nivel + (1 if nota == "fiable" else -1), 0), 2)
                motivos.append("Subida por tu experiencia" if nota == "fiable" else "Bajada por tu experiencia")
            ficha |= {"luz": LUCES[nivel], "motivos": motivos}
    return salida


def _partes(fuente):
    return fuente.miembros if isinstance(fuente, Conjunto) else (fuente,)


def _valorar_radar(caso, radar, nota, ahora):
    """El radar mide: se valora por si llega al sitio y por lo reciente que es, no por si coincide con los modelos."""
    ficha = {"magnitud": "corriente", "clave": "radar", "nombre": "Radar HF de Ibiza (medido)", "experiencia": nota,
             "usada": any(isinstance(p, ConRadar) for p in _partes(caso.corriente))}
    if radar is None:
        return ficha | {"luz": "mala", "motivos": ["No se han podido bajar sus datos"]}
    edad = max((ahora - radar.ultima) / HORA, 0)
    nivel, motivos = 2 if edad <= 6 else 1 if edad <= 24 else 0, [f"Última medida hace {edad:.0f} h"]
    if not radar.llega(caso.lat, caso.lon):
        nivel = min(nivel, 1)
        motivos.append("No mide en la posición del caso: solo corrige donde llega")
    if nota == "no_usar":
        motivos.append("Descartado por ti")
    elif nota == "dudosa":
        nivel = max(nivel - 1, 0)
        motivos.append("Corrige la mitad, por tu experiencia")
    return ficha | {"luz": LUCES[nivel], "motivos": motivos}


def boya_proxima(caso, campos):
    """(boya con medidas más próxima al caso, millas) o (None, None)."""
    boyas = [(float(np.hypot(*a_plano(b.lat, b.lon, caso.lat, caso.lon))), b) for b in campos.get(OBSERVADO, {}).get("boyas") or []]
    d, b = min(boyas, key=lambda x: x[0], default=(None, None))
    return (b, d) if b and d <= BOYA_MN else (None, None)


def _valorar_boya(boya, distancia, ahora):
    ficha = {"magnitud": "viento", "clave": "boya", "experiencia": None, "usada": False}
    if boya is None:
        return ficha | {"nombre": "Boyas fijas de SOCIB", "luz": "mala", "motivos": ["Sin medidas cerca de este caso"]}
    z, edad = boya.viento[boya.ultima], max((ahora - boya.ultima) / HORA, 0)
    desde = float(rumbo(-z.real, -z.imag)) % 360
    return ficha | {"nombre": f"Boya de {boya.nombre} (medido)", "luz": LUCES[2 if edad <= 3 else 1 if edad <= 12 else 0],
                    "motivos": [f"{abs(z):.0f} kt del {desde:03.0f}° a las {boya.ultima:%H:%M} UTC, hace {edad:.0f} h", f"A {distancia:.0f} mn del caso",
                                f"Medido a {boya.altura_m:g} m y pasado a 10 m", "Contrasta los modelos: no entra en el cálculo"]}


def _usa(fuente, campo):
    partes = [p.modelo if isinstance(p, ConRadar) else p for p in _partes(fuente)]
    return any(p is campo or isinstance(p, Relevo) and (p.fino is campo or p.largo is campo) for p in partes)


def sugerir(caso, campos, experiencia=None):
    """{'textos', 'combinar'}: qué manda en este objeto y cuánto mueve la zona lo que no coinciden los modelos."""
    a, experiencia = caso.ajustes, experiencia or {}
    t0, t1 = _ventana(caso)
    horas, signo = a.horizontes_h[-1], "-" if a.hacia_atras else "+"
    medio = {}
    for magnitud in ("viento", "corriente"):
        fuente = getattr(caso, magnitud)
        tiempos = [t0 + (t1 - t0) * f for f in np.linspace(0, 1, 13)]
        f = flujo(fuente, tiempos, magnitud == "viento")
        medio[magnitud] = float(np.mean([np.hypot(*f(i, caso.lat, caso.lon)) for i in range(len(tiempos))]))
    separa = {}
    for magnitud, todos in campos.items():
        if magnitud == OBSERVADO:
            continue
        c = [x for k, x in todos.items() if x and experiencia.get(k) != "no_usar"]
        d = [y for i, x in enumerate(c) for z in c[i + 1:] if (y := discrepancia(x, z, caso)) is not None]
        separa[magnitud] = float(np.mean(d)) if d else None
    textos, efecto_viento = [], 0.0
    boya, _ = boya_proxima(caso, campos)
    fallos = [e[0] for k, c in campos.get("viento", {}).items()
              if boya and c and experiencia.get(k) != "no_usar" and (e := boya.error(c))]
    if fallos and min(fallos) > a.error_viento_kt:
        textos.append(f"Ningún modelo clava el viento de la boya de {boya.nombre}: el mejor falla {_es(min(fallos))} kt. "
                      f"Valora subir el error del viento, ahora en {_es(a.error_viento_kt)} kt")
    for objeto in caso.objetos:
        p = propiedades(objeto, a.abatimientos)
        velocidad = max(float(np.hypot(*abatimiento_kt(x, medio["viento"], lado))) for x in p for lado in "LR")
        corriente = medio["corriente"]
        quien = ("mandan por igual la corriente y el viento" if max(velocidad, corriente) < 1.5 * min(velocidad, corriente)
                 else "manda la corriente" if corriente > velocidad else "manda el viento")
        textos.append(f"{objeto[0].upper() + objeto[1:]}: {quien} ({_es(corriente)} kt de corriente y {_es(velocidad)} kt de abatimiento)")
        if separa.get("viento"):
            pendiente = max(np.hypot(x["DWSLOPE"], max(abs(x["CWRSLOPE"]), abs(x["CWLSLOPE"]))) for x in p) / 100
            efecto_viento = max(efecto_viento, pendiente * separa["viento"])
    efectos = []
    if separa.get("corriente"):
        efectos.append(f"{separa['corriente'] * horas:.0f} mn por la corriente")
    if separa.get("viento"):
        efectos.append(f"{efecto_viento * horas:.0f} mn por el viento")
    if efectos:
        textos.append(f"A {signo}{horas:g} h, lo que difieren los modelos puede mover la zona hasta {' y '.join(efectos)}")
    simples = [f.modelo if isinstance(f, ConRadar) else f for f in (caso.viento, caso.corriente)]
    relevos = [f for f in simples if isinstance(f, Relevo) and not f.fino.cubre(t1)]
    textos += [f"{r.fino.corto} hasta el {r.fino.tiempos[-1]:%d/%m %H:%M} UTC y después {r.largo.corto}" for r in relevos]
    if a.hacia_atras and campos:
        textos.append("Hacia atrás, cada hora sale de la pasada más próxima, no de una predicción larga")
    combinar = any(separa.get(m) and separa[m] > e for m, e in _errores(caso).items())
    if separa.get("viento") or separa.get("corriente"):
        ya = any(isinstance(f, Conjunto) for f in (caso.viento, caso.corriente))
        textos.append("Los modelos no coinciden: mejor combinarlos" + (", como en este cálculo" if ya else "") if combinar
                      else "Los modelos coinciden: basta con las fuentes recomendadas")
    return {"textos": textos, "combinar": combinar}
