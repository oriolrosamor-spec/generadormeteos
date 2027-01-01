"""Calidad de cada fuente de viento y corriente, y qué conviene usar en este caso.

Calibrado con boyas reales (ver validacion/README.md): cada color es un porcentaje de acierto.
"""
from datetime import datetime, timezone

import numpy as np

from .caso import Conjunto, flujo
from .datos import FUENTES, HORA, NOMBRES, OBSERVADO, ConRadar, Relevo, _ventana, discrepancia
from .geo import a_plano, rumbo
from .objetos import abatimiento_kt, propiedades
from .unidades import _tierra

LUCES = ("mala", "regular", "buena")
MALLAS, CICLO_PROPIAS = {"socib": 0.02, "medsea": 1 / 24}, 24
# Veces de cada 100 que la corriente falla 0,3 kt o menos, según lo que se aparta (kt, tope de cada escalón).
ACIERTO = {"modelos": ((0.3, 50), (0.4, 38), (np.inf, 24)),                      # un modelo, por lo que difiere de otro
           "medsea": ((0.3, 62), (0.4, 58), (0.6, 41), (np.inf, 28)),               # MEDSEA, por lo que difiere de SOCIB o de otro
           "modelo_radar": ((0.2, 72), (0.3, 59), (0.4, 47), (np.inf, 28)),      # un modelo, por su desvío del radar en 24 h
           "radar": ((0.2, 75), (0.3, 73), (0.4, 71), (np.inf, 58))}             # el modelo ya corregido con el radar
ACIERTO_MEDIO = 37     # un modelo sin nada con que contrastarlo
# Veces de cada 100 que el viento falla 5 kt o menos, según lo que difiere del modelo más distinto (tope, kt) y lo que
# ha fallado en la boya próxima en las 6 h anteriores: sin boya, menos de 3 kt, de 3 a 5 y más.
ACIERTO_VIENTO = ((3, (79, 83, 77, 68)), (4, (65, 70, 64, 58)), (5, (53, 60, 54, 47)), (7, (42, 47, 43, 37)), (np.inf, (30, 32, 26, 26)))
ACIERTO_VIENTO_MEDIO = 56
BUENA, REGULAR = 60, 40
BOYA_CORRIENTE_MN = 25  # la corriente cambia en menos distancia que el viento
BOYA_MN = 60  # más lejos, la boya ya no dice nada del caso


def _es(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _errores(caso):
    return {"viento": caso.ajustes.error_viento_kt, "corriente": caso.ajustes.error_corriente_kt}


def _acierto(tabla, desvio):
    return next(a for tope, a in ACIERTO[tabla] if desvio <= tope)


def _nivel(acierto):
    return 2 if acierto >= BUENA else 1 if acierto >= REGULAR else 0


def _valorar_corriente(caso, clave, campo, todos, radar):
    """(acierto esperado en %, motivo) de un modelo de corriente: manda el radar y, si no llega, otro modelo."""
    if radar and (d := radar.desvio(campo, *caso.centro)) is not None:
        return _acierto("modelo_radar", d), f"Se ha apartado {_es(d)} kt del radar en 24 h"
    otros = {k: d for k, c in todos.items() if k != clave and c and (d := discrepancia(campo, c, caso)) is not None}
    if not otros:
        return ACIERTO_MEDIO, "No hay otro modelo con que contrastarla"
    # La calibración es por parejas: si está la otra, se usa esa.
    d = otros.get({"socib": "smoc", "smoc": "socib", "medsea": "socib"}.get(clave), min(otros.values()))
    return _acierto("medsea" if clave == "medsea" else "modelos", d), f"Difiere {_es(d)} kt de otro modelo"


def _valorar_viento(campo, otros, boya):
    """(acierto esperado en %, motivos) de un modelo de viento, por lo que difiere de los demás y lo que falla en la boya."""
    e = boya.error(campo) if boya else None
    motivos = [f"Falla {_es(e[0])} kt en la boya de {boya.nombre} ({e[1]} h)"] if e else []
    if not otros:
        return ACIERTO_VIENTO_MEDIO, ["No hay otro modelo con que contrastarlo"] + motivos
    d = max(otros)
    fila = next(f for tope, f in ACIERTO_VIENTO if d <= tope)
    return fila[0 if e is None else 1 + int(np.digitize(e[0], (3, 5)))], [f"Difiere {_es(d)} kt del modelo más distinto"] + motivos


def valorar(caso, campos, experiencia=None):
    """[{magnitud, clave, nombre, luz, motivos, experiencia, usada, acierto (en %)}]"""
    experiencia, salida = experiencia or {}, []
    t0, t1 = _ventana(caso)
    ahora = min(datetime.now(timezone.utc).replace(tzinfo=None), t1)
    boya, distancia = boya_proxima(caso, campos)
    radar = campos.get(OBSERVADO, {}).get("radar")
    for magnitud, todos in campos.items():
        if magnitud == OBSERVADO:
            if "radar" in todos:
                salida.append(_valorar_radar(caso, todos["radar"], experiencia.get("radar", "normal"), ahora))
            salida += _valorar_medidas(caso, campos, ahora)
            if "boyas" in todos and "viento" in campos and (boya or not todos["boyas"]):  # si hay boyas pero lejos, no se dice nada
                salida.append(_valorar_boya(boya, distancia, ahora))
            continue
        for clave, campo in todos.items():
            modelo, nota = FUENTES[magnitud][clave], experiencia.get(clave, "normal")
            ficha = {"magnitud": magnitud, "clave": clave, "nombre": campo.nombre if campo else modelo.nombre if modelo else NOMBRES[clave], "experiencia": nota,
                     "usada": campo is not None and _usa(getattr(caso, magnitud), campo)}
            salida.append(ficha)
            if campo is None or not campo.cubre(t0):
                ficha |= {"luz": "mala", "motivos": ["No hay datos para este sitio y esta hora"]}
                continue
            if magnitud == "corriente":
                ficha["acierto"], motivo = _valorar_corriente(caso, clave, campo, todos, radar)
                motivos = [motivo]
            else:
                otros = [d for k, c in todos.items() if k != clave and c and (d := discrepancia(campo, c, caso)) is not None]
                ficha["acierto"], motivos = _valorar_viento(campo, otros, boya)
            nivel = _nivel(ficha["acierto"])
            malla, ciclo = (modelo.malla, modelo.ciclo_h) if modelo else (MALLAS[clave], CICLO_PROPIAS)
            edad = (ahora - campo.pasada) / HORA
            # Hasta 48 h de previsión, la corriente no falla más: comprobado con las boyas.
            if edad > (48 if magnitud == "corriente" else max(12, 2 * ciclo)):
                nivel = min(nivel, 1)
                motivos.append(f"Pasada de hace {edad:.0f} h")
            a = np.radians(np.arange(0, 360, 45))
            if malla > 0.05 and _tierra(caso.centro[0] + malla * np.cos(a), caso.centro[1] + malla * np.sin(a) / np.cos(np.radians(caso.centro[0]))).any():
                nivel = min(nivel, 1)
                motivos.append(f"Malla de {malla * 111:.0f} km junto a la costa")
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
    """El radar mide: cuenta si llega al sitio, si es reciente y cuánto ha tenido que corregir al modelo."""
    ficha = {"magnitud": "corriente", "clave": "radar", "nombre": "Radar HF de Ibiza (medido)", "experiencia": nota,
             "usada": any(isinstance(p, ConRadar) for p in _partes(caso.corriente))}
    if radar is None:
        return ficha | {"luz": "mala", "motivos": ["No se han podido bajar sus datos"]}
    edad = max((ahora - radar.ultima) / HORA, 0)
    nivel, motivos = 2 if edad <= 6 else 1 if edad <= 24 else 0, [f"Última medida hace {edad:.0f} h"]
    corregido = next((p.modelo for p in _partes(caso.corriente) if isinstance(p, ConRadar)), None)
    if not radar.llega(*caso.centro):
        nivel = min(nivel, 1)
        motivos.append("No mide en la posición del caso: solo corrige donde llega")
    elif nota == "normal" and nivel == 2 and corregido and (d := radar.desvio(corregido, *caso.centro)) is not None:
        ficha["acierto"] = _acierto("radar", d)
        nivel = _nivel(ficha["acierto"])
        motivos.append(f"Corrige {_es(d)} kt al modelo")
    if nota == "no_usar":
        motivos.append("Descartado por ti")
    elif nota == "dudosa":
        nivel = max(nivel - 1, 0)
        motivos.append("Corrige la mitad, por tu experiencia")
    return ficha | {"luz": LUCES[nivel], "motivos": motivos}


def boya_proxima(caso, campos):
    """(boya con medidas más próxima al caso, millas) o (None, None)."""
    boyas = [(float(np.hypot(*a_plano(b.lat, b.lon, *caso.centro))), b) for b in campos.get(OBSERVADO, {}).get("boyas") or [] if b.viento]
    d, b = min(boyas, key=lambda x: x[0], default=(None, None))
    return (b, d) if b and d <= BOYA_MN else (None, None)


def _valorar_medidas(caso, campos, ahora):
    """Corriente medida cerca que solo contrasta: los radares que tienen el caso dentro y la boya más próxima."""
    if "corriente" not in campos:
        return []
    vistos, medidas = campos.get(OBSERVADO, {}), []
    for r in vistos.get("contrastes") or []:
        medidas.append((f"{r.nombre} (medido)", "radar_contraste", r.serie(*caso.centro), caso.centro, []))
    cerca = [(float(np.hypot(*a_plano(b.lat, b.lon, *caso.centro))), b) for b in vistos.get("boyas") or [] if b.corriente]
    d, b = min(cerca, key=lambda x: x[0], default=(None, None))
    if b and d <= BOYA_CORRIENTE_MN:
        medidas.append((f"Boya de {b.nombre} (corriente medida)", "boya_corriente", b.corriente, (b.lat, b.lon), [f"A {d:.0f} mn del caso, a 3 m de profundidad"]))
    salida = []
    for nombre, clave, serie, sitio, notas in medidas:
        ficha = {"magnitud": "corriente", "clave": clave, "nombre": nombre, "experiencia": None, "usada": False}
        if not serie:
            salida.append(ficha | {"luz": "mala", "motivos": ["No mide en la posición del caso"]})
            continue
        ultima = max(serie)
        edad, z = max((ahora - ultima) / HORA, 0), serie[ultima]
        fallos = []
        for campo in campos["corriente"].values():
            f = [abs(complex(*(x[0] for x in campo.en(t, *sitio))) - m) for t, m in serie.items() if campo.cubre(t)] if campo and campo.dentro(*sitio) else []
            if f:
                fallos.append(f"{campo.corto} {_es(float(np.median(f)))}")
        salida.append(ficha | {"luz": LUCES[1 if edad <= 12 else 0],  # nunca verde: un punto o un radar poco comprobado
                               "motivos": [f"{_es(abs(z))} kt hacia el {float(rumbo(z.real, z.imag)) % 360:03.0f}° a las {ultima:%H:%M} UTC, hace {edad:.0f} h", *notas,
                                           *(["Se apartan de lo medido, en kt: " + ", ".join(fallos)] if fallos else []),
                                           "Contrasta los modelos: no entra en el cálculo"]})
    return salida


def _valorar_boya(boya, distancia, ahora):
    ficha = {"magnitud": "viento", "clave": "boya", "experiencia": None, "usada": False}
    if boya is None:
        return ficha | {"nombre": "Boyas fijas", "luz": "mala", "motivos": ["No se han podido leer"]}
    z, edad = boya.viento[boya.ultima], max((ahora - boya.ultima) / HORA, 0)
    desde = float(rumbo(-z.real, -z.imag)) % 360
    return ficha | {"nombre": f"Boya de {boya.nombre} (medido)", "luz": LUCES[2 if edad <= 3 else 1 if edad <= 12 else 0],
                    "motivos": [f"{abs(z):.0f} kt del {desde:03.0f}° a las {boya.ultima:%H:%M} UTC, hace {edad:.0f} h", f"A {distancia:.0f} mn del caso",
                                f"Medido a {boya.altura_m:g} m y pasado a 10 m", "Contrasta los modelos: no entra en el cálculo"]}


def _usa(fuente, campo):
    partes = [p.modelo if isinstance(p, ConRadar) else p for p in _partes(fuente)]
    mismo = lambda p: p is campo or not isinstance(p, Relevo) and (getattr(p, "nombre", None), getattr(p, "pasada", None)) == (campo.nombre, campo.pasada)
    return any(mismo(p) or isinstance(p, Relevo) and (p.fino is campo or p.largo is campo) for p in partes)


def sugerir(caso, campos, experiencia=None):
    """{'textos', 'combinar': si queda algo que convenga combinar}: qué manda en este objeto y cuánto mueve la zona lo que no coinciden los modelos."""
    a, experiencia = caso.ajustes, experiencia or {}
    t0, t1 = _ventana(caso)
    horas, signo = a.horizontes_h[-1], "-" if a.hacia_atras else "+"
    medio = {}
    for magnitud in ("viento", "corriente"):
        fuente = getattr(caso, magnitud)
        tiempos = [t0 + (t1 - t0) * f for f in np.linspace(0, 1, 13)]
        f = flujo(fuente, tiempos, magnitud == "viento")
        medio[magnitud] = float(np.mean([np.hypot(*f(i, *caso.centro)) for i in range(len(tiempos))]))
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
    if fallos and min(fallos) > 2 * a.error_viento_kt:  # le pasa a una de cada diez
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
    distintos = [m for m, e in _errores(caso).items() if separa.get(m) and separa[m] > e]
    sueltos = [m for m in distintos if not isinstance(getattr(caso, m), Conjunto)]
    if separa.get("viento") or separa.get("corriente"):
        textos.append(f"Los modelos de {' y de '.join(sueltos)} no coinciden: mejor combinarlos" if sueltos
                      else f"Los modelos de {' y de '.join(distintos)} no coinciden: ya van combinados" if distintos
                      else "Los modelos coinciden")
    return {"textos": textos, "combinar": bool(sueltos)}
