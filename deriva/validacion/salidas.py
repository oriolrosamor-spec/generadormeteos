"""Hace `deriva/salidas.json`: la costa de Argelia, de GeoNames (CC-BY 4.0). `lugares`, las poblaciones grandes, con el `cities.json` de npm;
`mas`, puertos, playas, calas, cabos, islas, faros y pueblos con sus otros nombres, con el DZ.txt de download.geonames.org.
python -m deriva.validacion.salidas cities.json DZ.txt"""
import json
import re
import unicodedata
import sys
from pathlib import Path


def _cerca_del_mar(lat, lon, mn=5):
    import numpy as np
    from opendrift.readers.reader_global_landmask import get_mask
    r = np.arange(16) * np.pi / 8
    return not np.all(get_mask().contains_many(lon + mn / 60 * np.sin(r) / np.cos(np.radians(lat)), lat + mn / 60 * np.cos(r)))


DE = {"PRT": "puerto", "HBR": "puerto", "MAR": "puerto", "BCH": "playa", "COVE": "cala", "BAY": "cala", "GULF": "cala", "RDST": "cala", "CAPE": "cabo", "PT": "cabo", "PROM": "cabo", "HDLD": "cabo", "PEN": "cabo",
      "ISL": "isla", "ISLS": "isla", "ISLT": "isla", "RK": "isla", "LTHSE": "faro"}


def _nombre(n):
    """«Dellys Fishing Port» -> «Port de Dellys»."""
    m = re.fullmatch(r"(.+?) (?:Fishing |Ferry )?Port", n)
    return f"Port de {m[1]}" if m else n


def resto(texto):
    """[[nombre, lat, lon, tipo, [otros nombres]]] de la costa, a menos de 2 mn del mar."""
    salida = []
    for linea in texto.splitlines():
        f = linea.split("\t")
        lat, lon, tipo = float(f[4]), float(f[5]), DE.get(f[7]) or ("pueblo" if f[6] == "P" and f[7] not in ("PPLQ", "PPLH") else None)
        if lat < 34.9 or not tipo or not _cerca_del_mar(lat, lon, 2):
            continue
        plano = lambda t: "".join(c for c in unicodedata.normalize("NFD", t.lower()) if c.isascii() and c.isalnum())
        otros = {plano(x): x for x in f[3].split(",") if len(x) > 3 and all(ord(c) < 0x250 or c in "’‘" for c in x) and not (x.isupper() and len(x) < 5)}
        otros.pop(plano(f[1]), None)
        salida.append([_nombre(f[1]), round(lat, 4), round(lon, 4), tipo, sorted(otros.values())[:12]])
    return sorted(salida)


if __name__ == "__main__":
    sitios = sorted((c["name"], round(float(c["lat"]), 4), round(float(c["lng"]), 4)) for c in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
                    if c["country"] == "DZ" and float(c["lat"]) > 34.9 and _cerca_del_mar(float(c["lat"]), float(c["lng"])))
    mas = resto(Path(sys.argv[2]).read_text(encoding="utf-8"))
    Path(__file__).parents[1].joinpath("salidas.json").write_text(json.dumps(
        {"fuente": "GeoNames, CC-BY 4.0 geonames.org", "lugares": sitios, "mas": mas}, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8")
    print(len(sitios), "poblaciones y", len(mas), "lugares")
