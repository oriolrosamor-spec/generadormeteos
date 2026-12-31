"""python -m deriva 39.30 2.60 "2026-12-30 08:00" --objeto persona --viento 270/20 --corriente 090/0.5"""
import argparse
import json
from datetime import datetime, timezone

from . import Ajustes, Caso, Serie, calcular
from .datos import COMBINAR, preparar
from .geo import leer_coordenada
from .objetos import NOMBRES


def _serie(texto):
    try:
        direccion, nudos = texto.split("/")
        return Serie.constante(float(direccion), float(nudos.replace(",", ".")))
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"se espera dirección/nudos, por ejemplo 270/20 ({e})")


def main():
    p = argparse.ArgumentParser(prog="python -m deriva", description="Zonas de búsqueda por horizonte")
    p.add_argument("lat", type=leer_coordenada)
    p.add_argument("lon", type=leer_coordenada)
    p.add_argument("hora", type=lambda t: datetime.fromisoformat(t).replace(tzinfo=timezone.utc), help="hora UTC")
    p.add_argument("--objeto", action="append", help="; ".join(NOMBRES))
    p.add_argument("--viento", type=_serie, help="DESDE/nudos; si falta, automático")
    p.add_argument("--corriente", type=_serie, help="HACIA/nudos; si falta, automática")
    p.add_argument("--horas", type=float, nargs="+", default=Ajustes.horizontes_h)
    p.add_argument("--atras", action="store_true", help="de dónde pudo venir")
    p.add_argument("--combinar", choices=tuple(COMBINAR), default="corriente", help="qué modelos se combinan, en vez de usar solo el recomendado")
    p.add_argument("--geojson", help="fichero de salida para el mapa")
    a = p.parse_args()
    try:
        caso, avisos, _ = preparar(Caso(a.lat, a.lon, a.hora, tuple(a.objeto or ["persona"]), a.viento, a.corriente,
                                      ajustes=Ajustes(horizontes_h=tuple(a.horas), hacia_atras=a.atras)), a.combinar)
        r = calcular(caso)
        r.avisos[:0] = avisos
    except ValueError as e:
        p.error(str(e))
    print(r.texto())
    if a.geojson:
        with open(a.geojson, "w", encoding="utf-8") as f:
            json.dump(r.geojson(), f)


main()
