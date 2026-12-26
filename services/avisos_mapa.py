"""Avisos que afectan a cada CCS, para los pines del mapa.

Alta mar: los mismos que salen en el boletín. Costeros: AEMET da un único texto
por comunidad, que se asigna a los centros cuyas zonas nombra."""
import re
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from services.extractor_ccs import _coincide, avisos_alta_mar, fetch_parsed_xml
from services.motor_palma import limpiar_texto

_SIN_AVISO = re.compile(r"NO HAY (?:NING[UÚ]N )?AVISOS?\.?|NO SE ESPERAN CONDICIONES DE AVISO(?: EN NINGUNA ZONA)?\.?")
# «en el resto», «entre X e Y», «al sur de X»: no basta con mirar qué lugares se nombran.
_AMBIGUO = re.compile(r"\b(?:RESTO|TOD[AO]S?|ENTRE|AL (?:[NSEW]{1,2}|NORTE|SUR|ESTE|OESTE|NORD?ESTE|NOROESTE|SURESTE|SUDESTE|SUROESTE) DE)\b")


def _lugares(root, info):
    """Nombres por los que un aviso costero puede referirse a las aguas de este centro."""
    lugares = {f.upper() for f in info.get("filtro_ac", [])}
    # También los de alta mar («Estrecho» para Algeciras), salvo que aquí sean la costa de otro («Cádiz» para Huelva).
    costas = [limpiar_texto(z.get("nombre")).upper() for z in root.findall(".//zona")]
    lugares |= {f.upper() for f in info.get("filtro_am", []) if not any(_nombra(c, [f.upper()]) for c in costas)}
    for zona in root.findall(".//zona"):    # la provincia: Tarifa y Algeciras están en «Aguas costeras de Cádiz»
        nombres = [limpiar_texto(z.get("nombre")).upper() for z in [zona, *zona.findall(".//subzona")]]
        if any(_coincide(n, info.get("filtro_ac", [])) for n in nombres):
            lugares.add(re.sub(r"^AGUAS COSTERAS DEL? ", "", nombres[0]))
    return lugares


def _nombra(texto, lugares):
    return any(re.search(rf"\b{re.escape(p)}\b", texto) for p in lugares)


def afecta(texto, propios, ajenos):
    """Ante la duda, sí: un pin rojo de más es mejor que un «sin avisos» falso."""
    if _nombra(texto, propios) or _AMBIGUO.search(texto) or not _nombra(texto, ajenos):
        return True
    return any(re.search(rf"\bHASTA (?:EL |LA |LAS )?{re.escape(p)}\b", texto) for p in ajenos)


@st.cache_data(ttl=60, show_spinner=False)
def avisos_por_ccs(ccs_data: dict) -> dict:
    """{ccs: (avisos, completo)}. completo es False si no se pudo consultar alguna fuente."""
    ficheros = sorted({x for i in ccs_data.values() for x in i.get("xml_avisos", []) + i.get("xml_costeros", [])})

    def descargar(nombre):
        try:
            return fetch_parsed_xml(nombre)
        except Exception as e:
            print(f"Mapa: {nombre}: {type(e).__name__}: {e}")
            return None
    with ThreadPoolExecutor(len(ficheros) or 1) as ex:    # a la vez: con AEMET caída cada uno tarda en rendirse
        xml = dict(zip(ficheros, ex.map(descargar, ficheros)))

    salida = {}
    for cid, info in ccs_data.items():
        avisos, completo = [], True
        for f in info.get("xml_avisos", []):
            if xml[f] is None:
                completo = False
            else:
                avisos += [f"{zona}: {t}" for zona, t in avisos_alta_mar(xml[f], info) if not _SIN_AVISO.fullmatch(t)]
        for f in info.get("xml_costeros", []):
            nodos = [] if xml[f] is None else xml[f].findall(".//aviso")
            if not nodos:
                completo = False
                continue
            propios = _lugares(xml[f], info)
            ajenos = set().union(*(_lugares(xml[f], i) for i in ccs_data.values() if f in i.get("xml_costeros", []))) - propios
            for n in nodos:
                t = limpiar_texto(n.findtext(".//texto")).upper()
                if t and not _SIN_AVISO.fullmatch(t) and afecta(t, propios, ajenos):
                    avisos.append(f"COSTERO: {t}")
        salida[cid] = (list(dict.fromkeys(avisos)), completo)
    return salida
