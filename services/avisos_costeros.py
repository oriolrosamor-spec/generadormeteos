"""Avisos de fenómenos costeros de Meteoalerta (formato CAP) de AEMET, por zona litoral.

AEMET publica un feed RSS por zona (CAP_AFAZ633301_RSS.xml = «Litoral occidental asturiano»,
CAP_AFAZ633302_RSS.xml = «Litoral oriental asturiano») que apunta a los XML CAP de cada aviso.
Cada CAP trae nivel (amarillo, naranja, rojo), inicio, fin y el texto del aviso en español.
Aquí se lee el feed y los CAP y se devuelven los avisos que hay que dar ahora: los que están
en vigor o empiezan en las próximas 24 horas. Este módulo no depende de Streamlit; la descarga
se inyecta (fetch) para poder probarlo sin red.
"""
from __future__ import annotations

import io
import re
import tarfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

URL_FEED = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAZ{zona}_RSS.xml"
MAX_CAP_POR_ZONA = 20
HORIZONTE_HORAS = 24

NIVEL_EN = {"AMARILLO": "YELLOW", "NARANJA": "ORANGE", "ROJO": "RED"}
_NIVEL_POR_SEVERIDAD = {"MODERATE": "AMARILLO", "SEVERE": "NARANJA", "EXTREME": "ROJO"}

NO_DISPONIBLE_ES = "AVISO ESPECIAL NO DISPONIBLE"
NO_DISPONIBLE_EN = "SPECIAL WARNING NOT AVAILABLE"


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _hijo(el, nombre):
    return next((c for c in el if _local(c.tag) == nombre), None)


def _texto(el, nombre) -> str:
    c = _hijo(el, nombre)
    return (c.text or "").strip() if c is not None else ""


def _utc(texto: str) -> datetime:
    """Fecha ISO con zona (CAP la exige) -> UTC sin zona. Sin zona se toma hora peninsular."""
    t = texto.strip().replace("Z", "+00:00")
    d = datetime.fromisoformat(t)
    if d.tzinfo is None:
        d = d.replace(tzinfo=ZoneInfo("Europe/Madrid"))
    return d.astimezone(timezone.utc).replace(tzinfo=None)


_EXT_PAQUETE = r"\.(?:tar\.gz|tgz|tar|zip)"


def _enlaces(feed: bytes, base: str) -> tuple[list[str], list[str], list[str]]:
    """Del feed (RSS o Atom): (XML CAP de cada aviso, paquetes comprimidos, elementos que no se reconocen).

    Cada zona trae primero un elemento «Estado completo de avisos…» que enlaza a un fichero
    tar.gz con todos los avisos (no es un aviso: es un paquete). Se busca en el texto y en
    todos los atributos de cada elemento (<link>, <guid>, href, url...)."""
    raiz = ET.fromstring(feed)
    xmls, paquetes, raros = [], [], []
    for item in (e for e in raiz.iter() if _local(e.tag) in ("item", "entry")):
        candidatas = [" ".join(item.itertext())] + [v for e in item.iter() for v in e.attrib.values()]
        xml = paquete = None
        for c in candidatas:
            for m in re.finditer(r"(?:https?://|/)[^\s<>\"']+?(?:\.xml|" + _EXT_PAQUETE + r")(?![\w.])", c):
                url = urljoin(base, m.group(0))
                if re.search(_EXT_PAQUETE + "$", url):
                    paquete = paquete or url
                elif not re.search(r"_(?:RSS|ATOM)\.xml$", url):
                    xml = xml or url
        if xml:
            xmls.append(xml) if xml not in xmls else None
        elif paquete:
            paquetes.append(paquete) if paquete not in paquetes else None
        else:
            raros.append(re.sub(r"\s+", " ", ET.tostring(item, encoding="unicode"))[:500])
    return xmls, paquetes, raros


def urls_cap(feed: bytes, base: str = URL_FEED) -> list[str]:
    """Enlaces a los XML CAP que lista un feed. Feed sin avisos -> lista vacía.

    Los paquetes tar.gz del «estado completo» se saltan. Si el feed no tiene ningún XML ni
    paquete que se pueda leer, es un error (no se sabría qué avisos hay): mejor avisar de que
    no se pudo leer que dar la hoja sin avisos. El error lleva un trozo del feed para ver cómo viene."""
    xmls, paquetes, raros = _enlaces(feed, base)
    if raros and not xmls and not paquetes:
        raise ValueError(f"el feed no enlaza a ningún XML CAP: {raros[0]}")
    return xmls


def leer_paquete(raw: bytes) -> list[bytes]:
    """Los XML CAP de dentro de un paquete tar/tar.gz (sin pasar de unos límites razonables)."""
    salida = []
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tar:
        for m in tar:
            if m.isfile() and m.name.lower().endswith(".xml") and m.size < 2_000_000:
                salida.append(tar.extractfile(m).read())
            if len(salida) >= 200:
                break
    return salida


def parsear_cap(raw: bytes) -> dict | None:
    """Un XML CAP de AEMET -> {id, enviado, estado, tipo, referencias, nivel, fenomeno, inicio, fin, texto}.

    Se usa el bloque en español (o el primero que haya). Las fechas pasan a UTC."""
    raiz = ET.fromstring(raw)
    if _local(raiz.tag) != "alert":
        raise ValueError("no es un mensaje CAP")
    infos = [c for c in raiz if _local(c.tag) == "info"]
    if not infos:
        return None
    info = next((i for i in infos if _texto(i, "language").lower().startswith("es")), infos[0])
    parametros = {}
    for p in info:
        if _local(p.tag) in ("parameter", "eventCode"):
            parametros[_texto(p, "valueName")] = _texto(p, "value")
    nivel = parametros.get("AEMET-Meteoalerta nivel", "").upper() or \
        _NIVEL_POR_SEVERIDAD.get(_texto(info, "severity").upper(), "")
    inicio = _texto(info, "onset") or _texto(info, "effective")
    fin = _texto(info, "expires")
    if not inicio or not fin:
        raise ValueError("aviso CAP sin inicio o sin fin")
    texto = re.sub(r"\s+", " ", _texto(info, "description")).strip()
    return {
        "id": _texto(raiz, "identifier"),
        "enviado": _utc(_texto(raiz, "sent")) if _texto(raiz, "sent") else datetime.min,
        "estado": _texto(raiz, "status"),
        "tipo": _texto(raiz, "msgType"),
        "referencias": _texto(raiz, "references"),
        "nivel": nivel,
        "fenomeno": parametros.get("AEMET-Meteoalerta fenomeno", ""),
        "inicio": _utc(inicio),
        "fin": _utc(fin),
        "texto": texto,
    }


def vigentes(avisos: list[dict], ahora: datetime, horizonte_horas: int = HORIZONTE_HORAS) -> list[dict]:
    """Los avisos que hay que dar ahora: en vigor o que empiezan dentro del horizonte.

    Se descartan los de prueba, los cancelados, los ya sustituidos por una actualización (CAP:
    el mensaje nuevo cita al anterior en <references>) y, si aun así hay dos de la misma zona
    que se solapan, el enviado antes: AEMET tiene un solo nivel por zona y momento."""
    sustituidos = set()
    for a in avisos:
        if a["estado"].lower() == "actual":
            sustituidos |= {b["id"] for b in avisos if b["id"] and b["id"] in a["referencias"] and b is not a}
    candidatos = [
        a for a in avisos
        if a["estado"].lower() == "actual" and a["tipo"].lower() != "cancel" and a["id"] not in sustituidos
        and a["fin"] > ahora and a["inicio"] <= ahora + timedelta(hours=horizonte_horas)
        and (not a["fenomeno"] or a["fenomeno"].upper().startswith("CO"))
    ]
    elegidos = []
    for a in sorted(candidatos, key=lambda x: x["enviado"], reverse=True):
        if not any(a["inicio"] < b["fin"] and b["inicio"] < a["fin"] for b in elegidos):
            elegidos.append(a)
    return sorted(elegidos, key=lambda x: x["inicio"])


def avisos_de_zona(zona_id: str, ahora: datetime, fetch) -> list[dict]:
    """Avisos vigentes de una zona. fetch(url) -> bytes; cualquier fallo sube como excepción.

    Se leen los XML que lista el feed; si el feed solo trae el paquete del «estado completo»,
    se abre ese paquete."""
    feed = URL_FEED.format(zona=zona_id)
    xmls, paquetes, raros = _enlaces(_bajar(fetch, feed), feed)
    if raros and not xmls and not paquetes:
        raise ValueError(f"el feed no enlaza a ningún XML CAP: {raros[0]}")
    crudos = []
    if xmls:
        for u in xmls[:MAX_CAP_POR_ZONA]:
            crudos.append((u.rsplit("/", 1)[-1], _bajar(fetch, u)))
    else:
        for u in paquetes[:1]:
            try:
                crudos += [(f"{u.rsplit('/', 1)[-1]}#{i}", x) for i, x in enumerate(leer_paquete(_bajar(fetch, u)), 1)]
            except tarfile.TarError as e:
                raise ValueError(f"{u.rsplit('/', 1)[-1]}: no se pudo abrir el paquete ({e})") from e
    leidos, vistos = [], set()
    for nombre, raw in crudos:
        try:
            a = parsear_cap(raw)
        except Exception as e:
            raise type(e)(f"{nombre}: {e}") from e
        if a and a["id"] not in vistos:
            vistos.add(a["id"])
            leidos.append(a)
    return vigentes(leidos, ahora)


def _bajar(fetch, url: str) -> bytes:
    try:
        return fetch(url)
    except Exception as e:
        raise type(e)(f"{url.rsplit('/', 1)[-1]}: {e}") from e


def avisos_especiales(zonas: list[dict], fetch, ahora: datetime | None = None) -> dict:
    """{"avisos": [...], "errores": [zona, ...]} para las zonas de la configuración.

    zonas: [{"id": "633301", "es": "LITORAL OCCIDENTAL ASTURIANO", "en": "WESTERN ASTURIAS COAST"}].
    Una zona que no se pudo leer va a "errores": la hoja avisa de que no está disponible en vez
    de dejar la caja en blanco, que parecería «sin avisos»."""
    ahora = ahora or datetime.now(timezone.utc).replace(tzinfo=None)
    salida = {"avisos": [], "errores": []}
    for z in zonas:
        try:
            for a in avisos_de_zona(z["id"], ahora, fetch):
                salida["avisos"].append({**a, "zona_es": z["es"], "zona_en": z["en"]})
        except Exception as e:
            salida["errores"].append({**z, "motivo": f"{type(e).__name__}: {e}"[:400]})
    return salida
