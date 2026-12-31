"""Hace `deriva/salidas.json`: poblaciones de la costa de Argelia, con el `cities.json` de npm (GeoNames, CC-BY 4.0).
python -m deriva.validacion.salidas cities.json"""
import json
import sys
from pathlib import Path


def _cerca_del_mar(lat, lon, mn=5):
    import numpy as np
    from opendrift.readers.reader_global_landmask import get_mask
    r = np.arange(16) * np.pi / 8
    return not np.all(get_mask().contains_many(lon + mn / 60 * np.sin(r) / np.cos(np.radians(lat)), lat + mn / 60 * np.cos(r)))


if __name__ == "__main__":
    sitios = sorted((c["name"], round(float(c["lat"]), 4), round(float(c["lng"]), 4)) for c in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
                    if c["country"] == "DZ" and float(c["lat"]) > 34.9 and _cerca_del_mar(float(c["lat"]), float(c["lng"])))
    Path(__file__).parents[1].joinpath("salidas.json").write_text(json.dumps(
        {"fuente": "GeoNames, CC-BY 4.0 geonames.org", "lugares": sitios}, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n["), encoding="utf-8")
    print(len(sitios), "sitios")
