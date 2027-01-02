"""Informe SRU en el mismo formato de texto habitual (coma en los lados de la zona, incluida)."""
from .geo import a_plano, rumbo
from .patrones import DE_AREA, NOMBRES_SRU
from .unidades import distancia


def _pos(lat, lon):
    def uno(v, letras):
        c = round(abs(v) * 6000)
        return f"{c // 6000} {_n(c % 6000 / 100)} {letras[v < 0]}"
    return f"{uno(lat, 'NS')},  {uno(lon, 'EW')}"


def _n(v, d=2):
    return f"{v:.{d}f}".rstrip("0").rstrip(".") if v != round(v) else f"{v:.0f}"


def _f(t):
    return f"{t:%d/%m/%Y} {t.hour}:{t:%M:%S}"


def _h(h):
    m = round(h * 60)
    return f"{m // 60} hrs {m % 60} mins"


def srutxt(caso, zona, instante, busquedas):
    """`caso`: {'nombre', 'inicio', 'corriente', 'viento', 'objetos', 'error_deriva', 'fs', 'error_posicion'}."""
    t = "\t"
    limpio = lambda s: " ".join(str(s).split())
    x = [f"Incident: {limpio(caso['nombre'])}{t}Description:", f"{t}Drift Start Time: {_f(caso['inicio'])}",
         f"{t}Current File: {limpio(caso['corriente'])}", f"{t}Wind Driven Currents: Off", f"{t}Wind File: {limpio(caso['viento'])}",
         f"{t}----- SEARCH OBJECTS -----"]
    for i, (nombre, factor, divergencia, ajuste) in enumerate(caso["objetos"], 1):
        x += [f"{t}Search Object{i}: {limpio(nombre)}", f"{t}Wind Factor{i}: {_n(factor, 3)}",
              f"{t}Leeway Divergence{i}: {_n(divergencia)}", f"{t}Wind Adjustment{i}: {_n(ajuste, 3)}"]
    x += [f"{t}Drift Error:{caso['error_deriva']:.2f}", f"{t}Safety Factor: {caso['fs']:.2f}",
          f"{t}Fix Error: {caso['error_posicion']:.2f}", f'{t}***** SEARCH AREA *****"',
          f" {t}Prediction Time: {_f(instante)}", f"{t}Predicted SAR Area (NM): {_n(zona.area_mn2, 4)}"]
    x += [f"{t}{letra} {t} {_pos(*v)}" for letra, v in zip("ABCD", zona.vertices)]
    x += [f"{t}Centre point of Area:  {_pos(zona.lat, zona.lon)}", f"{t}***** SRU DEPLOYMENTS *****", " "]
    for b in busquedas:
        if b.aviso:
            continue
        u, p = b.unidad, b.puntos
        tramos = [(distancia(p[i:i + 2]), rumbo(*a_plano(*p[i + 1], *p[i]))) for i in range(len(p) - 1)]
        inicial = tramos[0][1]
        v = b.zona.vertices
        x += [f"{t}SRU Name: {limpio(u.nombre)}", f"{t}Deployment Time: {_f(b.salida)}", f"{t}Transit Speed (knots): {u.velocidad_kt:.2f}",
              f"{t}Range (NM): {u.velocidad_kt * u.autonomia_h:.2f}", f"{t}Total Endurance: {_h(u.autonomia_h)}",
              f"{t}Distance to Search Area (NM): {_n(b.millas, 4)}", f"{t}Time to reach Search Area: {_h(b.transito_h)}",
              f"{t}Search Speed (knots): {u.busqueda_kt:.2f}",
              f"{t}On-Scene Endurance: {_h((b.fin - b.entrada).total_seconds() / 3600)}",
              f"{t}SRU Coverage Area (NM):{_n(b.zona.area_mn2, 4)}", f"{t}Track Spacing (NM): {b.separacion_mn:.2f}",
              f"{t}Pattern Type: {NOMBRES_SRU[b.patron]}", f"{t}Leg Length (NM): {_n(tramos[0][0], 4)}",
              f"{t}Angle: {(inicial - 90) % 180:.2f}", f"{t}First Turn: {b.primer_giro}",
              f"{t}Commence Search Course: {inicial:.2f}", f"{t}Probability of Detection (POD): {b.pod:.2%}".replace("%", " %"),
              f"{t}Probability of Containment (POC): {b.poc:.2%}".replace("%", " %"),
              f"{t}Probability of Success (POS): {b.pos:.2%}".replace("%", " %"), t,
              f"{t}SRU Coverage Area (NM):{_n(b.zona.area_mn2, 4)}", f"{t}E  {_pos(*v[0])}"]
        x += [f"{t}{'FGH'[i]}  {_pos(*v[i + 1])} ({_n(distancia(v[i:i + 2]), 4).replace('.', ',')} NM)" for i in range(3)]
        x += [t, f"{t}Number of Legs: {len(p) // 2 if b.patron in DE_AREA else len(p) - 1}", f"{t}SRU Track Vertices: "] + [f"{t} {_pos(*q)}" for q in p]
        x += [f"{t}Distance, Bearing: "] + [f"{t}{_n(d, 4)} NM , {_n(r, 4)} T" for d, r in tramos] + [" "]
    return "\r\n".join(x) + "\r\n"
