"""Hace `deriva/costas.json`: la costa de alrededor que no es ni España ni Argelia, de GeoNames (CC-BY 4.0): Mediterráneo francés y Córcega, Italia tirrena con
Cerdeña y Sicilia, Marruecos, Gibraltar, el Algarve, Túnez, Malta y Mónaco. Puertos, islas, cabos y poblaciones a menos de 2 mn del mar.
python -m deriva.validacion.costas CARPETA   (con FR.txt, IT.txt… de download.geonames.org/export/dump)"""
import json
import sys
from pathlib import Path

from .salidas import DE, _cerca_del_mar, _nombre
from ..hipotesis import llano

PAISES = {"FR": ("Francia", lambda la, lo: la < 43.95 and lo > 2.9), "IT": ("Italia", lambda la, lo: la < 44.5 and lo < 15.7 and not (la > 41 and lo > 14.4) and not (la > 43.5 and lo > 11)),
          "MA": ("Marruecos", lambda la, lo: la > 33.3), "GI": ("Gibraltar", lambda la, lo: True), "PT": ("Portugal", lambda la, lo: la < 38.8 and lo > -10),
          "TN": ("Túnez", lambda la, lo: la > 35), "MT": ("Malta", lambda la, lo: True), "MC": ("Mónaco", lambda la, lo: True)}
POBLACION = 1500            # más pequeñas, solo si son puerto


def lugares(texto, pais, dentro):
    """[[nombre, lat, lon, tipo, país, habitantes, [otros nombres]]]"""
    for linea in texto.splitlines():
        f = linea.split("\t")
        lat, lon, habitantes = float(f[4]), float(f[5]), int(f[14] or 0)
        tipo = DE.get(f[7]) or ("pueblo" if f[6] == "P" and f[7] not in ("PPLQ", "PPLH", "PPLX", "PPLW") and habitantes >= POBLACION else None)
        if tipo in (None, "playa", "cala", "faro") or not dentro(lat, lon) or not _cerca_del_mar(lat, lon, 2):
            continue
        plano = lambda t: "".join(c for c in llano(t) if c.isascii() and c.isalnum())
        otros = {plano(x): x for x in f[3].split(",") if len(x) > 3 and all(ord(c) < 0x250 or c in "’‘" for c in x) and not (x.isupper() and len(x) < 6)}
        otros.pop(plano(f[1]), None)
        yield [_nombre(f[1]), round(lat, 4), round(lon, 4), tipo, pais, habitantes, sorted(otros.values())[:25 if tipo == "pueblo" else 6]]


if __name__ == "__main__":
    todos = sorted(x for k, (pais, dentro) in PAISES.items() for x in lugares(Path(sys.argv[1], k + ".txt").read_text(encoding="utf-8"), pais, dentro))
    Path(__file__).parents[1].joinpath("costas.json").write_text(json.dumps({"fuente": "GeoNames, CC-BY 4.0 geonames.org", "lugares": todos}, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8")
    print(len(todos), "lugares")
