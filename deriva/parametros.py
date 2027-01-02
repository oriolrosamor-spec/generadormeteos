"""Qué parámetros convienen en este caso y por qué. Lo que el operador pone a mano se respeta y se marca frente a lo recomendado.

Son reglas fijas, sacadas de la validación con boyas (validacion/README.md) y del Manual SAR, no de un modelo de lenguaje.
"""
import re
from dataclasses import replace
from datetime import datetime, timezone
from math import ceil

import numpy as np

from .caso import ERROR_NAVEGACION, Ajustes, a_utc, con_horizontes
from .datos import HORA, bajar, discrepancia, preparar
from .objetos import NOMBRES, SIN_MEDIDA, propio

DE_SERIE = Ajustes()
RECIENTE_H, ANTIGUO_H = 6, 120  # entre medias, los horizontes se cuentan desde ahora
HORIZONTES_AHORA = (2, 8, 14, 26, 50)     # dos horas: lo que tardan las primeras unidades en llegar y llevar media búsqueda
HORIZONTES_TRAVESIA = (1, 6, 12, 24, 48)  # la zona de ahora es la que se busca, aunque la última hora posible sea ahora mismo
METODOS = {("montecarlo", "iamsar"): "Monte Carlo e IAMSAR", ("montecarlo",): "Solo Monte Carlo", ("iamsar",): "Solo IAMSAR"}
COMBINACIONES = {"corriente": "Combinar las corrientes", "todo": "Combinar corrientes y vientos", "nada": "Una sola fuente"}


def _es(v):
    return f"{v:.3g}".replace(".", ",") if abs(v) < 1000 else f"{v:.0f}"


def redondeo_mn(texto):
    """Lo que puede esconder el redondeo de una posición escrita, en millas: medio paso de su última cifra. 0 si no se sabe."""
    n = re.findall(r"\d+(?:[.,]\d+)?", texto if re.search(r"[NSEWO\s;]", texto.strip(), re.I) else texto.replace(",", " "))
    if len(n) not in (2, 4):
        return 0.0
    por_paso = 60 if len(n) == 2 else 1
    ultimas = n if len(n) == 2 else n[1::2]
    decimales = min(len(re.split("[.,]", x)[1]) if re.search("[.,]", x) else 0 for x in ultimas)
    return por_paso * 0.5 * 10.0 ** -decimales


def _redondos(ahora, horas):
    """El primero, el de ahora; los demás, al múltiplo de 6 h más próximo desde la última posición: 12, 18, 24 h…"""
    return tuple(float(x) for x in (ahora + horas[0], *(6 * int((ahora + h) / 6 + 0.5) for h in horas[1:])))


def _del_caso(caso, texto, ahora):
    """{ajuste: (valor recomendado, motivo)} con lo que se sabe antes de bajar datos."""
    a, r = caso.ajustes, {}
    hace = (ahora - caso.t1) / HORA
    if caso.travesia and 0 <= hace <= RECIENTE_H:
        r["horizontes_h"] = _redondos(ceil(hace - 0.1), HORIZONTES_TRAVESIA), "Dentro de una hora y, en horas redondas, unas 6, 12, 24 y 48 h después"
    elif a.hacia_atras or not 0 <= hace <= ANTIGUO_H:
        r["horizontes_h"] = DE_SERIE.horizontes_h, ("Los habituales; hacia atrás está comprobado con boyas hasta 5 días" if a.hacia_atras
                                                    else "Los habituales; pasadas 48 h no está comprobado con boyas")
    else:
        r["horizontes_h"] = _redondos(ceil(hace - 0.1), HORIZONTES_AHORA), "Dentro de dos horas, con las primeras unidades ya buscando, y, en horas redondas, unas 8, 14, 26 y 50 h después"
    r["metodos"] = ((("montecarlo",), "El área IAMSAR no se aplica a una derrota") if caso.es_derrota
                    else (DE_SERIE.metodos, "Manda Monte Carlo, que ve la costa; IAMSAR contrasta"))
    # Repetidos cuatro veces un caso normal y una derrota: 1,5 % de variación con 5.000 y 1,3 % con 10.000, que tarda casi el doble.
    r["particulas"] = DE_SERIE.particulas, "Al repetir, la superficie solo cambia un 1,5 %"
    r["paso_min"] = DE_SERIE.paso_min, "Suficiente para la malla más fina, de 2 km"
    r["costa_deslizante"] = ((True, "Hacia atrás no pudo venir de tierra: bordea la costa") if a.hacia_atras
                             else (False, "El valor de partida: no hay medidas que digan otra cosa"))
    navegacion, redondeo = ERROR_NAVEGACION[a.navegacion], redondeo_mn(texto)
    r["error_posicion_mn"] = ((redondeo, "Por el redondeo de la posición escrita") if redondeo > navegacion
                              else (navegacion, "El del medio de navegación"))
    r["error_corriente_kt"] = DE_SERIE.error_corriente_kt, "Ajustado con 45 boyas a la deriva"
    r["memoria_corriente_h"] = DE_SERIE.memoria_corriente_h, "Ajustada con las mismas boyas"
    r["error_viento_kt"] = DE_SERIE.error_viento_kt, "Ajustado con las boyas fijas"
    r["memoria_viento_h"] = DE_SERIE.memoria_viento_h, "Ajustada con las boyas fijas"
    if a.estima_mn:
        buque = bool(caso.objetos) and all(o == "buque a la deriva" for o in caso.objetos)
        r["error_estima"] = (0.05, "El de un buque en el IAMSAR II (N-3)") if buque else (0.15, "El de una embarcación en el IAMSAR II (N-3)")
    r["formula_error"] = "manual", "La del Manual SAR"
    r["num_busqueda"] = 1, "Sube con cada búsqueda sin éxito"
    r["error_deriva"] = DE_SERIE.error_deriva, "1/8 de la deriva, el valor del Manual SAR"
    r["minimo_deriva_kt"] = DE_SERIE.minimo_deriva_kt, "Con él, el área IAMSAR contiene el 73 % de las boyas a +24 h; sin él, el 5 %"
    r["error_medio_mn"] = DE_SERIE.error_medio_mn, "Unidad de búsqueda con GPS"
    return r


NOMBRE = {"horizontes_h": "Horizontes", "metodos": "Método", "particulas": "Partículas", "paso_min": "Paso de tiempo", "costa_deslizante": "Al llegar a la costa",
          "error_posicion_mn": "Error de la posición", "error_corriente_kt": "Error de la corriente", "memoria_corriente_h": "Memoria del error de la corriente",
          "error_viento_kt": "Error del viento", "memoria_viento_h": "Memoria del error del viento", "formula_error": "Fórmula del error",
          "num_busqueda": "Búsqueda número", "error_deriva": "Error de deriva", "error_estima": "Error de la estima", "minimo_deriva_kt": "Mínimo del error de deriva", "error_medio_mn": "Error de la unidad de búsqueda"}
UNIDAD = {"paso_min": " min", "error_posicion_mn": " mn", "error_corriente_kt": " kt", "memoria_corriente_h": " h", "error_viento_kt": " kt", "memoria_viento_h": " h",
          "minimo_deriva_kt": " kt por hora", "error_medio_mn": " mn"}
PRINCIPALES = ("horizontes_h", "metodos", "particulas", "error_posicion_mn", "error_corriente_kt", "error_viento_kt")


def _texto(clave, v, signo="+"):
    if clave == "horizontes_h":
        return " · ".join(signo + _es(h) for h in v) + " h"
    if clave == "metodos":
        return METODOS.get(tuple(v), " y ".join(v))
    if clave == "costa_deslizante":
        return "Resbala y sigue" if v else "Se queda varado"
    if clave == "formula_error":
        return "Manual SAR" if v == "manual" else "Otros métodos SAR (suma)"
    if clave in ("error_deriva", "error_estima"):
        return f"{_es(v * 100)} %"
    return _es(v) + UNIDAD.get(clave, "")


def _malo(clave, v, ajustes):
    """Por qué un valor puesto a mano se sale de lo que aguantan los datos; None si solo es distinto de lo recomendado."""
    if clave == "formula_error" and v == "suma" or clave == "minimo_deriva_kt" and v == 0 and ajustes.formula_error == "manual":
        return "Sin el mínimo de 0,3 kt por hora, el área IAMSAR dejó fuera el 95 % de las boyas"
    if clave == "error_corriente_kt" and v < 0.2 or clave == "error_viento_kt" and v < 1.5:
        return "Menos de la mitad de lo que fallan los modelos: la zona sale pequeña"
    if clave == "particulas" and v < 1000:
        return "Muy pocas: la zona cambia cada vez que se calcula"
    if clave == "metodos" and tuple(v) == ("iamsar",):
        return "Sin Monte Carlo no se ve la costa ni el mapa de probabilidad"
    return None


def _ficha(clave, nombre, valor, recomendado, motivo, a_mano, igual, malo=None, principal=True):
    """La luz dice cuánto se aparta de lo recomendado, no si el dato es bueno: eso lo dice el semáforo de fuentes."""
    return {"clave": clave, "nombre": nombre, "valor": valor, "recomendado": recomendado, "motivo": malo or motivo, "a_mano": a_mano,
            "luz": "buena" if igual else "mala" if malo else "regular", "principal": principal or a_mano}


def _fuentes(caso, campos, experiencia):
    """(qué combinar, motivo): los vientos, solo si difieren más que el error con que se calcula."""
    vientos = [c for k, c in campos.get("viento", {}).items() if c and experiencia.get(k) != "no_usar"]
    difieren = [d for i, x in enumerate(vientos) for y in vientos[i + 1:] if (d := discrepancia(x, y, caso)) is not None]
    separa = float(np.mean(difieren)) if difieren else None
    motivo = "Juntas, el centro falla menos: 4,8 mn y no 5,8 a +24 h"
    if separa is not None and separa > DE_SERIE.error_viento_kt:
        return "todo", f"Los vientos difieren {_es(round(separa, 1))} kt, más de lo que se supone que fallan"
    return "corriente", motivo


def _objeto(caso):
    claves = [NOMBRES.get(propio(o), o.strip()) for o in caso.objetos]
    aprox = [o.strip().lower() for o in caso.objetos if o.strip().lower() in SIN_MEDIDA]
    patera = bool(aprox)
    a_mano = bool(caso.ajustes.abatimientos)
    ficha = _ficha("abatimientos", "Abatimiento", "A mano" if a_mano else "Tabla: " + ", ".join(dict.fromkeys(claves)), "El de la tabla del objeto",
                   "; ".join(f"No hay {o} en la tabla: es {SIN_MEDIDA[o]}" for o in aprox) if patera else "La de Allen y Plourde para ese objeto",
                   a_mano, not a_mano)
    return ficha | ({"luz": "regular"} if patera and not a_mano else {})


def recomendar(caso, texto, manual, combinar="auto", experiencia=None, ahora=None, mas=(), posicion=None):
    """(caso completo, avisos, campos bajados, fichas). `manual`: los ajustes puestos a mano; `texto`: la posición como se escribió.

    `posicion`: (error probable en millas, motivo) si se sabe de dónde sale la posición.
    `mas`: horizontes que hacen falta además de los que toquen (`caso.con_horizontes`)."""
    experiencia, ahora = experiencia or {}, ahora or datetime.now(timezone.utc)
    ideal = _del_caso(caso, texto, a_utc(ahora))
    if posicion:
        ideal["error_posicion_mn"] = posicion
    if mas:
        ideal["horizontes_h"] = con_horizontes(ideal["horizontes_h"][0], mas), "Los habituales y el de la búsqueda en curso"
        if "horizontes_h" in manual:
            caso = replace(caso, ajustes=replace(caso.ajustes, horizontes_h=con_horizontes(caso.ajustes.horizontes_h, mas)))
    caso = replace(caso, ajustes=replace(caso.ajustes, **{k: v for k, (v, _) in ideal.items() if k not in manual}))
    campos = bajar(caso)
    fichas = []
    if campos:
        mejor, motivo = _fuentes(caso, campos, experiencia)
        usado = mejor if combinar == "auto" else combinar
        if usado != mejor:
            motivo = ("Con una sola corriente, el centro falla más: 5,8 mn y no 4,8 a +24 h" if usado == "nada"
                      else "Los vientos se parecen: basta el mejor" if usado == "todo" else motivo)
        fichas.append(_ficha("combinar", "Fuentes", COMBINACIONES[usado], COMBINACIONES[mejor], motivo, combinar != "auto", usado == mejor))
    else:
        usado = "corriente"
    caso, avisos, campos = preparar(caso, usado, experiencia, campos)
    fichas.append(_objeto(caso))
    signo = "-" if caso.ajustes.hacia_atras else "+"
    for k, (v, motivo) in ideal.items():
        puesto = getattr(caso.ajustes, k)
        fichas.append(_ficha(k, NOMBRE[k], _texto(k, puesto, signo), _texto(k, v, signo), motivo, k in manual, puesto == v, _malo(k, puesto, caso.ajustes) if puesto != v else None, k in PRINCIPALES))
    return caso, avisos, campos, fichas
