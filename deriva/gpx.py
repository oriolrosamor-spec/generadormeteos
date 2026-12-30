"""Zonas de un horizonte en GPX, para plóter, tableta o conversor."""
from xml.sax.saxutils import escape


def gpx(horizonte, signo="+"):
    lineas = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<gpx version="1.1" creator="deriva" xmlns="http://www.topografix.com/GPX/1/1">']
    zonas = [("PRIORITARIA", horizonte.prioritaria), ("AMPLIA", horizonte.amplia)]
    zonas += [(f"IAMSAR {o}", r["zona"]) for o, r in horizonte.iamsar.items()]
    zonas = [(escape(f"{n} {signo}{horizonte.horas:g}h"), z) for n, z in zonas if z]
    for nombre, z in zonas:
        lineas.append(f'<wpt lat="{z.lat:.6f}" lon="{z.lon:.6f}"><name>{nombre}</name></wpt>')
    for nombre, z in zonas:
        vertices = z.vertices + z.vertices[:1]
        puntos = "".join(f'<rtept lat="{la:.6f}" lon="{lo:.6f}"/>' for la, lo in vertices)
        lineas.append(f"<rte><name>{nombre}</name>{puntos}</rte>")
    return "\n".join(lineas + ["</gpx>"])
