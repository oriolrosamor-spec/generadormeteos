"""Qué unidades mandar y cómo busca cada una.

Primera respuesta: la aérea y la de superficie que antes llegan, contando lo que tardan en salir a esa hora y el tránsito. Después, refuerzos
mientras otra suba de verdad la probabilidad de encontrarlo (POS). La primera en llegar abre una ventana de búsqueda común: quien está
más cerca busca más rato, y por eso aporta más. Lo que llega cuando la ventana se acaba queda de relevo.
"""
from dataclasses import replace
from datetime import timedelta

import numpy as np

from . import patrones
from .despliegue import HORAS_EN_ZONA, FueraDeLimite, _mitades, comparten, conjunto, desplegar, separacion_minima, sin_recorrer
from .geo import a_plano

MAXIMO = 4
AEREAS = 1           # de cada tipo: un helicóptero y un avión; las demás se quedan cubriendo su zona o de relevo; quien coordina puede sumarlas
MINIMO = 0.10        # lo que otra unidad tiene que subir la POS, en tanto por uno de la que ya hay
A_TIEMPO_H = 3       # a más horas de la del horizonte, la zona ya no es esa
CASI = 0.02          # con casi la misma POS, la que antes llega
AJENA_MIN = 15       # lo que tiene que adelantarse una unidad de otro organismo para ir antes que una propia
UTIL_H = 1.0         # con menos de esto por delante en la ventana, mejor de relevo
COSTA = 0.05         # parte de las partículas en la costa a partir de la que merece la pena costear
COSTA_AIRE = 0.25   # y a partir de la que se saca de la mar a un helicóptero para costear. Cifra propia
PARECIDA = 0.9       # un patrón que empieza por el dátum vale si da al menos esta parte de la POS de paralelos


def _hm(t):
    return f"{t:%H:%M} UTC"


def _coma(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _pc(v):
    return "> 99 %" if v > .99 else _coma(v * 100) + " %"


def ventana(llegadas, horizontes):
    """(índice del horizonte, desde, hasta): las horas de búsqueda que abre la primera llegada y la zona que mejor vale para su mitad."""
    primera, media = min(llegadas), timedelta(hours=HORAS_EN_ZONA / 2)
    opciones = []
    for k, h in enumerate(horizontes):
        desde = max(primera, h[1] - media)
        opciones.append((abs(desde + media - h[1]), k, desde))
    k, desde = next(((k, d) for falla, k, d in sorted(opciones, key=lambda o: (o[0] > media, o[2], o[0])) if falla <= timedelta(hours=A_TIEMPO_H)), (None, None))
    return None if k is None else (k, desde, desde + 2 * media)


def en_ventana(e, aviso, hasta):
    """El encargo, entrando en cuanto llegue y hasta que se cierre la ventana. Lo puesto a mano manda."""
    return e if e.entrada or e.horas or e.hasta else replace(e, no_antes=aviso, hasta=hasta)


def elegir(encargos, horizontes, aviso, costa=None, linea=None, viento_de=None, hacia=None, **comun):
    """`horizontes`: [(zona, instante, relieve, viento, ola, cielo)]. Devuelve {horizonte, elegidas, fuera, pos, busquedas, ...} o None si no llega nadie.

    `elegidas`: [(índice, lo que sube la POS)] por orden de elección; `fuera`: {índice: por qué no}; `hasta`: cuándo se cierra la ventana.
    `costa`: por horizonte, (partículas pegadas a tierra, qué fracción son); `costeo`: [(índice, búsqueda)] de las unidades que solo
    costean, que hay que confirmar y no cuentan en la POS. `linea`: la derrota. `viento_de` y `hacia`, por horizonte.
    """
    fuera = {}
    for i, e in enumerate(encargos):
        if e.unidad.solo_costa:
            fuera[i] = "solo costeo"
    solas = {}
    # Cuándo llega cada una: con una zona cualquiera basta, la ruta casi no cambia entre horizontes.
    llegan = {}
    for i, e in enumerate(encargos):
        if i in fuera:
            continue
        b = None
        for zona, instante, relieve, viento, _, _ in horizontes:        # si la primera cae fuera de la zona SAR, la siguiente puede haber entrado
            try:
                b = desplegar([replace(e, entrada=None, horas=1 / 2, hasta=None, patron=None)], zona, instante, aviso, relieve, viento, **comun)[0]
                break
            except FueraDeLimite:
                pass
        if b is None:
            fuera[i] = "sin probabilidad que buscar dentro de la zona SAR de España"
            continue
        if b.aviso:
            fuera[i] = b.aviso
        else:
            llegan[i] = e.entrada or b.llegada
    if not llegan:
        return None
    pendientes, k = list(range(len(horizontes))), None
    while pendientes:
        v = ventana(llegan.values(), [horizontes[j] for j in pendientes])
        if v is None:
            return None
        k, desde, hasta = pendientes[v[0]], v[1], v[2]
        zona, instante, relieve, viento, ola, cielo = horizontes[k]
        de_aqui = {"linea": linea, "viento_de": viento_de[k] if viento_de else None, "hacia": hacia[k] if hacia else None, **({"costa": costa[k][0], "varadas": costa[k][1]} if costa else {})}
        todos = [en_ventana(replace(e, patron=None if e.patron == "auto" else e.patron), max(aviso, desde), hasta) for e in encargos]

        def probar(indices, **mas):
            return desplegar([mas.get("con", todos)[i] for i in indices], zona, instante, aviso, relieve, viento, ola=ola, cielo=cielo, **comun, **de_aqui)

        solas = {}
        for i, llega in llegan.items():
            e = todos[i]
            if e.hasta and hasta - max(llega, desde) < timedelta(hours=UTIL_H):
                fuera[i] = f"de relevo: en zona a las {_hm(llega)}"
                continue
            try:
                b = probar([i])[0]
            except FueraDeLimite:
                fuera[i] = "sin probabilidad que buscar dentro de la zona SAR de España"
                continue
            if b.aviso:
                fuera[i] = b.aviso
            elif b.pos > 0:
                solas[i] = b
                fuera.pop(i, None)
            else:
                fuera[i] = "no cubre nada de la zona"
        if solas:
            break
        pendientes.remove(k)
    if not solas:
        return None
    entra = {i: b.entrada for i, b in solas.items()}
    ajena = timedelta(minutes=AJENA_MIN)
    turno = lambda i: llegan[i] + (ajena if encargos[i].unidad.organismo else 0 * ajena)
    elegidas, pos, busquedas = [], 0.0, []

    def sumar(candidatas):
        """{índice: (POS, búsquedas)} de añadir cada una a las elegidas."""
        pruebas = {}
        for i in candidatas:
            b = probar([*(j for j, _ in elegidas), i])
            if not any(x.aviso for x in b):
                pruebas[i] = sum(x.pos for x in b), b
        return pruebas

    for aerea in (True, False):
        suyas = [i for i in solas if encargos[i].unidad.aerea == aerea]
        for i in sorted(suyas, key=lambda i: (turno(i), -solas[i].pos)):
            if i in (p := sumar([i])):
                elegidas.append((i, p[i][0] - pos))
                pos, busquedas = p[i]
                del solas[i]
                break
    primeras = len(elegidas)
    while solas and len(elegidas) < MAXIMO:
        tipos = [encargos[j].unidad.tipo for j, _ in elegidas]
        pruebas = sumar([i for i in solas if not (encargos[i].unidad.aerea and tipos.count(encargos[i].unidad.tipo) >= AEREAS)])
        if not pruebas:
            break
        mejor = max(p for p, _ in pruebas.values())
        i = min((i for i in pruebas if pruebas[i][0] >= mejor - CASI * pos), key=turno)
        sube = pruebas[i][0] - pos
        if sube < MINIMO * pos:
            break
        elegidas.append((i, sube))
        pos, busquedas = pruebas[i]
        del solas[i]
    otras = sumar(solas)
    for i in sorted(solas, key=turno):
        fuera[i] = f"en reserva: en zona a las {_hm(entra[i])}" + (f", sumaría {_coma(max(otras[i][0] - pos, 0) * 100)} puntos" if i in otras else "")
    # Cómo busca cada una, ya con el grupo decidido.
    indices = [i for i, _ in elegidas]
    grupo = [replace(todos[i], patron=todos[i].patron or "auto") for i in indices]
    busquedas = con_patrones(grupo, zona, instante, aviso, relieve, viento, ola=ola, cielo=cielo, **comun, **de_aqui)
    costeo, libre = [], {}
    if van := [b for b in busquedas if b.patron == "OS" and not b.aviso]:       # a la Cruz Roja, la costa que no recorre ya otra
        libre = dict(zip(("costa", "varadas"), sin_recorrer(van, *({**comun, **de_aqui}[k] for k in ("costa", "varadas")))))
    for i, e in enumerate(encargos):
        if e.unidad.solo_costa:
            b = _costea(todos[i], zona, instante, aviso, relieve, viento, ola=ola, cielo=cielo, **{**comun, **de_aqui, **libre})
            if b.aviso:
                fuera[i] = "la costa con probabilidad ya la recorre otra unidad" if libre and len(libre["costa"]) < 3 else b.aviso
            else:
                costeo.append((i, b))
                fuera.pop(i)
    costeo.sort(key=lambda x: -x[1].pos)
    return {"horizonte": k, "elegidas": elegidas, "primeras": primeras, "fuera": fuera, "pos": conjunto(busquedas, relieve)[1], "busquedas": busquedas, "desde": desde, "hasta": hasta, "costeo": costeo}


def _costea(e, *caso, **comun):
    """Su búsqueda por la costa, o con `aviso` si no toca."""
    b = desplegar([replace(e, patron="OS")], *caso, **comun)[0]
    if not b.aviso and comun.get("varadas", 0) < COSTA:
        b.aviso = f"solo costeo, y en la costa que no recorre otra unidad está el {_pc(comun.get('varadas', 0))} de la probabilidad: no hace falta"
    if not b.aviso:
        b.porque = f"En la costa que no recorre otra unidad queda el {_pc(comun['varadas'])} de la probabilidad; en este tramo, el {_pc(b.poc)}"
    return b


def con_patrones(encargos, zona, instante, aviso, relieve=None, *resto, es_ruta=True, **comun):
    """Como `desplegar`, eligiendo el patrón de los que lo llevan en «auto» y diciendo en `porque` y en `descartados` la razón.

    Los criterios de cuándo vale cada uno son del Manual SAR II, 5.6; entre los que valen decide la POS, calculada igual para todos.
    """
    libres = [i for i, e in enumerate(encargos) if e.patron == "auto"]
    probar = lambda cuales: desplegar([replace(e, patron=cuales.get(i, None if e.patron == "auto" else e.patron)) for i, e in enumerate(encargos)],
                                      zona, instante, aviso, relieve, *resto, **comun)
    solo_costa = {i: "OS" for i in libres if encargos[i].unidad.solo_costa}
    base = probar(solo_costa)
    for e, b in zip(encargos, base):
        if e.patron != "auto":
            b.porque = "Elegido a mano" if e.patron else ""
    libres = [i for i in libres if i not in solo_costa and not base[i].aviso]
    for i in solo_costa:
        base[i].porque = "Unidad solo de costeo: recorre la costa con más partículas pegadas a tierra"
    if not libres or relieve is None:
        for i in libres:
            base[i].porque = "Sin mapa de probabilidad: cobertura uniforme de la zona"
        return base
    total = lambda b: 0.0 if any(x.aviso for x, y in zip(b, base) if not y.aviso) else conjunto(b, relieve)[1]
    pos0, (centro, radio), forma = total(base), patrones.radio_mitad(relieve), _alargada(relieve)
    linea, costa = es_ruta and comun.get("linea"), comun.get("varadas", 0.0)
    fija = comun.get("fija", False) or comun.get("cobertura") is not None
    no, elegido, mejor, por = {}, dict(solo_costa), base, {}
    dat = f"la mitad de la probabilidad, a menos de {_coma(radio)} mn del dátum"
    primero = min((i for i in libres if encargos[i].unidad.tipo != "avion"), key=lambda i: base[i].entrada, default=None)

    def intento(i, patron):
        """(búsquedas, POS) de cambiar solo esa unidad."""
        b = probar({**elegido, i: patron})
        return b, total(b)

    if linea:
        volando = min((i for i in libres if encargos[i].unidad.aerea), key=lambda i: base[i].entrada, default=primero)
        b, pos = intento(volando, "TSR") if volando is not None else (None, 0.0)
        if pos >= PARECIDA * pos0:
            elegido[volando], mejor = "TSR", b
            por[volando] = f"Desaparición en ruta: primero, la derrota prevista, ida y vuelta. POS conjunta del {_pc(pos)}; todo en paralelos, {_pc(pos0)}"
        else:
            no["TSR"] = f"la deriva ya ha abierto la nube a los lados de la derrota: POS del {_pc(pos)} frente al {_pc(pos0)}"
    else:
        no["TSR"] = "posición conocida, sin derrota que seguir"
    if fija:
        no["SS"] = no["VS"] = "zona o cobertura puestas a mano"
    elif linea:
        no["SS"] = no["VS"] = "sin un dátum único: la posición es una derrota"
    elif primero is None:
        no["SS"] = no["VS"] = "virajes demasiado cortos para un avión"
    elif forma > 2.5:
        no["SS"] = no["VS"] = f"nube alargada, {_coma(forma)} veces más larga que ancha"
    else:
        for patron, tope, motivo in (("VS", 0.6, "Dátum preciso"), ("SS", 3.0, "Dátum conocido y zona pequeña")):
            if radio > tope:
                no[patron] = f"{'dátum poco preciso' if patron == 'VS' else 'dátum disperso'}: el 50 % de la probabilidad llega a {_coma(radio)} mn"
                continue
            b, pos = intento(primero, patron)
            if pos < PARECIDA * pos0:
                no[patron] = f"POS conjunta del {_pc(pos)}, frente al {_pc(pos0)} de paralelos" if pos else next((x.aviso for x in b if x.aviso), "no practicable")
                continue
            # Dos aeronaves en la misma zona, solo si no hay otra forma: que lo haga la primera de superficie.
            barco = min((i for i in libres if not encargos[i].unidad.aerea), key=lambda i: base[i].entrada, default=None)
            if comparten([x for x in b if not x.aviso]):
                b, pos = intento(barco, patron) if barco is not None else (b, 0.0)
                if pos < PARECIDA * pos0:
                    no[patron] = "pondría dos aeronaves en la misma zona"
                    continue
                primero = barco
            elegido[primero], mejor = patron, b
            por[primero] = f"{motivo}: {dat}. Empieza por lo más probable. POS conjunta del {_pc(pos)}; en paralelos, {_pc(pos0)}"
            if patron == "VS":
                no["SS"] = "con un dátum tan preciso, los sectores cruzan el centro en cada pasada"
            break
    # Mucha probabilidad en tierra: la última de superficie, a la costa, si el conjunto gana.
    barcos = [i for i in libres if i not in elegido and not encargos[i].unidad.aerea]
    if costa < COSTA:
        no["OS"] = f"en la costa, el {_pc(costa)} de la probabilidad"
    elif barcos and not fija:
        i, antes = max(barcos, key=lambda i: base[i].entrada), total(mejor)
        b, pos = intento(i, "OS")
        if pos > antes * (1 + MINIMO):
            elegido[i], mejor = "OS", b
            por[i] = f"En la costa queda el {_pc(costa)} de la probabilidad: POS conjunta del {_pc(pos)}; sin costear, {_pc(antes)}"
        else:
            no["OS"] = f"en la costa, el {_pc(costa)} de la probabilidad: rinde más buscar en la mar"
    # Si en la costa hay mucha, también los helicópteros, por los tramos que no recorre nadie.
    if costa >= COSTA_AIRE and not fija:
        for i in sorted((i for i in libres if i not in elegido and encargos[i].unidad.tipo == "helicoptero"), key=lambda i: base[i].entrada):
            antes, (b, pos) = total(mejor), intento(i, "OS")
            if pos > antes * (1 + MINIMO):
                elegido[i], mejor = "OS", b
                por[i] = f"En la costa queda el {_pc(costa)} de la probabilidad, y en este tramo, que no recorre otra unidad, el {_pc(b[i].poc)}: POS conjunta del {_pc(pos)}; en la mar, {_pc(antes)}"
            else:
                no.setdefault("OS", f"POS conjunta del {_pc(pos)} costeando, frente al {_pc(antes)} en la mar" if pos else "no queda costa con probabilidad que no recorra otra unidad")
    # En la zona repartida, a lo largo o a lo ancho.
    cambia = {}
    for i in libres:
        b = mejor[i]
        if i in elegido or b.patron == "CS":
            continue
        (p1, _), (p2, _) = _mitades(b.zona, relieve)
        if max(p1, p2) >= 0.65 * max(p1 + p2, 1e-9) and b.zona.ancho_mn >= patrones.TRAMO_MINIMO.get(b.unidad.tipo, 0.5) and b.zona.largo_mn > 1.3 * b.zona.ancho_mn and b.separacion_mn >= separacion_minima(b.unidad):
            cambia[i] = max(p1, p2) / (p1 + p2)
    if cambia:
        nueva = probar({**elegido, **{i: "CS" for i in cambia}})
        if total(nueva) >= total(mejor) * 0.98:
            mejor = nueva
            for i, parte in cambia.items():
                por[i] = f"El {parte * 100:.0f} % de su probabilidad está en un extremo: empieza por ahí, con tramos cortos"
    for i, e in enumerate(encargos):
        if e.patron != "auto":
            mejor[i].porque = base[i].porque
            continue
        if i in solo_costa:
            mejor[i].porque = base[i].porque
            continue
        b = mejor[i]
        if b.aviso:
            continue
        b.porque = por.get(i) or ("Tramos a lo ancho para no llevar el sol de frente" if b.patron == "CS"
                                  else f"Cobertura uniforme de una zona de {_coma(b.zona.area_mn2)} mn², con la probabilidad repartida")
        otros = {"PS": "se empieza antes por lo más probable con el elegido", "CS": "probabilidad pareja de un extremo al otro: tramos largos y menos virajes", **no}
        if b.patron == "PS" and i != primero:      # las razones de abajo hablan de la primera unidad en llegar
            otros |= {k: f"lo hace {mejor[primero].unidad.nombre}, que llega antes" for k in ("SS", "VS") if elegido.get(primero) == k}
        b.descartados = [(k, otros[k]) for k in ("PS", "CS", "SS", "VS", "TSR", "OS") if k != b.patron and k in otros]
    return mejor


def _alargada(relieve):
    """Cuántas veces es más larga que ancha la nube."""
    lat, lon, p = patrones.malla(relieve, 1)
    x, y = a_plano(lat, lon, float((lat * p).sum() / p.sum()), float((lon * p).sum() / p.sum()))
    a, b = np.linalg.eigvalsh(np.cov(x, y, aweights=p))
    return float(np.sqrt(b / max(a, 1e-9)))
