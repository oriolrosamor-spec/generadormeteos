"""Otras maneras de contarlo, escritas aparte y sin mirar las reglas: miden lo que pasa con frases que `interpretar.py` no conoce.

Se mide una vez y se apunta (README). Lo que falle aquí se arregla por su causa, no frase a frase; en cuanto se arregla algo mirándolas, dejan de ser ciegas.
"""
from datetime import timedelta

from .casos import AHORA, BUQUES, CABOS, ESTE, FRANCIA, ISLAS, ITALIA, LOCAL, PLAYAS, RUMBOS, _salida


def _h(t, a):
    l = t.astimezone(LOCAL)
    return a.de([f"{l:%H:%M}", f"{l:%H:%M} h", f"{l:%H.%M}"])


def velero(a):
    o, d = a.de([(FRANCIA, ISLAS), (ESTE, ISLAS), (ISLAS, ESTE), (ISLAS, ITALIA)])
    o, d = a.de(o), a.de(d)
    t, c = _salida(a, (1, 3))
    que = a.de(["velero Bavaria de 12 m de eslora", "velero de 9 metros con matrimonio mayor", "velero con 3 POB", "catamarán de alquiler"])
    return a.de([f"Llama la hija del patrón: su padre iba en un {que} de {o} a {d}, salió {c} y no sabe nada de él", f"{que}. Salida: {o}, {c}. Destino: {d}. Sin contacto por VHF",
                 f"Nos pide MRCC La Garde información de {que} que dejó {o} {c} y debía estar ya en {d}", f"{que} tenía previsto llegar a {d}. Salió de {o} {c}. No aparece en AIS",
                 f"No se tienen noticias del {que} que se dirigía a {d} desde {o}, de donde salió {c}"]), {"tipo": "travesia", "objetos": "velero", "origen": o, "destino": d, "salida": t}


def motora(a):
    o = a.de(ISLAS)
    d = a.de([x for x in ISLAS + ESTE if x != o])
    t, c = _salida(a, (0, 1))
    return a.de([f"Motora de 8 metros con dos personas que salió {c} de {o} para ir a {d}, no responden al móvil", f"Un amigo avisa de que una lancha debería haber llegado a {d}, salieron de {o} {c}",
                 f"Embarcación fueraborda {o} → {d}, salida {c}, sin noticias"]), {"tipo": "travesia", "origen": o, "destino": d, "salida": t}


def buque(a):
    lat, lon = a.punto()[0]
    g = lambda v, n: f"{int(v):0{n}d}º {(v % 1) * 60:04.1f}'"
    p = (int(lat) + round((lat % 1) * 60, 1) / 60, int(lon) + round((lon % 1) * 60, 1) / 60)
    t = (AHORA - timedelta(hours=a.uniform(1, 6))).replace(minute=a.de([0, 15, 30, 45]))
    b, como = a.de(BUQUES[:8]), f"{g(lat, 2)} N {g(lon, 3)} E"
    return a.de([f"El capitán del {b} comunica que un tripulante se ha tirado por la borda, {_h(t, a)}, sit. {como}", f"Pasajera precipitada al mar desde la cubierta de un {b}. Posición {como}. Hora {_h(t, a)}",
                 f"PAN PAN {b}: man overboard {t:%H%M}Z en {como}", f"A las {_h(t, a)} un marinero se cae por la borda del {b} en situación {como}"]), {"tipo": "punto", "objetos": "persona", "posicion": p, "hora": t}


def playa(a):
    s = a.de(PLAYAS)
    t, c = a.hora(1, 5)
    que, obj = a.de([("hinchable con forma de flamenco con dos adolescentes", "flotador o colchoneta"), ("pareja en un kayak doble", "kayak"), ("turista alemán con una tabla de paddle surf", "tabla de surf"), ("moto acuática de alquiler", "moto de agua"), ("velomar con una familia", "patín de pedales"), ("señor mayor que fue a nadar", "persona")])
    return a.de([f"112 nos pasa aviso de {que} en {s}, el viento los saca para fuera, {c}", f"{que} que no regresa a {s}, se le vio {c}", f"Desde {s} ven alejarse a {que} {c}", f"{s}: {que} sin localizar desde {c.replace('a las', 'las').replace('sobre las', 'las')}"]), {"tipo": "punto", "objetos": obj, "playa": s, "hora": t}


def averia(a):
    from .casos import a_geo, componentes, situar
    sitio, del_ = a.de(CABOS)
    r, mn = a.de([x for x in RUMBOS if len(x) > 2]), a.de([2, 4, 5, 7, 9, 11])
    _, la, lo = situar(sitio)
    p = tuple(float(v) for v in a_geo(*componentes(RUMBOS[r], mn), la, lo))
    t, c = a.hora(1, 6)
    que, obj = a.de([("velero", "velero"), ("llaüt", "embarcación deportiva"), ("moto acuática", "moto de agua"), ("barco de pesca", "pesquero"), ("zodiac", "lancha")])
    return a.de([f"{que} con el motor parado, se encuentra unas {mn} millas al {r} {del_}, avisó {c}", f"Un {que} pide remolque, está a {mn} mn {r} {del_}, hora de la llamada {c}", f"Perdemos contacto con un {que} {c}; última situación {mn} millas {r} {del_}"]), {"tipo": "punto", "objetos": obj, "posicion": p, "hora": t}


FAMILIAS = {f.__name__: (f, n) for f, n in ((velero, 4), (motora, 2), (buque, 3), (playa, 3), (averia, 3))}


# ---------- Segunda tanda, escrita después de arreglar lo que enseñó la primera ----------

def dos_velero(a):
    o, d = a.de([(FRANCIA, ISLAS), (ISLAS, FRANCIA), (ESTE, ISLAS), (ITALIA, ISLAS)])
    o, d = a.de(o), a.de(d)
    t, c = _salida(a, (1, 3))
    return a.de([f"Navegante solitario a vela. Última comunicación al soltar amarras en {o} {c}, pensaba recalar en {d}", f"La mujer de un regatista denuncia que no da señales, {c} dejó el puerto de {o} y su idea era cruzar hasta {d} en su velero",
                 f"Yola de vela de 7 m, {o}/{d}, zarpó {c}, tripulante único de 70 años", f"Velero: sale {c}, puerto de salida {o}, puerto de llegada {d}, no ha dado la llegada"]), {"tipo": "travesia", "objetos": "velero", "origen": o, "destino": d, "salida": t}


def dos_ferry(a):
    o, d = a.de([("Barcelona", "Palma"), ("Valencia", "Palma"), ("Dénia", "Ibiza"), ("Barcelona", "Maó"), ("Palma", "Ibiza")])
    s = (AHORA - timedelta(hours=a.randint(9, 13))).replace(minute=0)
    f = s + timedelta(hours=a.randint(3, 6))
    return a.de([f"Falta un viajero al desembarcar del ferry en {d}. El buque había zarpado de {o} a las {_h(s, a)}", f"Al hacer recuento en {d} no aparece un tripulante del ropax que salió de {o} a las {_h(s, a)}",
                 f"Naviera comunica pasajero no localizado a bordo, línea {o} {d}, salida {_h(s, a)}"]), {"tipo": "travesia", "objetos": "persona", "origen": o, "destino": d, "salida": [s]}


def dos_playa(a):
    s = a.de(PLAYAS)
    t, c = a.hora(1, 5)
    que, obj = a.de([("dos chavales en un colchón inflable", "flotador o colchoneta"), ("señora flotando boca arriba que se la lleva la corriente", "persona"), ("chica con kite sin viento", "kitesurf"), ("padre e hijo en canoa", "kayak"), ("jet ski parado", "moto de agua")])
    return a.de([f"Los vigilantes de {s} pierden de vista a {que} {c}", f"{que}, {s}, {c}, mar adentro", f"Llamada al 900 202 202: {que} delante de {s}, {c}"]), {"tipo": "punto", "objetos": obj, "playa": s, "hora": t}


def dos_patera(a):
    from .casos import ARGELIA
    o, d = a.de(ARGELIA), a.de(["Mallorca", "Cabrera", "Formentera"])
    t, c = _salida(a, (1, 3))
    n = a.randint(9, 28)
    return a.de([f"Alarm Phone: embarcación precaria con {n} migrantes, echada al mar en {o} {c}, pretendían alcanzar {d}", f"Familiares de {n} harragas dicen que embarcaron {c} en {o} camino de {d}", f"{n} argelinos en una lancha de fibra desde {o} {c}, objetivo {d}"]), {"tipo": "travesia", "origen": o, "destino": d, "salida": t}


SEGUNDA = {f.__name__: (f, n) for f, n in ((dos_velero, 3), (dos_ferry, 3), (dos_playa, 3), (dos_patera, 3))}
