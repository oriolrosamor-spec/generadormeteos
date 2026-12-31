from __future__ import annotations
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit as st
from services.traductor import traducir_en
from services.avisos_costeros import avisos_especiales
from services.motor_palma import (
    AVISOS_CAIDOS_EN,
    AVISOS_CAIDOS_ES,
    parsear_avisos,
    partir_vto_mar,
    normalizar_estilo_omm_es,
    expandir_fechas_aviso,
    descargar_bytes,
    parsear_xml,
    limpiar_texto,
)

BASE_URL = "https://www.aemet.es/xml/maritima/"

@st.cache_data(ttl=300, show_spinner=False)
def fetch_parsed_xml(filename: str):
    raw = descargar_bytes(f"{BASE_URL}{filename}", intentos=2)
    return parsear_avisos(raw) if filename.startswith("WO") else parsear_xml(raw)

@st.cache_data(ttl=300, show_spinner=False)
def fetch_bytes(url: str) -> bytes:
    """Descarga cualquier URL de AEMET (feeds y XML CAP de avisos). Un fallo no se guarda en caché."""
    return descargar_bytes(url, intentos=2)

def avisos_especiales_ccs(ccs_info: dict, ahora=None):
    """Avisos de costeros vigentes de las zonas del CCS: {"avisos": [...], "errores": [...]}.

    None si el CCS no tiene zonas de avisos costeros en la configuración."""
    zonas = ccs_info.get("avisos_costeros")
    return avisos_especiales(zonas, fetch_bytes, ahora) if zonas else None

def fin_prediccion(filename: str, zona_horaria: str | None = None):
    """Hasta cuándo vale la predicción de un XML marítimo de AEMET, en UTC, o None si no se puede leer.

    Sale de <prediccion><fin> (y, si falta, de <origen><fin>), por ejemplo 2027-01-01T08:00:00.
    En alta mar AEMET lo da en UTC. En las costeras lo da en hora oficial (su web lo rotula
    «official time»): se pasa zona_horaria="Europe/Madrid" y aquí se convierte a UTC.
    No inventa nada: si el XML no está o no trae la etiqueta, devuelve None.
    """
    try:
        root = fetch_parsed_xml(filename)
        texto = root.findtext("prediccion/fin") or root.findtext("origen/fin")
        if not texto or not texto.strip():
            return None
        fin = datetime.fromisoformat(texto.strip())
        if zona_horaria and fin.tzinfo is None:
            fin = fin.replace(tzinfo=ZoneInfo(zona_horaria)).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        return fin
    except Exception:
        return None

def tendencia_costera(filenames: list[str]) -> str | None:
    """Texto de <tendencia> (tendencia de los avisos para las 24 h siguientes) del primer XML costero que lo traiga."""
    for filename in filenames:
        try:
            texto = limpiar_texto(fetch_parsed_xml(filename).findtext("tendencia/texto") or "")
        except Exception:
            continue
        if texto:
            return texto
    return None

def _coincide(nombre: str, filtros: list[str]) -> bool:
    if not filtros:
        return True
    nom_up = nombre.upper()
    return any(f.upper() in nom_up for f in filtros)

def avisos_alta_mar(root, ccs_info: dict) -> list[tuple[str, str]]:
    """(zona, texto) de los avisos de un XML WO que caen en las zonas del centro."""
    avisos = []
    for az in root.findall(".//zona"):
        nom_z = limpiar_texto(az.get("nombre") or az.get("id") or "").upper()
        texto = limpiar_texto(az.findtext(".//texto")).upper()
        if nom_z and texto and _coincide(nom_z, ccs_info.get("filtro_am", [])):
            avisos.append((nom_z, texto))
    return avisos

def calcular_turno_ccs(horarios_utc: list[str]):
    ahora_utc = datetime.now(ZoneInfo("UTC"))
    hm_now = ahora_utc.hour * 60 + ahora_utc.minute
    horarios_ord = sorted(horarios_utc)

    idx_actual = None
    for i, h_str in enumerate(horarios_ord):
        hh, mm = map(int, h_str.split(":"))
        if hm_now <= hh * 60 + mm + 5:
            idx_actual = i
            break

    if idx_actual is None:
        # Ya pasó el último turno de hoy: preparamos el METEO1 de mañana
        dt_emision = ahora_utc + timedelta(days=1)
        idx_actual = 0
    else:
        dt_emision = ahora_utc

    f_str = dt_emision.strftime("%y%m%d")
    m_num = f"METEO{idx_actual + 1}"
    cab_utc = horarios_ord[idx_actual]

    idx_sig = (idx_actual + 1) % len(horarios_ord)
    hora_sig = horarios_ord[idx_sig]
    # Si el siguiente turno da la vuelta al reloj o ya estamos en el día siguiente
    if dt_emision.date() > ahora_utc.date() or (idx_sig == 0 and len(horarios_ord) > 1):
        prox_es = f"MAÑANA A LAS {hora_sig} HORAS UTC"
        prox_en = f"TOMORROW AT {hora_sig} HOURS UTC"
    else:
        prox_es = f"HOY A LAS {hora_sig} HORAS UTC"
        prox_en = f"TODAY AT {hora_sig} HOURS UTC"

    return f_str, m_num, cab_utc, prox_en, prox_es

def extraer_boletin_ccs(ccs_id: str, ccs_info: dict, horarios_activos: list[str], tarifa: str):
    f_str, m_num, cab_utc, prox_en, prox_es = calcular_turno_ccs(horarios_activos)
    ahora_utc = datetime.now(ZoneInfo("UTC"))

    if ccs_id == "CCS_PALMA":
        from services.motor_palma import obtener_datos
        av_en, av_es, _, am, cos = obtener_datos(f_str, cab_utc)
        zonas_am = [("9204", "CABRERA HSA", "AM CABRERA:"), ("9205", "BALEARES HSA", "AM BALEARES:"), ("9206", "MENORCA HSA", "AM MENORCA:")] if "Tarifa 2" in tarifa else []
        bloques_cos = [
            ("MENORCA COASTAL WATERS:", "AGUAS COSTERAS DE MENORCA:", [
                ("8040731", "N COAST", "COSTA N"),
                ("8040732", "S COAST", "COSTA S"),
                ("8040740", "MENORCA CHANNEL", "CANAL DE MENORCA"),
            ]),
            ("MALLORCA COASTAL WATERS:", "AGUAS COSTERAS DE MALLORCA:", [
                ("8040711", "NW COAST (FROM DRAGONERA TO FORMENTOR):", "COSTA NW (DE DRAGONERA A FORMENTOR):"),
                ("8040712", "NE COAST (FROM FORMENTOR TO CAPDEPERA):", "COSTA NE (DE FORMENTOR A CAPDEPERA):"),
                ("8040713", "E COAST (FROM CAPDEPERA TO SALINAS):", "COSTA E (DE CAPDEPERA A SALINAS):"),
                ("8040714", "S COAST (FROM SALINAS TO DRAGONERA):", "COSTA S (DE SALINAS A DRAGONERA):"),
                ("8040760", "CABRERA COASTAL WATERS", "AGUAS COSTERAS DE CABRERA"),
                ("8040720", "MALLORCA CHANNEL", "CANAL DE MALLORCA"),
                ("8040770", "IBIZA COASTAL WATERS", "AGUAS COSTERAS DE IBIZA"),
                ("8040780", "FORMENTERA COASTAL WATERS", "AGUAS COSTERAS DE FORMENTERA"),
            ])
        ]
        return f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos

    filtro_am = ccs_info.get("filtro_am", [])
    filtro_ac = ccs_info.get("filtro_ac", [])
    av_en, av_es, zonas_am, am, bloques_cos, cos = [], [], [], {}, [], {}
    vistos_av, vistos_am, vistos_cos = set(), set(), set()

    for xml_av in ccs_info.get("xml_avisos", []):
        try:
            for nom_z, raw_av in avisos_alta_mar(fetch_parsed_xml(xml_av), ccs_info):
                if (nom_z, raw_av) not in vistos_av:
                    vistos_av.add((nom_z, raw_av))
                    te = expandir_fechas_aviso(raw_av, ahora_utc)
                    av_en.append(f"{traducir_en(nom_z)}: {traducir_en(te)}")
                    av_es.append(f"{nom_z}: {te}")
        except Exception as e:
            print(f"AVISOS NO DISPONIBLES: {xml_av}: {type(e).__name__}: {e}")
            if AVISOS_CAIDOS_ES not in av_es:
                av_en.append(AVISOS_CAIDOS_EN)
                av_es.append(AVISOS_CAIDOS_ES)

    if "Tarifa 2" in tarifa:
        for xml_am in ccs_info.get("xml_altamar", []):
            try:
                for z in fetch_parsed_xml(xml_am).findall(".//zona"):
                    zid = z.get("id") or z.get("nombre")
                    nom_es = limpiar_texto(z.get("nombre") or zid).upper()
                    txt_node = z.find(".//texto")
                    if not _coincide(nom_es, filtro_am) or nom_es in vistos_am or txt_node is None:
                        continue
                    if limpiar_texto(txt_node.text):
                        vistos_am.add(nom_es)
                        v, m = partir_vto_mar(txt_node.text)
                        am[zid] = {"vto_es": normalizar_estilo_omm_es(v), "vto_en": traducir_en(v), "mar_es": normalizar_estilo_omm_es(m), "mar_en": traducir_en(m),
                                   "raw": limpiar_texto(txt_node.text).upper()}
                        zonas_am.append((zid, f"{traducir_en(nom_es)} HSA", f"AM {nom_es}:"))
            except Exception:
                pass

    for xml_cos in ccs_info.get("xml_costeros", []):
        try:
            lista_sub = []
            for z_padre in fetch_parsed_xml(xml_cos).findall(".//zona"):
                nom_padre = limpiar_texto(z_padre.get("nombre") or "").upper()
                subzonas = z_padre.findall(".//subzona") or [z_padre]
                for s in subzonas:
                    sid = s.get("id") or s.get("nombre")
                    nom_es = limpiar_texto(s.get("nombre") or sid).upper()
                    txt_node = s.find(".//texto")
                    if not (_coincide(nom_es, filtro_ac) or _coincide(nom_padre, filtro_ac)) or sid in vistos_cos or txt_node is None:
                        continue
                    if limpiar_texto(txt_node.text):
                        vistos_cos.add(sid)
                        v, m = partir_vto_mar(txt_node.text)
                        cos[sid] = {"vto_es": normalizar_estilo_omm_es(v), "vto_en": traducir_en(v), "mar_es": normalizar_estilo_omm_es(m), "mar_en": traducir_en(m),
                                    "raw": limpiar_texto(txt_node.text).upper()}
                        lista_sub.append((sid, traducir_en(nom_es), nom_es))
            if lista_sub:
                bloques_cos.append(("", "", lista_sub))
        except Exception:
            pass

    return f_str, m_num, cab_utc, prox_en, prox_es, av_en, av_es, zonas_am, am, bloques_cos, cos
