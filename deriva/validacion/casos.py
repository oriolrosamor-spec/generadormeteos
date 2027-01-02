"""Casos inventados por miles, con su respuesta, para medir cuánto entiende `interpretar.py`. Ninguno es real: sitios, horas y gente salen al azar.

La casuística sigue el Manual SAR II: lo primero es un conjunto de hechos conocidos y supuestos (4.3.2), y el dátum puede ser un punto, una línea o una zona (4.3.3).
De cada dato se cuenta si sale bien, si se pregunta (no se ha entendido, pero se dice) o si sale MAL sin decirlo, que es lo único peligroso.

python -m deriva.validacion.casos [cuántos] [semilla] [--ciego | --segunda] [--fallos N]
"""
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from ..geo import a_geo, componentes, leer_posicion
from ..hipotesis import LOCAL, situar
from ..interpretar import interpretar
from ..unidades import distancia

AHORA = datetime(2026, 8, 20, 18, 0, tzinfo=timezone.utc)       # 20:00 local

ISLAS = "Palma|Alcúdia|Sóller|Port d'Andratx|Cala d'Or|Portocolom|Cala Ratjada|Porto Cristo|Ciutadella|Maó|Fornells|San Antonio|Santa Eulalia|Ibiza|La Savina".split("|")
ESTE = "Barcelona|Tarragona|Valencia|Dénia|Jávea|Alicante|Palamós|Blanes|Vilanova|Castellón|Cartagena|Altea|Calpe|Torrevieja|Gandía".split("|")
SUR = "Almería|Motril|Málaga|Marbella|Estepona|Algeciras|Gibraltar|Ceuta|Melilla".split("|")
FRANCIA = "Marsella|Tolón|Niza|Sète|Cannes|Antibes|Port-Vendres|Saint-Tropez|Villefranche-sur-Mer|Cap d'Agde|Hyères|Ajaccio|Calvi|Bonifacio".split("|")
ITALIA = "Génova|San Remo|Savona|Livorno|Cagliari|Alghero|Porto Torres|Carloforte|Civitavecchia|Palermo".split("|")
ARGELIA = "Dellys|Argel|Orán|Tipasa|Cherchell|Ténès|Mostaganem|Bugía|Annaba|Béni Saf".split("|")
MARRUECOS = "Nador|Alhucemas|Tánger|Saidia".split("|")
COSTAS = {"Francia": "Mediterráneo francés", "el Mediterráneo francés": "Mediterráneo francés", "la península": "Península", "el Estrecho": "Estrecho de Gibraltar", "Cerdeña": "Cerdeña", "Córcega": "Córcega", "Italia": "Italia", "Marruecos": "Marruecos", "Argelia": "Argelia", "la Costa Brava": "Costa Brava"}
PLAYAS = "Cala Agulla|playa de Muro|Cala Millor|Can Picafort|Cala Mesquida|Son Serra de Marina|Cala Galdana|Cala Tarida|Cala Llonga|Cala Mondragó|Cala Varques|Cala en Porter".split("|")
CABOS = [("Cabrera", "de Cabrera"), ("cap de Formentor", "del cap de Formentor"), ("sa Dragonera", "de sa Dragonera"), ("Portocolom", "de Portocolom"), ("cap de ses Salines", "del cap de ses Salines"), ("cap de Cavalleria", "del cap de Cavalleria"), ("Illa de l'Aire", "de la Illa de l'Aire"),
         ("Porto Cristo", "de Porto Cristo"), ("Far des Cap Blanc", "del far des Cap Blanc"), ("Tagomago", "de Tagomago"), ("es Vedrà", "de es Vedrà"), ("cap de Barbaria", "del cap de Barbaria")]
RUMBOS = {"norte": 0, "N": 0, "nordeste": 45, "NE": 45, "este": 90, "E": 90, "sureste": 135, "SE": 135, "sur": 180, "S": 180, "suroeste": 225, "SW": 225, "oeste": 270, "W": 270, "noroeste": 315, "NW": 315}

VELA = ["velero", "velero francés", "catamarán", "velero de bandera francesa", "velero con dos tripulantes", "velero con un solo tripulante", "velero alemán"]
MOTOR = [("motora", "embarcación deportiva"), ("lancha", "lancha"), ("yate a motor", "embarcación deportiva"), ("embarcación de recreo", "embarcación deportiva"), ("semirrígida", "lancha"), ("llaüt", "embarcación deportiva"), ("moto de agua", "moto de agua")]
BUQUES = ["ferry", "ropax", "buque mercante", "portacontenedores", "crucero", "petrolero", "mercante", "carguero", "fast ferry", "buque de pasaje", "pesquero", "bulkcarrier"]
GENTE = ["un pasajero", "una pasajera", "un tripulante", "un marinero", "un hombre", "una mujer", "1 pax", "el cocinero", "una persona"]


class Azar(random.Random):
    def de(self, x):
        return self.choice(x)

    def hora(self, desde_h=2, hasta_h=10):
        """Una hora redonda de hace entre `desde_h` y `hasta_h`, y cómo se dice."""
        t = AHORA - timedelta(hours=self.uniform(desde_h, hasta_h))
        t = t.replace(minute=t.minute // 5 * 5)
        l = t.astimezone(LOCAL)
        return t, self.de([f"a las {l:%H:%M}", f"a las {l:%H:%M} local", f"a las {t:%H:%M} UTC", f"a las {l:%H%M}", f"a las {l:%H:%M}h", f"sobre las {l:%H:%M}"])

    def dia(self, dias):
        l = (AHORA - timedelta(days=dias)).astimezone(LOCAL)
        meses = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
        return l.date(), self.de([f"el {l.day} de {meses[l.month - 1]}", f"el día {l.day}", f"el {l.day}/{l.month:02d}", f"el día {l.day} de {meses[l.month - 1]}"] + {1: ["ayer"] * 3, 0: ["hoy"] * 4, 2: ["anteayer"]}.get(dias, []))

    def parte(self, d):
        """Un trozo del día y cómo se dice."""
        a, b, como = self.de([(6, 12, "por la mañana"), (12, 20, "por la tarde"), (20, 30, "por la noche"), (0, 6, "de madrugada")])
        base = datetime(d.year, d.month, d.day, tzinfo=LOCAL)
        return [(base + timedelta(hours=h)).astimezone(timezone.utc) for h in (a, b)], como

    def punto(self):
        lat, lon = self.uniform(38.2, 41.2), self.uniform(1.8, 5.5)
        g = lambda v: (int(v), round((v % 1) * 60, 1) % 60)
        (a, b), (c, d) = g(lat), g(lon)
        return (a + b / 60, c + d / 60), self.de([f"{a} {b:04.1f} N {c:03d} {d:04.1f} E", f"{a}°{b:04.1f}'N {c:03d}°{d:04.1f}'E", f"{a}-{b:04.1f}N {c:03d}-{d:04.1f}E", f"{a + b / 60:.3f}, {c + d / 60:.3f}", f"{a} {b:04.1f} norte {c} {d:04.1f} este"])

    def demora(self):
        sitio, del_ = self.de(CABOS)
        mn = self.de([2, 3, 4, 5, 6, 8, 10, 12, 15])
        if self.random() < 0.6:
            r = self.de(list(RUMBOS)); g = RUMBOS[r]
            como = self.de([f"{mn} millas al {r} {del_}", f"{mn} mn al {r} {del_}", f"a {mn} millas al {r} {del_}"])
        else:
            g = self.randrange(0, 360, 5)
            como = self.de([f"demora {g:03d} distancia {mn} millas {del_}", f"{mn}' al {g:03d} {del_}", f"{mn} millas al {g:03d} {del_}"])
        _, la, lo = situar(sitio)
        p = a_geo(*componentes(g, mn), la, lo)
        return (float(p[0]), float(p[1])), como


# ---------- Familias: cada una devuelve (texto, respuesta) ----------
# respuesta: tipo, objetos (los de alguna de las hipótesis), posicion, hora | [desde, hasta], origen, destino, salida [desde, hasta], visto, falta, nudos, atras

def _viaje(a, sitio=None):
    """Una travesía de recreo: (de, a) según por dónde se navega de verdad en esta zona."""
    o, d = a.de([(FRANCIA, ISLAS), (FRANCIA, ESTE), (ESTE, ISLAS), (ISLAS, ESTE), (ISLAS, ITALIA), (ITALIA, ISLAS), (ISLAS, SUR), (SUR, ISLAS), (ISLAS, ARGELIA), (ARGELIA, ISLAS), (MARRUECOS, SUR), (ISLAS, ISLAS), (FRANCIA, SUR), (ESTE, MARRUECOS)])
    x = a.de(o)
    return x, a.de([y for y in d if y != x])


def _salida(a, dias=(0, 3)):
    """Cuándo salió: (horas, cómo se dice)."""
    n = a.randint(*dias)
    if n == 0:
        t, como = a.hora(5, 12)
        return [t], como
    d, dia = a.dia(n)
    if a.random() < 0.5:
        x, como = a.parte(d)
        return x, f"{dia} {como}"
    h = a.randint(5, 22)
    return [datetime(d.year, d.month, d.day, h, tzinfo=LOCAL).astimezone(timezone.utc)], a.de([f"{dia} a las {h}", f"{dia} a las {h:02d}:00", f"{dia} a las {h}h"])


def sin_noticias(a):
    vela = a.random() < 0.55
    que, obj = (a.de(VELA), "velero") if vela else a.de(MOTOR[:-1])
    o, d = _viaje(a)
    t, cuando = _salida(a)
    v = a.randint(4, 7) if vela else a.randint(10, 25)
    kt = a.de(["", "", f", a unos {v} nudos", f", velocidad {v} kt"])
    texto = a.de([f"{que} sin noticias, salió de {o} {cuando} con destino {d}{kt}", f"{que} que salió {cuando} de {o} hacia {d} y no ha llegado{kt}", f"Sin noticias de un {que}. Sale de {o} {cuando}, iba para {d}{kt}",
                  f"Familiar preocupado: {que} zarpó de {o} {cuando} rumbo a {d}, no contesta al teléfono{kt}", f"{que} retrasado {o} - {d}, salida {cuando}{kt}", f"{que} de {o} a {d}, salió {cuando}{kt}, sin contacto"])
    return texto, {"tipo": "travesia", "objetos": obj, "origen": o, "destino": d, "salida": t, "nudos": v if kt else None}


def costa_entera(a):
    o = a.de(["Francia", "el Mediterráneo francés", "Italia", "Cerdeña", "Córcega", "la península", "la Costa Brava", *ISLAS[:5]])
    d = a.de(["la península", "el Estrecho", "Cerdeña", "Argelia", "Marruecos"] if o in ISLAS or a.random() < 0.3 else ISLAS)
    if COSTAS.get(o) == COSTAS.get(d) is not None:
        d = "Palma"
    t, cuando = _salida(a, (1, 3))
    que = a.de(VELA)
    texto = a.de([f"{que} sin noticias, salió de {o} {cuando} hacia {d}", f"{que} sale de {o} {cuando}, iba para {d}", f"{que} que salió {cuando} desde {o} con destino a {d}"])
    texto = texto.replace(" de el ", " del ").replace(" a el ", " al ")
    return texto, {"tipo": "travesia", "objetos": "velero", "origen": o, "destino": d, "salida": t}


def patera(a):
    o, d = a.de(ARGELIA + (MARRUECOS[:2] if a.random() < 0.2 else [])), a.de(["Mallorca", "Ibiza", "Formentera", "Cabrera", "Mallorca"])
    t, cuando = _salida(a, (1, 3))
    n = a.randint(8, 30)
    texto = a.de([f"Patera con {n} personas salió de {o} {cuando} hacia {d}", f"ONG avisa de patera que partió de {o} {cuando} con rumbo a {d}, {n} personas a bordo, sin contacto", f"{n} personas en patera, salida de {o} {cuando}, destino {d}",
                  f"Cayuco de {o} a {d}, salió {cuando}, {n} pax"])
    return texto, {"tipo": "travesia", "objetos": "patera", "origen": o, "destino": d, "salida": t}


def caida_en_ruta(a):
    """De un buque que sí llega: se le vio a una hora y se le echa en falta a otra."""
    o, d = a.de([(ESTE[:4], ISLAS[:2]), (ISLAS[:2], ESTE[:4]), (["Barcelona"], ["Génova", "Civitavecchia", "Maó"]), (["Valencia", "Dénia"], ["Ibiza", "Palma"]), (["Argel"], ["Alicante", "Marsella"]), (["Almería"], ["Melilla", "Nador"])])
    o, d = a.de(o), a.de(d)
    sale = (AHORA - timedelta(hours=a.randint(9, 14))).replace(minute=a.de([0, 30]))
    visto, falta = sale + timedelta(minutes=30 * a.randint(1, 4)), sale + timedelta(minutes=30 * a.randint(6, 12))
    q, b = a.de(GENTE[:-1]), a.de(BUQUES[:5])
    h = lambda t: a.de([f"a las {t.astimezone(LOCAL):%H:%M}", f"a las {t.astimezone(LOCAL):%H%M}"])
    texto, con = a.de([(f"{q} desaparecido del {b} {o}-{d}, salió {h(sale)}, visto por última vez {h(visto)}, lo echan en falta {h(falta)}", 1),
                       (f"Caída al agua de {q} del {b} de {o} a {d}. El barco salió {h(sale)}. Última vez visto {h(visto)}. Echado en falta {h(falta)}", 1),
                       (f"Hombre al agua desde el {b} que cubre la ruta de {o} a {d}, salida {h(sale)}, se le echa en falta {h(falta)}", 0)])
    return texto, {"tipo": "travesia", "objetos": "persona", "origen": o, "destino": d, "salida": [sale], "visto": visto if con else None, "falta": falta}


def caida_con_posicion(a):
    p, como = a.punto() if a.random() < 0.6 else a.demora()
    t, h = a.hora(1, 8)
    q, b = a.de(GENTE), a.de(BUQUES)
    chaleco = a.de(["", "", ", sin chaleco", ", con chaleco"])
    texto = a.de([f"{q} ha caído al agua desde un {b} en {como} {h}{chaleco}", f"MOB del {b} {h}, posición {como}{chaleco}", f"El {b} informa de hombre al agua {h} en {como}{chaleco}", f"Hombre al agua {h}, {como}, cayó de un {b}{chaleco}"])
    return texto.replace("posición a ", "posición ").replace("en a ", "a ").replace(" en demora", ", demora"), {"tipo": "punto", "objetos": "persona con chaleco, consciente" if chaleco == ", con chaleco" else "persona", "posicion": p, "hora": t}


def a_la_deriva(a):
    que, obj = a.de([(v, "velero") for v in VELA[:4]] + MOTOR + [("pesquero", "pesquero"), ("patera", "patera")])
    p, como = a.punto() if a.random() < 0.4 else a.demora()
    t, h = a.hora(1, 8)
    texto = a.de([f"{que} a la deriva, averiado, {como}, {h}", f"{que} sin gobierno en {como}, último contacto {h}", f"{que} sin motor {como} {h}, no contesta por el 16", f"Última posición de una {que} {como} {h}"])
    return texto.replace("en a ", "a "), {"tipo": "punto", "objetos": obj, "posicion": p, "hora": t}


def naufragio(a):
    que, obj = a.de([("velero", "velero"), ("pesquero", "pesquero"), ("motora", "embarcación deportiva"), ("patera", "patera"), ("lancha", "lancha")])
    p, como = a.demora()
    t, h = a.hora(1, 8)
    n = a.randint(2, 6)
    texto = a.de([f"Mayday de un {que} que se hunde {como} {h}, {n} personas a bordo", f"{que} volcado {como}, {h}, {n} a bordo", f"{que} con vía de agua {como} {h}, {n} tripulantes, abandonan en balsa", f"Incendio en un {que} {como} {h}"])
    return texto, {"tipo": "punto", "objetos": "balsa con lastre" if "balsa" in texto else "lancha volcada" if "lancha volcado" in texto else obj, "posicion": p, "hora": t}


PLAYEROS = [("un kayakista", "kayak"), ("una piragua con dos personas", "kayak"), ("un chico en paddle surf", "tabla de surf"), ("dos personas en una tabla de SUP", "tabla de surf"), ("un surfista", "tabla de surf"), ("un windsurfista", "windsurf"), ("un kitesurfista", "kitesurf"),
            ("una moto de agua con dos personas", "moto de agua"), ("una moto náutica", "moto de agua"), ("un patín de pedales con cuatro personas", "patín de pedales"), ("un hidropedal", "patín de pedales"), ("dos niños en una colchoneta", "flotador o colchoneta"),
            ("una niña en un flotador", "flotador o colchoneta"), ("un unicornio hinchable con dos chicas", "flotador o colchoneta"), ("un optimist", "vela ligera")]


def de_playa(a):
    q, obj = a.de(PLAYEROS)
    t, h = a.hora(1, 6)
    if a.random() < 0.35:
        p, como = a.demora()
        return f"{q} {como}, visto por última vez {h}", {"tipo": "punto", "objetos": obj, "posicion": p, "hora": t}
    s = a.de(PLAYAS)
    texto = a.de([f"{q} salió de {s} {h} y no ha vuelto", f"El viento se ha llevado a {q} desde {s} {h}", f"Arrastrado mar adentro {q} en {s}, {h}", f"{q} frente a {s}, visto por última vez {h}", f"Avisa el socorrista de {s}: {q} se aleja de la orilla {h}"])
    return texto, {"tipo": "punto", "objetos": obj, "playa": s, "hora": t}


def nadador(a):
    s = a.de(PLAYAS)
    t, h = a.hora(1, 6)
    q = a.de(["un bañista", "una nadadora", "un nadador de travesía", "un niño que se bañaba", "una mujer mayor que nadaba", "un hombre que se estaba bañando"])
    texto = a.de([f"Desaparecido {q} en {s} {h}", f"{q} arrastrado por la corriente en {s}, {h}", f"{q} no vuelve a la orilla en {s}, última vez visto {h}", f"En {s} han perdido de vista a {q} {h}"])
    return texto, {"tipo": "punto", "objetos": "persona", "playa": s, "hora": t}


def buzo(a):
    p, como = a.demora()
    t, h = a.hora(1, 5)
    return a.de([f"Buceador que no sale a superficie {como}, inmersión {h}", f"Falta un submarinista {como}, visto por última vez {h}", f"Pescador submarino desaparecido {como} {h}"]), {"tipo": "punto", "objetos": "persona con neopreno", "posicion": p, "hora": t}


def baliza(a):
    p, como = a.punto()
    t, h = a.hora(0.3, 5)
    que = a.de([("EPIRB", "EPIRB"), ("radiobaliza de un velero", "EPIRB"), ("PLB", "PLB"), ("radiobaliza personal", "PLB"), ("ELT de una avioneta", "ELT")])
    return a.de([f"Alerta de {que[0]} en {como} {h}", f"Cospas-Sarsat: {que[0]} activada {h}, posición {como}"]), {"tipo": "baliza", "ba_tipo": que[1], "posicion": p, "hora": t}


def hallazgo(a):
    que, obj = a.de([("un kayak vacío", "kayak"), ("una tabla de paddle sin nadie", "tabla de surf"), ("una lancha vacía", "lancha"), ("una patera vacía", "patera"), ("una moto de agua sin nadie", "moto de agua"), ("un velero a la deriva sin nadie a bordo", "velero")])
    p, como = a.punto() if a.random() < 0.6 else a.demora()
    t, h = a.hora(1, 6)
    return a.de([f"Han encontrado {que} {como} {h}", f"Un mercante localiza {que} {h} en {como}", f"Aparece {que} {como}, {h}"]).replace("en a ", "a "), {"tipo": "punto", "objetos": obj, "posicion": p, "hora": t, "atras": True}


FAMILIAS = {f.__name__: (f, n) for f, n in ((sin_noticias, 5), (costa_entera, 2), (patera, 3), (caida_en_ruta, 3), (caida_con_posicion, 3), (a_la_deriva, 2), (naufragio, 2), (de_playa, 3), (nadador, 2), (buzo, 1), (baliza, 1), (hallazgo, 1))}


def como_llega(a, texto):
    """Como se escribe con prisa: sin acentos, en minúsculas, con abreviaturas."""
    r = a.random()
    if r < 0.45:
        return texto[0].upper() + texto[1:]
    if r < 0.65:
        texto = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in texto)
    if r > 0.85:
        for de, b in ((r"\bpor la\b", "x la"), (r"\bque\b", "q"), (r"\bpersonas\b", "pax"), (r"\bpor última\b", "x última"), (r"\bmillas\b", "mn")):
            texto = re.sub(de, b, texto)
    return texto.lower() if r > 0.55 and not re.search(r"\d[NSEW]\b", texto) else texto


# ---------- La nota ----------

def _nombre(campo):
    return campo.split(" · ")[0]


def _sitio_bien(campo, dicho):
    if not campo:
        return None
    from ..toponimia import region
    if dicho in COSTAS or dicho in ("Mallorca", "Ibiza", "Formentera"):
        r = region(_nombre(campo[0]))
        return bool(r and r["nombre"] == COSTAS.get(dicho)) or _nombre(campo[0]) in (dicho, f"Puertos de {dicho}", f"Puerto de {dicho}")
    bueno, suyo = situar(dicho if dicho != "Ibiza" else "Puerto de Ibiza"), situar(campo[0])
    return distancia([bueno[1:], suyo[1:]]) < 6


def _hora_bien(a, b, holgura=6):
    return abs((datetime.strptime(a, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc) - b).total_seconds()) <= holgura * 60


def nota(d, r):
    """{dato: True bien, None preguntado, False mal y sin decirlo}."""
    if not d["hipotesis"]:
        return {"tipo": None}
    c, n = d["hipotesis"][0]["campos"], {}
    tipo = "travesia" if "travesia" in c else "baliza" if "baliza" in c else "punto"
    pregunta = " ".join(d["preguntas"]).lower()
    n["tipo"] = tipo == r["tipo"] or (None if d["preguntas"] and not c.get("posicion") and "travesia" not in c else False)
    if not n["tipo"]:
        return n
    if "objetos" in r:
        todos = [o for h in d["hipotesis"] for o in h["campos"].get("objetos", [])]
        n["objeto"] = r["objetos"] in todos if todos else None
    if tipo == "travesia":
        t = c["travesia"]
        for k in ("origen", "destino"):
            n[k] = _sitio_bien(t[k], r[k])
        n["salida"] = None if not t["salida"] else len(t["salida"]) == len(r["salida"]) and all(_hora_bien(x, min(y, AHORA)) for x, y in zip(t["salida"], r["salida"]))
        for k in ("visto", "falta"):
            if r.get(k):
                n[k] = _hora_bien(t[k], r[k]) if t.get(k) else False
        if r.get("nudos"):
            n["nudos"] = t["nudos"] == [str(r["nudos"])]
        return n
    if "ba_tipo" in r:
        n["baliza"] = c["baliza"]["tipo"] == r["ba_tipo"]
    if c.get("posicion"):
        p = leer_posicion(c["posicion"])
        n["posicion"] = distancia([p, r["posicion"]]) < 0.3 if "posicion" in r else distancia([p, situar(r["playa"])[1:]]) < 2.5
    else:
        n["posicion"] = None
    if r.get("hora"):
        n["hora"] = _hora_bien(c["hora"], r["hora"]) if c.get("hora") else None
    if r.get("atras") is not None or tipo == "punto":
        n["sentido"] = bool(c.get("hacia_atras")) == bool(r.get("atras"))
    return n


def medir(n=3000, semilla=1, familias=None):
    """({familia: [casos, perfectos, con algo mal]}, {dato: Counter}, [(familia, texto, notas, respuesta)] de los que tienen algo mal o preguntado)."""
    familias = familias or FAMILIAS
    a, por, datos, raros = Azar(semilla), defaultdict(lambda: [0, 0, 0]), defaultdict(Counter), []
    nombres, pesos = list(familias), [p for _, p in familias.values()]
    for _ in range(n):
        f = a.choices(nombres, pesos)[0]
        texto, r = familias[f][0](a)
        texto = como_llega(a, texto)
        x = nota(interpretar(texto, AHORA), r)
        por[f][0] += 1
        por[f][1] += all(v is True for v in x.values())
        por[f][2] += any(v is False for v in x.values())
        for k, v in x.items():
            datos[k][v] += 1
        if not all(v is True for v in x.values()):
            raros.append((f, texto, x, r))
    return dict(por), dict(datos), raros


if __name__ == "__main__":
    numeros = [int(x) for x in sys.argv[1:] if x.isdigit()]
    familias = None
    if "--segunda" in sys.argv:
        from .casos_ciegos import SEGUNDA as familias
    elif "--ciego" in sys.argv:
        from .casos_ciegos import FAMILIAS as familias
    ver = int(sys.argv[sys.argv.index("--fallos") + 1]) if "--fallos" in sys.argv else 0
    if ver:
        numeros.remove(ver)
    por, datos, raros = medir(*(numeros or [3000, 1])[:2], familias=familias)
    total = [sum(x[i] for x in por.values()) for i in range(3)]
    print(f"{'':24}casos  todo bien  algo mal sin decirlo")
    for k, (c, b, m) in [*sorted(por.items()), ("TOTAL", total)]:
        print(f"{k:24}{c:5}  {b / c:8.1%}  {m / c:8.1%}")
    for k, c in datos.items():
        s = sum(c.values()); print(f"   {k:10} bien {c[True] / s:6.1%}  preguntado {c[None] / s:6.1%}  mal {c[False] / s:6.1%}")
    random.Random(0).shuffle(raros)
    for f, t, x, r in sorted(raros, key=lambda q: False not in q[2].values())[:ver]:
        print(f"[{f}] {t}\n      {({k: v for k, v in x.items() if v is not True})}")
