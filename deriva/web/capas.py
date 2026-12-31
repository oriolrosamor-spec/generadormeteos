"""Capas del usuario: SHP, KML, KMZ y GPX pasados a GeoJSON en latitud y longitud. Nada sale de este ordenador."""
import base64
import binascii
import io
import json
import math
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

MAX_BYTES = 60_000_000      # ya descomprimido
MAX_VERTICES = 400_000
PARTES_SHP = {".shp", ".shx", ".dbf", ".prj", ".cpg"}
SUELTOS = {".kml", ".kmz", ".gpx"}
ROTULOS = ("name", "nombre", "nom", "title", "titulo", "etiqueta", "label", "id")


class Archivo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(max_length=300)
    datos: str  # base64


class Importar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archivos: list[Archivo] = Field(min_length=1, max_length=40)


def importar(p):
    """{'capas': [{nombre, geojson}], 'avisos': [texto]}"""
    ficheros = {}
    for a in p.archivos:
        try:
            _anadir(ficheros, a.nombre, base64.b64decode(a.datos, validate=True))
        except binascii.Error:
            raise ValueError(f"{a.nombre}: ha llegado estropeado") from None
    capas, avisos = [], []
    for nombre, contenido in ficheros.items():
        tipo = Path(nombre).suffix.lower()
        if tipo in PARTES_SHP - {".shp"}:
            continue
        if tipo == ".shp":
            rasgos, aviso = _shp(ficheros, nombre)
        else:
            rasgos, aviso = (_gpx if tipo == ".gpx" else _kml)(_xml(nombre, contenido)), None
        if aviso:
            avisos.append(f"{nombre}: {aviso}")
        rasgos = [r for r in rasgos if r["geometry"]]
        if not rasgos:
            avisos.append(f"{nombre}: no tiene puntos, líneas ni polígonos")
            continue
        _comprobar(nombre, rasgos)
        capas.append({"nombre": nombre, "geojson": {"type": "FeatureCollection", "features": rasgos}})
    if not capas:
        raise ValueError(". ".join(avisos) or "Falta el fichero .shp: elige juntos el .shp, .shx, .dbf y .prj, o un .zip con todos")
    return {"capas": capas, "avisos": avisos}


def _anadir(ficheros, nombre, contenido):
    nombre, tipo = PurePosixPath(nombre.replace("\\", "/")).name, Path(nombre).suffix.lower()
    if tipo in (".zip", ".kmz"):
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                dentro = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX")
                          and Path(i.filename).suffix.lower() in ({".kml"} if tipo == ".kmz" else PARTES_SHP | SUELTOS)]
                if sum(i.file_size for i in dentro) > MAX_BYTES:
                    raise ValueError(f"{nombre}: es demasiado grande")
                if not dentro:
                    raise ValueError(f"{nombre}: dentro no hay ningún SHP, KML ni GPX")
                for i in dentro:
                    suyo = PurePosixPath(i.filename.replace("\\", "/")).name
                    datos = z.read(i)
                    if tipo == ".kmz":
                        ficheros[_libre(ficheros, Path(nombre).stem + ".kml" if len(dentro) == 1 else f"{Path(nombre).stem} · {suyo}")] = datos
                    elif suyo.lower().endswith(".kmz"):
                        _anadir(ficheros, suyo, datos)
                    else:
                        ficheros[suyo] = datos
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError):  # roto o con contraseña
            raise ValueError(f"{nombre}: no se puede abrir") from None
    elif tipo in PARTES_SHP | SUELTOS:
        ficheros[nombre] = contenido
    else:
        raise ValueError(f"{nombre}: solo se admiten SHP, KML, KMZ y GPX")
    if sum(map(len, ficheros.values())) > MAX_BYTES:
        raise ValueError("Demasiado grande: prueba con menos capas a la vez")


def _libre(ficheros, nombre):
    n, base = 2, nombre
    while nombre in ficheros:
        nombre, n = f"{Path(base).stem} ({n}){Path(base).suffix}", n + 1
    return nombre


def _comprobar(nombre, rasgos):
    vertices = 0

    def mirar(c):
        nonlocal vertices
        if isinstance(c[0], (int, float)):
            vertices += 1
            if not (all(map(math.isfinite, c[:2])) and abs(c[0]) <= 180 and abs(c[1]) <= 90):
                raise ValueError(f"{nombre}: las coordenadas no son latitud y longitud")
        else:
            for x in c:
                mirar(x)
    for r in rasgos:
        for g in r["geometry"].get("geometries", [r["geometry"]]):
            if g.get("coordinates"):
                mirar(g["coordinates"])
    if vertices > MAX_VERTICES:
        raise ValueError(f"{nombre}: tiene demasiados puntos para el mapa")


# ---------- SHP ----------
def _shp(ficheros, nombre):
    import geopandas
    raiz = Path(nombre).stem.lower()
    partes = {Path(n).suffix.lower(): c for n, c in ficheros.items() if Path(n).stem.lower() == raiz}
    if ".shx" not in partes:
        raise ValueError(f"{nombre}: falta su fichero .shx")
    with tempfile.TemporaryDirectory() as carpeta:
        for tipo, contenido in partes.items():
            if tipo in PARTES_SHP:
                (Path(carpeta) / f"capa{tipo}").write_bytes(contenido)
        try:
            tabla = geopandas.read_file(Path(carpeta) / "capa.shp")
        except Exception:  # cada fallo de GDAL tiene su clase
            raise ValueError(f"{nombre}: no se puede leer") from None
    aviso = None
    if tabla.crs is None:
        aviso = "no dice su sistema de coordenadas (.prj); se ha leído como latitud y longitud"
    else:
        tabla = tabla.to_crs(4326)
    textos = [c for c in tabla.columns if c != tabla.geometry.name]
    rotulo = next((c for r in ROTULOS for c in textos if c.lower() == r), None)
    formas = json.loads(tabla.geometry.to_json(drop_id=True))["features"]
    nombres = [None if rotulo is None or v is None or v != v else str(v)[:120] for v in (tabla[rotulo] if rotulo else [None] * len(tabla))]
    return [_rasgo(f["geometry"], n) for f, n in zip(formas, nombres)], aviso


# ---------- KML y GPX ----------
def _xml(nombre, contenido):
    if b"<!ENTITY" in contenido:
        raise ValueError(f"{nombre}: no se admite")
    try:
        return ET.fromstring(contenido)
    except ET.ParseError:
        raise ValueError(f"{nombre}: no se puede leer") from None


def _rasgo(geometria, nombre):
    return {"type": "Feature", "properties": {"nombre": nombre}, "geometry": geometria}


def _suyo(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _hijo(e, *camino):
    for paso in camino:
        e = next((h for h in e if _suyo(h) == paso), None)
        if e is None:
            return None
    return e


def _texto(e, *camino):
    h = _hijo(e, *camino)
    return (h.text or "").strip()[:120] or None if h is not None else None


def _linea(texto, separador=","):
    try:
        return [[float(x) for x in p.split(separador)[:2]] for p in (texto or "").split()]
    except ValueError:
        raise ValueError("Hay coordenadas que no son números") from None


def _forma(e):
    tipo = _suyo(e)
    if tipo == "Polygon":
        anillos = [_linea(c.text) for borde in ("outerBoundaryIs", "innerBoundaryIs") for h in e if _suyo(h) == borde
                   for c in h.iter() if _suyo(c) == "coordinates"]
        return [{"type": "Polygon", "coordinates": anillos}] if anillos and len(anillos[0]) > 2 else []
    if tipo in ("Point", "LineString", "LinearRing"):
        c = _hijo(e, "coordinates")
        puntos = _linea(c.text if c is not None else "")
        if tipo == "Point":
            return [{"type": "Point", "coordinates": puntos[0]}] if puntos else []
        return [{"type": "LineString", "coordinates": puntos}] if len(puntos) > 1 else []
    if tipo == "Track":
        puntos = [_linea("_".join((c.text or "").split()), "_")[0] for c in e if _suyo(c) == "coord" and (c.text or "").strip()]
        return [{"type": "LineString", "coordinates": puntos}] if len(puntos) > 1 else []
    return [f for h in e for f in _forma(h)] if tipo in ("MultiGeometry", "MultiTrack") else []


def _junta(formas):
    return None if not formas else formas[0] if len(formas) == 1 else {"type": "GeometryCollection", "geometries": formas}


def _kml(raiz):
    return [_rasgo(_junta([f for h in p for f in _forma(h)]), _texto(p, "name")) for p in raiz.iter() if _suyo(p) == "Placemark"]


def _gpx(raiz):
    def punto(e):
        try:
            return [float(e.get("lon")), float(e.get("lat"))]
        except (TypeError, ValueError):
            raise ValueError("Hay puntos del GPX sin posición") from None
    salida = [_rasgo({"type": "Point", "coordinates": punto(e)}, _texto(e, "name")) for e in raiz if _suyo(e) == "wpt"]
    for e in raiz:
        tramos = [e] if _suyo(e) == "rte" else [s for s in e if _suyo(s) == "trkseg"] if _suyo(e) == "trk" else []
        lineas = [[punto(p) for p in t if _suyo(p) in ("rtept", "trkpt")] for t in tramos]
        salida.append(_rasgo(_junta([{"type": "LineString", "coordinates": x} for x in lineas if len(x) > 1]), _texto(e, "name")))
    return [r for r in salida if r["geometry"]]
