"""Un caso entra, todos los horizontes salen."""
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cached_property

import numpy as np

from . import iamsar, montecarlo
from .areas import Relieve, Zona, cresta, mapa_probabilidad, rectangulo_de_particulas, relieve
from .buscado import pesca
from .caso import Conjunto, combinaciones, flujo
from .geo import a_plano, rumbo, texto_posicion
from .unidades import distancia


@dataclass
class Horizonte:
    horas: float
    instante: datetime                          # UTC
    prioritaria: Zona | None = None             # Monte Carlo, todos los objetos juntos
    amplia: Zona | None = None
    celdas: list = field(default_factory=list)
    relieve: Relieve | None = None              # la misma probabilidad, suavizada para verla
    varadas: float = 0.0                        # fracción de partículas en la costa
    pegadas: float = 0.0                        # lo mismo, contando las que resbalan junto a tierra
    mar: tuple | None = None                    # hacia atrás: (prioritaria, amplia, Relieve) solo de lo que venía de mar abierto
    en_costa: list = field(default_factory=list)    # muestra de [(lat, lon)] en la costa
    por_objeto: dict = field(default_factory=dict)  # {objeto: (prioritaria, amplia)}
    iamsar: dict = field(default_factory=dict)      # {objeto: resultado del método manual}
    viento: tuple = (0.0, 0.0)                      # (desde, nudos) en el centro de la zona
    corriente: tuple = (0.0, 0.0)                   # (hacia, nudos)
    combinaciones: list = field(default_factory=list)  # [(nombre, peso, lat, lon)]: centro según cada una

    @property
    def separacion_mn(self):
        """Lo que se alejan entre sí los centros de las combinaciones."""
        c = [x[2:] for x in self.combinaciones]
        return max((distancia((a, b)) for a in c for b in c), default=0.0)


@dataclass
class Resultado:
    caso: object
    horizontes: list
    avisos: list
    nacimiento: list = field(default_factory=list)  # [(instante, Relieve)] mientras se van soltando
    pista: list = field(default_factory=list)       # [(instante, lat, lon, dispersión en lat, en lon)] de la nube
    nube: object = None                             # `buscado.Nube`, hacia delante y con Monte Carlo

    def geojson(self):
        """Capas listas para el mapa. Las coordenadas van en orden longitud, latitud."""
        elementos = []

        def poligono(zona, **props):
            anillo = [[lon, lat] for lat, lon in zona.vertices]
            elementos.append({"type": "Feature", "properties": props,
                              "geometry": {"type": "Polygon", "coordinates": [anillo + anillo[:1]]}})

        for h in self.horizontes:
            comun = {"horizonte_h": h.horas, "instante": h.instante.isoformat() + "Z"}
            for nombre in ("prioritaria", "amplia"):
                if zona := getattr(h, nombre):
                    poligono(zona, capa=nombre, poc=zona.poc, area_mn2=zona.area_mn2, **comun)
            for celda in h.celdas:
                poligono(celda, capa="celda", poc=celda.poc, **comun)
            for objeto, r in h.iamsar.items():
                poligono(r["zona"], capa="iamsar", objeto=objeto, poc=r["zona"].poc,
                         area_mn2=r["zona"].area_mn2, **comun)
                for lat, lon in r["datums"]:
                    elementos.append({"type": "Feature", "properties": {"capa": "datum", "objeto": objeto, **comun},
                                      "geometry": {"type": "Point", "coordinates": [lon, lat]}})
        return {"type": "FeatureCollection", "features": elementos}

    def fuentes(self):
        """{'Viento': de dónde sale, 'Corriente': ...}"""
        def una(f):
            if f is None:
                return "sin datos"
            if isinstance(f, Conjunto):
                return f.nombre
            return f"{f.nombre}, pasada {f.pasada:%d/%m %H} UTC" if hasattr(f, "pasada") else "a mano"
        return {"Viento": una(self.caso.viento), "Corriente": una(self.caso.corriente)}

    def fuentes_sru(self):
        return {k.lower(): v for k, v in self.fuentes().items()}

    @cached_property
    def traza(self):
        """Por cada destino, [(lat, lon)] de por dónde la habrían llevado la corriente y el viento, y a dónde creía ir; None con GPS."""
        return montecarlo.traza(self.caso) if self.caso.travesia and self.caso.travesia.gobierno != "gps" else None

    def derrota(self):
        """Lo que se supone en una derrota, para que la línea no se lea como una parada conocida. None si no la hay."""
        c = self.caso
        if not c.es_derrota:
            return None
        if c.travesia:
            arrastre = ""
            if self.traza:
                x, y = np.mean([a_plano(*ruta[-1], *creia) for ruta, creia in self.traza], 0)
                arrastre = f". Saliendo a media hora y a media velocidad, y sin corregir, el arrastre es de {np.hypot(x, y):.0f} mn hacia el {rumbo(x, y):03.0f}°"
            return c.travesia.texto() + arrastre
        horas = (c.t1 - c.t0).total_seconds() / 3600
        nudos = f" a {distancia([(c.lat, c.lon), (c.lat_hasta, c.lon_hasta)]) / horas:.1f} kt".replace(".", ",") if horas else ""
        return f"Derrota{nudos}, velocidad constante. Punto de parada desconocido: igual probabilidad en toda la derrota, con deriva desde ese punto"

    def texto(self):
        a = self.caso.ajustes
        signo = "-" if a.hacia_atras else "+"
        lineas = [f"Última posición: {texto_posicion(self.caso.lat, self.caso.lon)} · {self.caso.t0:%d/%m/%Y %H:%M} UTC",
                  f"Objeto: {', '.join(self.caso.objetos)}"]
        if self.caso.es_derrota:
            lineas.append(f"Hasta: {texto_posicion(self.caso.lat_hasta, self.caso.lon_hasta)} · {self.caso.t1:%d/%m/%Y %H:%M} UTC\n{self.derrota()}")
        lineas += [f"{nombre}: {fuente}" for nombre, fuente in self.fuentes().items()]
        for h in self.horizontes:
            lineas.append(f"\n{signo}{h.horas:g} h · {h.instante:%d/%m %H:%M} UTC"
                          f" · viento {h.viento[0]:03.0f}°/{h.viento[1]:.0f} kt"
                          f" · corriente {h.corriente[0]:03.0f}°/{h.corriente[1]:.1f} kt")
            for nombre, zona in (("Prioritaria", h.prioritaria), ("Amplia", h.amplia)):
                if zona:
                    lineas.append(f"  {nombre:<12}{_describir(zona)}")
            for objeto, r in h.iamsar.items():
                lineas.append(f"  {'IAMSAR':<12}{_describir(r['zona'])} · {objeto} · E {r['error_probable_mn']:.1f} mn")
                lineas += [f"    Dátum {k:<10}{texto_posicion(*v[-1][1:])}" for k, v in r["tres"].items()]
            if h.combinaciones:
                lineas.append(f"  {len(h.combinaciones)} combinaciones: centros separados hasta {h.separacion_mn:.1f} mn")
            if h.varadas >= 0.005:
                lineas.append(f"  En la costa: {h.varadas:.0%}")
        formula = "E = √(De²+X²+Y²), Manual SAR II" if a.formula_error == "manual" else "E = De + X, SARMAP"
        if "iamsar" in a.metodos and not self.caso.es_derrota:
            lineas.append(f"\nÁrea IAMSAR: {formula} · factor de seguridad {a.fs:g} · error de deriva {a.error_deriva:.1%}"
                          + (f", mínimo {a.minimo_deriva_kt:g} kt por hora" if a.formula_error == "manual" else ""))
        return "\n".join(lineas + [f"AVISO: {x}" for x in self.avisos])


def corrientes(caso, horizontes, lado=14):
    """Viento y corriente en una malla que cubre todas las zonas, a lo largo del caso: para dibujarlos a cualquier hora.

    {"lats", "lons", "tiempos", "valores": [por instante, [u y v del viento, u y v de la corriente] por punto]}, en nudos y hacia
    donde empujan. En tierra la corriente es None.
    """
    from opendrift.readers.reader_global_landmask import get_mask
    zonas = [z for h in horizontes for z in (h.amplia, *(r["zona"] for r in h.iamsar.values())) if z]
    puntos = [(caso.lat, caso.lon), *(v for z in zonas for v in z.vertices)] + ([(caso.lat_hasta, caso.lon_hasta)] if caso.es_derrota else [])
    ejes = [np.linspace(c.min() - 0.1 * np.ptp(c) - 0.02, c.max() + 0.1 * np.ptp(c) + 0.02, lado) for c in np.array(puntos).T]
    la, lo = (m.ravel() for m in np.meshgrid(*ejes, indexing="ij"))
    tierra, tiempos = get_mask().contains_many(lo, la), _tiempos(caso, horizontes)
    viento, corriente, valores = flujo(caso.viento, tiempos, True), flujo(caso.corriente, tiempos), []
    for i in range(len(tiempos)):
        u, v, x, y = (np.broadcast_to(c, la.shape) for c in (*viento(i, la, lo), *corriente(i, la, lo)))
        valores.append([[round(float(u[k]), 1), round(float(v[k]), 1), *((None, None) if tierra[k] else (round(float(x[k]), 2), round(float(y[k]), 2)))]
                        for k in range(len(la))])
    return {"lats": ejes[0].tolist(), "lons": ejes[1].tolist(), "tiempos": tiempos, "valores": valores}


def alrededor(caso, horizontes, malla=0.125, cada_h=3):
    """Lo mismo que `corrientes` en el mar de alrededor, hasta donde llegan los datos: para verlo al alejar el mapa.

    En tierra y donde no hay ningún dato el punto es None; si solo falta uno de los dos, van a None sus dos números.
    """
    from opendrift.readers.reader_global_landmask import get_mask
    bordes = [(np.floor(x) - 2, np.floor(x) + 3) for x in caso.centro]   # lo que baja `datos`
    if caso.travesia:       # y toda la ruta, con un grado a cada lado
        from .datos import puntos_ruta
        ruta = puntos_ruta(caso)
        bordes = [(min(a, np.floor(x.min()) - 1), max(b, np.ceil(x.max()) + 1)) for (a, b), x in zip(bordes, ruta.T)]
        if np.prod([b - a for a, b in bordes]) > 40:
            malla *= 2      # si no, son demasiados números para la pantalla
    ejes = [np.arange(a, b + malla / 2, malla) for a, b in bordes]
    la, lo = (m.ravel() for m in np.meshgrid(*ejes, indexing="ij"))
    mar = ~np.asarray(get_mask().contains_many(lo, la))
    fin = caso.instante(horizontes[-1].horas)
    horas = abs((fin - caso.t0).total_seconds()) / 3600
    tiempos = sorted({*(h.instante for h in horizontes), *(caso.t0 + (fin - caso.t0) * min(h / horas, 1) for h in [*np.arange(0, horas, cada_h), horas])})
    partes = []
    for f, desde, cifras in ((caso.viento, True, 1), (caso.corriente, False, 2)):
        hay = mar & f.dentro(la, lo) if hasattr(f, "dentro") else mar
        en, uv = flujo(f, tiempos, desde), np.full((len(tiempos), len(la), 2), np.nan)
        for i in range(len(tiempos)):
            uv[i, hay] = np.stack([np.broadcast_to(c, hay.sum()) for c in en(i, la[hay], lo[hay])], -1)
        partes.append(np.round(uv, cifras))
    valores = [[None if np.isnan(p).all() else [None if np.isnan(x) else float(x) for x in p] for p in t] for t in np.concatenate(partes, -1)]
    return {"lats": ejes[0].tolist(), "lons": ejes[1].tolist(), "tiempos": tiempos, "valores": valores}


def _tiempos(caso, horizontes):
    """Cada cuarto de hora; cada hora si el caso pasa de un día."""
    fin = caso.instante(horizontes[-1].horas)
    total = abs((fin - caso.t0).total_seconds()) / 60
    return sorted({caso.t0 + (fin - caso.t0) * min(m / total, 1) for m in [*np.arange(0, total, 15 if total <= 24 * 60 else 60), total]})


def _describir(z):
    poc = f" · POC {z.poc:.0%}" if z.poc is not None else ""
    return (f"{texto_posicion(z.lat, z.lon)} · {z.largo_mn:.1f} x {z.ancho_mn:.1f} mn"
            f" · eje {z.eje:03.0f}° · {z.area_mn2:.0f} mn²{poc}")


def calcular(caso, pasadas=()):
    """`pasadas`: lo ya buscado sin éxito (`buscado.Pasada`). Las zonas y el mapa salen de lo que queda."""
    a = caso.ajustes
    if pasadas and (a.hacia_atras or "montecarlo" not in a.metodos):
        raise ValueError("Para descontar lo ya buscado hace falta el cálculo hacia delante con Monte Carlo")
    if caso.travesia:
        caso.travesia.abrigar(caso.viento)
    avisos = _avisos(caso)
    horizontes = [Horizonte(h, caso.instante(h)) for h in a.horizontes_h]
    nacer, pista, nube = [], [], []
    nubes = montecarlo.calcular(caso, nacer, pista, nube, pasadas) if "montecarlo" in a.metodos else {}
    if nubes:
        combos, cual = combinaciones(caso), montecarlo.reparto(caso)
        pesos = nube[0].pesos(pasadas) if pasadas else None
        if pasadas:
            suyas = {obj: pesca(pesos[k]) for obj, k in nube[0].grupos.items()}
            todas = pesca(np.concatenate([pesos[k] for k in nube[0].grupos.values()]))
        for h in horizontes:
            juntas = [np.concatenate(c) for c in zip(*nubes[h.horas].values())]
            de = np.concatenate([cual[objeto] for objeto in nubes[h.horas]])
            if pasadas:
                nubes[h.horas] = {obj: tuple(c[suyas[obj]] for c in n) for obj, n in nubes[h.horas].items()}
                juntas, de = [c[todas] for c in juntas], de[todas]
            for objeto, (lat, lon, _) in nubes[h.horas].items():
                h.por_objeto[objeto] = tuple(rectangulo_de_particulas(lat, lon, p)
                                             for p in (a.poc_prioritaria, a.poc_amplia))
            lat, lon, varada = juntas
            h.prioritaria = rectangulo_de_particulas(lat, lon, a.poc_prioritaria)
            h.amplia = rectangulo_de_particulas(lat, lon, a.poc_amplia)
            h.celdas = mapa_probabilidad(lat, lon)
            h.relieve = relieve(lat, lon)
            if a.hacia_atras and a.costa:
                varada = montecarlo.en_la_costa(lat, lon)
            # Con la costa deslizante nada queda varado: las que bordean tierra dicen igual dónde costear.
            pegada = montecarlo.en_la_costa(lat, lon) if a.costa and a.costa_deslizante else varada
            h.varadas, h.pegadas = float(varada.mean()), float(pegada.mean())
            h.en_costa = [(float(y), float(x)) for y, x in zip(lat[pegada], lon[pegada])][::max(pegada.sum() // 200, 1)][:400]
            if a.hacia_atras and varada.any() and (~varada).sum() >= 50:
                suelta = lat[~varada], lon[~varada]
                h.mar = rectangulo_de_particulas(*suelta, a.poc_prioritaria), rectangulo_de_particulas(*suelta, a.poc_amplia), relieve(*suelta)
            if len(combos) > 1:
                h.combinaciones = [(nombre, peso, float(np.median(lat[de == k])), float(np.median(lon[de == k])))
                                   for k, (nombre, peso, _) in enumerate(combos) if (de == k).any()]
        for nombre, campo in (("viento", caso.viento), ("corriente", caso.corriente)):
            if hasattr(campo, "dentro") and not np.all(campo.dentro(lat, lon)):
                avisos.append(f"Parte de la deriva sale de la zona con datos de {nombre}: "
                              "se ha aplicado el valor del límite")
    if "iamsar" in a.metodos and not caso.es_derrota:
        manual = iamsar.calcular(caso)
        for h in horizontes:
            h.iamsar = manual[h.horas]
            if nubes:
                for objeto, r in h.iamsar.items():
                    lat, lon, _ = nubes[h.horas][objeto]
                    r["zona"] = replace(r["zona"], poc=float(r["zona"].contiene(lat, lon).mean()))
    for h in horizontes:
        zona = h.prioritaria or next(iter(h.iamsar.values()))["zona"]
        u, v = flujo(caso.viento, [h.instante], True)(0, zona.lat, zona.lon)
        h.viento = rumbo(-u, -v) if u or v else 0.0, float(np.hypot(u, v))
        u, v = flujo(caso.corriente, [h.instante])(0, zona.lat, zona.lon)
        h.corriente = rumbo(u, v) if u or v else 0.0, float(np.hypot(u, v))
    if a.hacia_atras and nubes:
        if (h := max(horizontes, key=lambda h: h.varadas)).varadas > 0.05:
            avisos.append(f"Hace {h.horas:g} h, el {h.varadas:.0%} se encontraba en la costa: origen costero posible, no solo de mar abierto")
        avisos.append("En el cálculo retrospectivo debe considerarse la zona y no su centro: error del centro con boyas reales, unas 5 mn a 24 h y 9 mn a 48 h; "
                      "acierto de la zona amplia, 9 de cada 10 casos hasta 5 días, con superficie creciente")
    elif horizontes[-1].varadas > 0.05:
        avisos.append(f"A las {horizontes[-1].horas:g} h, el {horizontes[-1].varadas:.0%} de las partículas está en la costa: "
                      "incluir búsqueda por tierra")
        if any(h.iamsar for h in horizontes):
            avisos.append("El método IAMSAR no considera la costa: prevalece la zona Monte Carlo")
    flojos = [h.horas for h in horizontes for r in h.iamsar.values()
              if r["zona"].poc is not None and r["zona"].poc < 0.5]
    if flojos:
        avisos.append(f"El área IAMSAR contiene menos del 50 % de las partículas (desde {min(flojos):g} h): "
                      "superficie insuficiente con estos datos; aumentar el error de deriva o utilizar la zona Monte Carlo")
    return Resultado(caso, horizontes, avisos, [(m[0], r) for m, r in zip(nacer, cresta([m[1:] for m in nacer]))] if nacer else [], pista, nube[0] if nube else None)


def _avisos(caso):
    a, avisos = caso.ajustes, []
    series = {"viento": caso.viento, "corriente": caso.corriente}
    avisos += [f"Sin datos de {n}: cálculo realizado con valor nulo" for n, s in series.items() if s is None]
    fijas = [n for n, s in series.items() if s and s.es_constante]
    if fijas and a.horizontes_h[-1] > 12:
        avisos.append(f"Un solo dato de {' y de '.join(fijas)} para {a.horizontes_h[-1]:g} h: "
                      "fiabilidad reducida en los horizontes largos")
    if caso.es_derrota and "iamsar" in a.metodos:
        avisos.append("El método IAMSAR no se aplica a una derrota: solo Monte Carlo")
        if "montecarlo" not in a.metodos:
            raise ValueError("Una derrota necesita el método Monte Carlo")
    if "montecarlo" in a.metodos and a.costa:
        from opendrift.readers.reader_global_landmask import get_mask
        if not caso.travesia and get_mask().contains(caso.lon, caso.lat):
            avisos.append("La última posición se sitúa en tierra según la línea de costa del modelo: revisar coordenadas")
    return avisos
