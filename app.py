import json
from datetime import datetime, timedelta
import pytz
import folium
import streamlit as st
import streamlit.components.v1 as components
from streamlit_folium import st_folium
from services.aemet_engine import fetch_xml_texts, translate_meteo_es_to_en
from services.doc_generator import generate_docx_bytes, generate_pdf_bytes

st.set_page_config(page_title="SASEMAR - Control de Meteos", page_icon="⚓", layout="wide")

@st.cache_data
def load_ccs_config():
    with open("data/ccs_config.json", "r", encoding="utf-8") as f:
        return json.load(f)

ccs_data = load_ccs_config()
st.title("⚓ Control y Emisión de Boletines Meteorológicos (CCS)")

components.html(
    """
    <div style="display:flex; gap:24px; font-family:sans-serif; background:#0e1117; color:#ffffff; padding:12px 20px; border-radius:8px; border-left:5px solid #ff6600;">
        <div><strong>🕒 HORA UTC (Z):</strong> <span id="utc_clock" style="font-size:1.3em; color:#ff9933;"></span></div>
        <div style="border-left:1px solid #444; padding-left:20px;"><strong>🇪🇸 HORA LOCAL (CET/CEST):</strong> <span id="local_clock" style="font-size:1.3em; color:#66ccff;"></span></div>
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
    height=65,
)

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
        badge = "🔴 INMINENTE" if mins <= 15 else f"en {mins} min"
        st.info(f"**{hora_utc} UTC** — {nombre} ({badge})")

with col_center:
    st.subheader("🗺️ Mapa Operativo CCS (Carta Náutica)")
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
            f"<b>{info['nombre']}</b><br>"
            f"<b>UTC:</b> {', '.join(info['horarios_utc'])}<br>"
            f"<b>Costeros:</b> {', '.join(info['xml_costeros'])}<br>"
            f"<b>Alta Mar:</b> {', '.join(info['xml_altamar'])}"
        )
        folium.Marker(
            location=[info["lat"], info["lon"]],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=info["nombre"],
            icon=folium.Icon(color="orange", icon="anchor", prefix="fa"),
        ).add_to(m)

    st_folium(m, use_container_width=True, height=620, returned_objects=[])

with col_right:
    st.subheader("📄 Emisión Directa")
    ccs_options = {info["nombre"]: cid for cid, info in ccs_data.items()}
    selected_name = st.selectbox("Centro (CCS):", list(ccs_options.keys()))
    selected_id = ccs_options[selected_name]
    selected_info = ccs_data[selected_id]

    tarifa = st.selectbox("Tarifa:", selected_info["tarifas"])

    if st.button("🔄 Actualizar datos AEMET", use_container_width=True):
        st.cache_data.clear()
        st.toast("Caché AEMET limpiada. Datos frescos listos.")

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
        label="📥 Descargar Word (.docx)",
        data=generate_docx_bytes(selected_name, tarifa, texto_boletin),
        file_name=f"METEO_{selected_id}_{timestamp_file}Z.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True,
        type="primary",
    )

    st.download_button(
        label="📥 Descargar PDF (.pdf)",
        data=generate_pdf_bytes(selected_name, tarifa, texto_boletin),
        file_name=f"METEO_{selected_id}_{timestamp_file}Z.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
