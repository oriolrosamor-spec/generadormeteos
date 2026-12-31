"""Hace `deriva/lugares.json` con las páginas del WFS del Nomenclátor del IGN (gn:NamedPlace, Baleares: 38.5,1.0,40.2,4.5).
python -m deriva.validacion.lugares pagina1.xml pagina2.xml …"""
import html
import json
import re
import sys
from pathlib import Path

# De lo que antes se piensa al oír el nombre a lo que menos.
ORDEN = {"Isla marítima": 0, "Municipio": 1, "Capital de municipio": 1, "Entidad singular": 2, "Núcleos de población": 2, "Entidad menor de población": 2,
         "Instalación portuaria": 3, "Saliente costero": 4, "Entrante costero y estrecho marítimo": 4, "Otro relieve costero": 4, "Playa": 5}
GRANDES = {"mallorca", "menorca", "eivissa", "ibiza", "formentera", "illa de mallorca", "illa de menorca", "illa d'eivissa", "illa de formentera"}  # «al sur de Mallorca» no es un punto


def leer(ficheros):
    vistos = set()
    for f in ficheros:
        for m in re.findall(r"<gn:NamedPlace .*?</gn:NamedPlace>", Path(f).read_text(encoding="utf-8"), re.S):
            p, t = re.search(r"<gml:pos>([^<]*)", m), re.search(r"CharacterString[^>]*>([^<]*)", m)
            tipo = html.unescape(t[1]) if t else ""
            if not p:
                continue
            lat, lon = (round(float(v), 5) for v in p[1].split()[:2])
            for n in re.findall(r"<gn:text>([^<]*)", m):
                n, orden = html.unescape(n).strip(), ORDEN.get(tipo)
                if orden is None and re.match(r"(?:el |es |lo )?far[eo]? ", n.lower()):
                    orden = 4                      # los faros vienen como edificios
                if orden is not None and n.lower() not in GRANDES and len(n) > 2:
                    vistos.add((orden, n, lat, lon))
    return sorted(vistos)


if __name__ == "__main__":
    lugares = leer(sys.argv[1:])
    Path(__file__).parents[1].joinpath("lugares.json").write_text(json.dumps(
        {"fuente": "Nomenclátor Geográfico Básico de España (NGBE), CC-BY 4.0 ign.es", "lugares": lugares}, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8")
    print(len(lugares), "nombres")
