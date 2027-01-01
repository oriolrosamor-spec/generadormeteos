"""Hace `deriva/nomenclator.json`: puertos, playas, calas, cabos, islas, faros y poblaciones de la costa española.
Con las páginas del WFS del Nomenclátor del IGN (gn:NamedPlace, casillas de 0,5° que tocan costa): python -m deriva.validacion.nomenclator carpeta"""
import html
import json
import re
import sys
from pathlib import Path

import numpy as np

from ..nomenclator import TIPOS
from .lugares import GRANDES

DE = {"Puerto": "puerto", "Instalación portuaria": "puerto", "Vía Martítima": "puerto", "Playa": "playa", "Entrante costero y estrecho marítimo": "cala", "Saliente costero": "cabo",
      "Otro relieve costero": "cala", "Isla marítima": "isla", "Municipio": "pueblo", "Capital de municipio": "pueblo", "Entidad singular": "pueblo", "Núcleos de población": "pueblo",
      "Entidad menor de población": "pueblo", "Entidad colectiva": "pueblo"}
CERCA_MN = {"pueblo": 1.5, "puerto": 1.5, "playa": 1.5, "faro": 1.5}        # «puerto» también es un paso de montaña mal puesto; las playas de río no interesan


def _a_menos_de(lat, lon, mn):
    from opendrift.readers.reader_global_landmask import get_mask
    hay = np.zeros(len(lat), bool)
    for r in (mn / 3, mn * 2 / 3, mn):
        for a in np.arange(16) * np.pi / 8:
            hay |= ~np.asarray(get_mask().contains_many(lon + r / 60 * np.sin(a) / np.cos(np.radians(lat)), lat + r / 60 * np.cos(a)))
    return hay


def leer(ficheros):
    vistos, municipios = set(), set()
    for f in ficheros:
        for m in re.findall(r"<gn:NamedPlace .*?</gn:NamedPlace>", Path(f).read_text(encoding="utf-8"), re.S):
            p, t = re.search(r"<gml:pos>([^<]*)", m), re.search(r"CharacterString[^>]*>([^<]*)", m)
            if not p:
                continue
            tipo = DE.get(html.unescape(t[1]) if t else "")
            lat, lon = (round(float(v), 4) for v in p[1].split()[:2])
            if t and t[1] == "Capital de municipio":
                municipios.add((html.unescape(re.search(r"<gn:text>([^<]*)", m)[1]).strip(), lat, lon))
            for n in re.findall(r"<gn:text>([^<]*)", m):
                n = html.unescape(n).strip()
                suyo = tipo or ("faro" if re.match(r"(?:el |es |lo |o )?far[eo]?l? ", n.lower()) else None)
                if suyo and n.lower() not in GRANDES and len(n) > 2:
                    vistos.add((suyo, n, lat, lon))
    lista = sorted(vistos)
    lat, lon = (np.array([x[k] for x in lista], float) for k in (2, 3))
    vale = np.ones(len(lista), bool)
    for tipo, mn in CERCA_MN.items():
        k = np.array([i for i, x in enumerate(lista) if x[0] == tipo], int)
        if len(k):
            vale[k] = _a_menos_de(lat[k], lon[k], mn)
    # El mismo pueblo viene como municipio, capital y núcleo: uno por nombre y sitio.
    salida, puestos = [], set()
    for x, v in zip(lista, vale):
        k = (x[0], x[1].lower(), round(x[2] * 20), round(x[3] * 20))
        if v and k not in puestos:
            puestos.add(k)
            salida.append([list(TIPOS).index(x[0]), *x[1:]])
    return salida, sorted(municipios)


if __name__ == "__main__":
    d, m = leer(sorted(Path(sys.argv[1]).glob("*.xml")))
    Path(__file__).parents[1].joinpath("nomenclator.json").write_text(json.dumps(
        {"fuente": "Nomenclátor Geográfico Básico de España (NGBE), CC-BY 4.0 ign.es", "municipios": m, "lugares": d}, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8")
    print(len(d), {t: sum(x[0] == i for x in d) for i, t in enumerate(TIPOS)})
