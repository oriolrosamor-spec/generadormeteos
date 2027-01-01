"""Qué unidades mandar: la que más probabilidad de encontrarlo (POS) aporta, luego la siguiente, y así hasta que otra más ya casi no suma.

Se busca en el primer horizonte al que alguna llega a tiempo: con el tiempo la zona crece y la persona aguanta menos.
"""
from datetime import timedelta

from .despliegue import FueraDeLimite, desplegar

MAXIMO = 4
AEREAS = 1           # de cada tipo: un helicóptero y un avión; las demás se quedan cubriendo su zona o de relevo; quien coordina puede sumarlas
MINIMO = 0.10        # lo que otra unidad tiene que subir la POS, en tanto por uno de la que ya hay
A_TIEMPO_H = 3       # a más horas de la del horizonte, la zona ya no es esa


def sumar(solas, elegidas, probar):
    """{índice: (POS, búsquedas)} de añadir cada una a las elegidas."""
    pruebas = {}
    for i in solas:
        b = probar([*(j for j, _ in elegidas), i])
        if not any(x.aviso for x in b):
            pruebas[i] = sum(x.pos for x in b), b
    return pruebas


def elegir(encargos, horizontes, aviso, **comun):
    """`horizontes`: [(zona, instante, relieve, viento, ola, cielo)]. Devuelve {horizonte, elegidas, fuera, pos, busquedas} o None si no llega nadie.

    `elegidas`: [(índice, lo que sube la POS)] por orden de elección; `fuera`: {índice: por qué no}.
    """
    fuera = {}
    for k, (zona, instante, relieve, viento, ola, cielo) in enumerate(horizontes):
        def probar(indices):
            return desplegar([encargos[i] for i in indices], zona, instante, aviso, relieve, viento, ola=ola, cielo=cielo, **comun)

        fuera, solas = {}, {}
        for i in range(len(encargos)):
            try:
                b = probar([i])[0]
            except FueraDeLimite:
                fuera[i] = "sin probabilidad que buscar dentro de la zona SAR de España"
                continue
            if b.aviso:
                fuera[i] = b.aviso
            elif b.entrada + (b.fin - b.entrada) / 2 - instante > timedelta(hours=A_TIEMPO_H):
                fuera[i] = f"no puede entrar antes de las {b.entrada:%H:%M} UTC"
            elif b.pos > 0:
                solas[i] = b.pos
            else:
                fuera[i] = "no cubre nada de la zona"
        if not solas:
            continue
        elegidas, pos, busquedas = [], 0.0, []
        while solas and len(elegidas) < MAXIMO:
            pruebas = sumar(solas, elegidas, probar)
            tipos = [encargos[j].unidad.tipo for j, _ in elegidas]
            pruebas = {i: v for i, v in pruebas.items() if not (encargos[i].unidad.aerea and tipos.count(encargos[i].unidad.tipo) >= AEREAS)}
            if not pruebas:
                break
            i = max(pruebas, key=lambda i: pruebas[i][0])
            sube = pruebas[i][0] - pos
            if elegidas and sube < MINIMO * pos:
                break
            elegidas.append((i, sube))
            pos, busquedas = pruebas[i]
            del solas[i]
        otras = sumar(solas, elegidas, probar)
        for i in sorted(solas, key=lambda i: -otras[i][0] if i in otras else 0):
            fuera[i] = "en reserva" + (f": sumaría {max(otras[i][0] - pos, 0) * 100:.1f} puntos".replace(".", ",") if i in otras else "")
        return {"horizonte": k, "elegidas": elegidas, "fuera": fuera, "pos": pos, "busquedas": busquedas}
    return None
