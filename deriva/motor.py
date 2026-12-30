"""Un caso entra, todos los horizontes salen."""
from dataclasses import dataclass, field, replace
from datetime import datetime

import numpy as np

from . import iamsar, montecarlo
from .areas import Zona, mapa_probabilidad, rectangulo_de_particulas
from .geo import texto_posicion


@dataclass
class Horizonte:
    horas: float
    instante: datetime                          # UTC
    prioritaria: Zona | None = None             # Monte Carlo, todos los objetos juntos
    amplia: Zona | None = None
    celdas: list = field(default_factory=list)
    varadas: float = 0.0                        # fracción de partículas en la costa
    por_objeto: dict = field(default_factory=dict)  # {objeto: (prioritaria, amplia)}
    iamsar: dict = field(default_factory=dict)      # {objeto: resultado del método manual}


@dataclass
class Resultado:
    caso: object
    horizontes: list
    avisos: list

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

    def texto(self):
        a = self.caso.ajustes
        signo = "-" if a.hacia_atras else "+"
        lineas = [f"Última posición: {texto_posicion(self.caso.lat, self.caso.lon)} · {self.caso.t0:%d/%m/%Y %H:%M} UTC",
                  f"Objeto: {', '.join(self.caso.objetos)}"]
        for h in self.horizontes:
            lineas.append(f"\n{signo}{h.horas:g} h · {h.instante:%d/%m %H:%M} UTC")
            for nombre, zona in (("Prioritaria", h.prioritaria), ("Amplia", h.amplia)):
                if zona:
                    lineas.append(f"  {nombre:<12}{_describir(zona)}")
            for objeto, r in h.iamsar.items():
                lineas.append(f"  {'IAMSAR':<12}{_describir(r['zona'])} · {objeto} · E {r['error_probable_mn']:.1f} mn")
            if h.varadas:
                lineas.append(f"  En la costa: {h.varadas:.0%}")
        formula = "E = √(De²+X²+Y²), Manual SAR II" if a.formula_error == "manual" else "E = De + X, SARMAP"
        if "iamsar" in a.metodos and not self.caso.es_derrota:
            lineas.append(f"\nÁrea IAMSAR: {formula} · factor de seguridad {a.fs:g} · error de deriva {a.error_deriva:.1%}")
        return "\n".join(lineas + [f"AVISO: {x}" for x in self.avisos])


def _describir(z):
    poc = f" · POC {z.poc:.0%}" if z.poc is not None else ""
    return (f"{texto_posicion(z.lat, z.lon)} · {z.largo_mn:.1f} x {z.ancho_mn:.1f} mn"
            f" · eje {z.eje:03.0f}° · {z.area_mn2:.0f} mn²{poc}")


def calcular(caso):
    a = caso.ajustes
    avisos = _avisos(caso)
    horizontes = [Horizonte(h, caso.instante(h)) for h in a.horizontes_h]
    nubes = montecarlo.calcular(caso) if "montecarlo" in a.metodos else {}
    if nubes:
        for h in horizontes:
            for objeto, (lat, lon, _) in nubes[h.horas].items():
                h.por_objeto[objeto] = tuple(rectangulo_de_particulas(lat, lon, p)
                                             for p in (a.poc_prioritaria, a.poc_amplia))
            lat, lon, varada = (np.concatenate(c) for c in zip(*nubes[h.horas].values()))
            h.prioritaria = rectangulo_de_particulas(lat, lon, a.poc_prioritaria)
            h.amplia = rectangulo_de_particulas(lat, lon, a.poc_amplia)
            h.celdas = mapa_probabilidad(lat, lon)
            h.varadas = float(varada.mean())
    if "iamsar" in a.metodos and not caso.es_derrota:
        manual = iamsar.calcular(caso)
        for h in horizontes:
            h.iamsar = manual[h.horas]
            if nubes:
                for objeto, r in h.iamsar.items():
                    lat, lon, _ = nubes[h.horas][objeto]
                    r["zona"] = replace(r["zona"], poc=float(r["zona"].contiene(lat, lon).mean()))
    if horizontes[-1].varadas > 0.05:
        avisos.append(f"A las {horizontes[-1].horas:g} h, el {horizontes[-1].varadas:.0%} de las partículas está en la costa: "
                      "incluir búsqueda por tierra")
        if any(h.iamsar for h in horizontes):
            avisos.append("El método IAMSAR no tiene en cuenta la costa: aquí manda la zona Monte Carlo")
    flojos = [h.horas for h in horizontes for r in h.iamsar.values()
              if r["zona"].poc is not None and r["zona"].poc < 0.5]
    if flojos:
        avisos.append(f"El área IAMSAR contiene menos del 50 % de las partículas (desde {min(flojos):g} h): "
                      "con estos datos se queda pequeña; subir el error de deriva o usar la zona Monte Carlo")
    return Resultado(caso, horizontes, avisos)


def _avisos(caso):
    a, avisos = caso.ajustes, []
    series = {"viento": caso.viento, "corriente": caso.corriente}
    avisos += [f"Sin datos de {n}: se ha calculado como si no hubiera" for n, s in series.items() if s is None]
    fijas = [n for n, s in series.items() if s and s.es_constante]
    if fijas and a.horizontes_h[-1] > 12:
        avisos.append(f"Un solo dato de {' y de '.join(fijas)} para {a.horizontes_h[-1]:g} h: "
                      "no fiarse de los horizontes largos")
    if caso.es_derrota and "iamsar" in a.metodos:
        avisos.append("El método IAMSAR no se aplica a una derrota: solo Monte Carlo")
        if "montecarlo" not in a.metodos:
            raise ValueError("Una derrota necesita el método Monte Carlo")
    if "montecarlo" in a.metodos and a.costa:
        from opendrift.readers.reader_global_landmask import get_mask
        if get_mask().contains(caso.lon, caso.lat):
            avisos.append("La última posición cae en tierra según la línea de costa del modelo: revisar coordenadas")
    return avisos
