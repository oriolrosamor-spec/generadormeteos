import json
from datetime import datetime, timedelta
import pytz
import folium
import streamlit as st
import streamlit.components.v1 as components
from streamlit_folium import st_folium
from services.aemet_engine import fetch_xml_texts, translate_meteo_es_to_en, preload_all_aemet_xmls
from services.doc_generator import generate_docx_bytes, generate_pdf_bytes

st.set_page_config(page_title="SASEMAR · Control de Meteos CCS", page_icon="⚓", layout="wide")

# Comprobación de librerías críticas
LIBS_OK = all([json, pytz, folium, st_folium])

st.markdown("""
<style>
    .block-container { padding-top: 1.2rem; padding-bottom: 1rem; }
    h1, h2, h3 { color: #003366 !important; font-family: 'Helvetica Neue', Arial, sans-serif; }
    .sasemar-banner {
        background: linear-gradient(90deg, #003366 0%, #004a99 100%);
        color: white;
        padding: 14px 22px;
        border-radius: 6px;
        border-top: 5px solid #FF6B00;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 10px;
    }
    .sasemar-title { font-size: 1.45rem; font-weight: 800; letter-spacing: 0.5px; margin: 0; }
    .sasemar-sub { font-size: 0.85rem; color: #ffd6b8; margin: 0; }
    .vhf-badge {
        background-color: #FF6B00;
        color: white;
        font-weight: 800;
        padding: 6px 14px;
        border-radius: 4px;
        font-size: 0.9rem;
    }
</style>
<div class="sasemar-banner">
    <div>
        <p class="sasemar-sub">MINISTERIO DE TRANSPORTES Y MOVILIDAD SOSTENIBLE · SASEMAR</p>
        <p class="sasemar-title">SALVAMENTO MARÍTIMO · CONTROL Y EMISIÓN DE METEOS (CCS)</p>
    </div>
    <div class="vhf-badge">📡 CANAL 16 VHF · 900 202 202</div>
</div>
""", unsafe_allow_html=True)

# Precarga automática de todos los XML en el primer arranque
with st.spinner("Sincronizando boletines oficiales AEMET (Costeros, Alta Mar y Avisos)..."):
    ok_xmls, total_xmls, failed_xmls = preload_all_aemet_xmls()

# Barra de estado del sistema + Relojes en vivo
col_status, col_clocks = st.columns([1.2, 1.8])

with col_status:
    if LIBS_OK and ok_xmls == total_xmls:
        st.success(f"✅ **SISTEMA OK** · Librerías cargadas y **{ok_xmls}/{total_xmls} XML AEMET** en línea")
    elif LIBS_OK and ok_xmls > 0:
        st.warning(f"⚠️ **PARCIAL** · Librerías OK | XML AEMET: **{ok_xmls}/{total_xmls}** (Fallo: {', '.join(failed_xmls)})")
    else:
        st.error("❌ **ERROR DE CONEXIÓN AEMET** · Verifica red o disponibilidad de servidores")

with col_clocks:
    components.html(
        """
        <div style="display:flex; justify-content:space-around; align-items:center; font-family:'Helvetica Neue',Arial,sans-serif; background:#ffffff; color:#003366; padding:9px 16px; border-radius:6px; border:1px solid #d0d7de; border-left:6px solid #FF6B00;">
            <div><strong>🕒 UTC (Z):</strong> <span id="utc_clock" style="font-size:1.25em; font-weight:800; color:#FF6B00;"></span></div>
            <div><strong>🇪🇸 LOCAL:</strong> <span id="local_clock" style="font-size:1.25em; font-weight:800; color:#003366;"></span></div>
        </div>
        <script>
            function updateClocks() {
                const now = new Date();
                document.getElementById('utc_clock').innerText = now.toUTCString().slice(17, 25) + ' UTC';
                document.getElementById('local_clock').innerText = now.toLocaleTimeString('es-ES', {timeZone: 'Europe/Madrid'});
            }
            setInterval(updateClocks, 1000);
            updateClocks();
        </script>
        """,
        height=54,
    )

@st.cache_data
def load_ccs_config():
    with open("data/ccs_config.json", "r", encoding="utf-8") as f:
        return json.load(f)

ccs_data = load_ccs_config()

col_left, col_center, col_right = st.columns([0.9, 2.1, 1.0])

with col_left:
    st.subheader("⏱️ Próximos Meteos")
    utc_now = datetime.now(pytz.utc)
    proximos = []
    for cid, info in ccs_data.items():
        for h_str in info["horarios_utc"]:
            h, m = map(int, h_str.split(":"))
            dt_emision = utc_now.replace(hour=h, minute=m, second=0, microsecond=0)
            if dt_emision < utc_now:
                dt_emision += timedelta(days=1)
            mins = int((dt_emision - utc_now).total_seconds() // 60)
            proximos.append((dt_emision, info["nombre"], h_str, mins))
    proximos.sort(key=lambda x: x[0])

    for _, nombre, hora_utc, mins in proximos[:10]:
        if mins <= 15:
            st.error(f"🔴 **{hora_utc} UTC** — {nombre} (en {mins} min)")
        else:
            st.info(f"🕒 **{hora_utc} UTC** — {nombre} (en {mins} min)")

with col_center:
    st.subheader("🗺️ Red Nacional CCS · Carta Náutica")
    m = folium.Map(location=[36.0, -5.5], zoom_start=5, tiles="OpenStreetMap")
    folium.TileLayer(
        tiles="https://openseamap.org{z}/{x}/{y}.png",
        attr="OpenSeaMap",
        name="Carta Náutica (OpenSeaMap)",
        overlay=True,
        control=True,
    ).add_to(m)

    for cid, info in ccs_data.items():
        popup_html = (
            f"<div style='font-family:Arial; color:#003366;'>"
            f"<b style='color:#FF6B00;'>{info['nombre']}</b><br>"
            f"<b>UTC:</b> {', '.join(info['horarios_utc'])}<br>"
            f"<b>Costeros:</b> {', '.join(info['xml_costeros'])}<br>"
            f"<b>Alta Mar:</b> {', '.join(info['xml_altamar'])}</div>"
        )
        folium.Marker(
            location=[info["lat"], info["lon"]],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=info["nombre"],
            icon=folium.Icon(color="orange", icon="anchor", prefix="fa"),
        ).add_to(m)

    st_folium(m, use_container_width=True, height=620, returned_objects=[])

with col_right:
    st.subheader("📄 Emisión Oficial")
    ccs_options = {info["nombre"]: cid for cid, info in ccs_data.items()}
    selected_name = st.selectbox("Centro Coordinador (CCS):", list(ccs_options.keys()))
    selected_id = ccs_options[selected_name]
    selected_info = ccs_data[selected_id]

    tarifa = st.selectbox("Tarifa de Emisión:", selected_info["tarifas"])

    if st.button("🔄 Forzar recarga XML AEMET", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown("---")

    xmls_a_consultar = list(selected_info["xml_avisos"]) + list(selected_info["xml_costeros"])
    if "Tarifa 2" in tarifa:
        xmls_a_consultar += list(selected_info["xml_altamar"])

    cuerpo_es, cuerpo_en = [], []
    for xml_file in dict.fromkeys(xmls_a_consultar):
        bloques = fetch_xml_texts(xml_file)
        cuerpo_es.append(f"--- [{xml_file}] ---")
        cuerpo_en.append(f"--- [{xml_file}] ---")
        for zona, txt in bloques[:4]:
            cuerpo_es.append(f"{zona}: {txt}")
            cuerpo_en.append(f"{translate_meteo_es_to_en(zona)}: {translate_meteo_es_to_en(txt)}")

    ahora_z = datetime.now(pytz.utc).strftime("%d%H%M")
    texto_boletin = (
        f"SÉCURITÉ - SÉCURITÉ - SÉCURITÉ\n"
        f"AQUÍ {selected_name.upper()} / THIS IS {selected_name.upper()}\n"
        f"BOLETÍN METEOROLÓGICO MARÍTIMO - {ahora_z} UTC\n"
        f"MODALIDAD: {tarifa.upper()}\n"
        f"{'='*55}\n\n"
        f"[VERSIÓN EN ESPAÑOL]\n" + "\n".join(cuerpo_es) + "\n\n"
        f"{'='*55}\n\n"
        f"[ENGLISH VERSION]\n" + "\n".join(cuerpo_en) + "\n\n"
        f"{'='*55}\n"
        f"AQUÍ {selected_name.upper()} TERMINA SU BOLETÍN METEOROLÓGICO.\n"
        f"THIS IS {selected_name.upper()} OUT."
    )

    timestamp_file = datetime.now(pytz.utc).strftime("%Y%m%d_%H%M")

    st.download_button(
        label="📥 Generar Word (.docx)",
        data=generate_docx_bytes(selected_name, tarifa, texto_boletin),
        file_name=f"METEO_{selected_id}_{timestamp_file}Z.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True,
        type="primary",
    )

    st.download_button(
        label="📥 Generar PDF (.pdf)",
        data=generate_pdf_bytes(selected_name, tarifa, texto_boletin),
        file_name=f"METEO_{selected_id}_{timestamp_file}Z.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
