import html
import json
from datetime import datetime, timedelta
import pytz
import folium
import streamlit as st
import streamlit.components.v1 as components
from streamlit_folium import st_folium
from services.aemet_engine import preload_all_aemet_xmls
from services.avisos_mapa import avisos_por_ccs
from services.boletin_nacional import (
    avisos_especiales_no_disponibles,
    avisos_no_disponibles,
    construir_boletin,
    generar_docx_oficial_bytes,
    generar_pdf_oficial_bytes,
    revisar_traducciones,
)

st.set_page_config(page_title="SASEMAR · Control de Meteos CCS", page_icon="⚓", layout="wide")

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

with st.spinner("Sincronizando boletines oficiales AEMET (Costeros, Alta Mar y Avisos)..."):
    ok_xmls, total_xmls, failed_xmls = preload_all_aemet_xmls()

utc_now = datetime.now(pytz.utc)
madrid_now = utc_now.astimezone(pytz.timezone("Europe/Madrid"))
es_verano = bool(madrid_now.dst())
campo_horario = "horarios_utc_verano" if es_verano else "horarios_utc_invierno"
temporada_txt = "VERANO (CEST)" if es_verano else "INVIERNO (CET)"

col_status, col_clocks = st.columns([1.25, 1.75])

with col_status:
    if LIBS_OK and ok_xmls == total_xmls:
        st.success(f"✅ **SISTEMA OK** · **{ok_xmls}/{total_xmls} XML AEMET** · Régimen: **{temporada_txt}**")
    elif LIBS_OK and ok_xmls > 0:
        st.warning(f"⚠️ **PARCIAL** · XML AEMET: **{ok_xmls}/{total_xmls}** (Fallo: {', '.join(failed_xmls)})")
    else:
        st.error("❌ **ERROR DE CONEXIÓN AEMET** · Verifica red o disponibilidad")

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
        height=76,
    )

@st.cache_data(ttl=60)
def load_ccs_config():
    with open("data/ccs_config.json", "r", encoding="utf-8") as f:
        return json.load(f)

# Pines del mapa dibujados con HTML/SVG dentro de la propia página: los de folium.Icon cargan
# su imagen y sus iconos desde servidores externos y, si el navegador no llega a ellos, el pin
# se ve como una imagen rota.
PIN_COLORES = {"red": "#D33D2A", "orange": "#F69730", "gray": "#8C8C8C"}
PIN_SIMBOLOS = {
    "aviso": '<svg width="16" height="16" viewBox="0 0 24 24"><path d="M12 2.5 22.5 21h-21z" fill="#fff"/>'
             '<path d="M12 9v5.5" stroke="{c}" stroke-width="2.4" stroke-linecap="round"/>'
             '<circle cx="12" cy="17.6" r="1.4" fill="{c}"/></svg>',
    "ancla": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5" r="2.2"/>'
             '<path d="M12 7.2V21M8 11h8M4.5 15c.4 3.6 3.6 6 7.5 6s7.1-2.4 7.5-6"/></svg>',
}


def pin_ccs(color: str, simbolo: str) -> folium.DivIcon:
    c = PIN_COLORES.get(color, PIN_COLORES["gray"])
    svg = PIN_SIMBOLOS[simbolo].replace("{c}", c)
    pin = (
        f"<div style='width:30px;height:30px;box-sizing:border-box;border-radius:50% 50% 50% 0;"
        f"background:{c};border:2px solid #fff;box-shadow:0 2px 5px rgba(0,0,0,.55);"
        f"transform:rotate(-45deg);display:flex;align-items:center;justify-content:center;'>"
        f"<div style='transform:rotate(45deg);display:flex;'>{svg}</div></div>"
    )
    return folium.DivIcon(html=pin, icon_size=(30, 30), icon_anchor=(15, 36), class_name="ccs-pin")


ccs_data = load_ccs_config()

col_left, col_center, col_right = st.columns([0.95, 2.05, 1.0])

with col_left:
    st.subheader("⏱️ Próximos Meteos")
    proximos = []
    for cid, info in ccs_data.items():
        for h_str in info[campo_horario]:
            h, m = map(int, h_str.split(":"))
            dt_emision = utc_now.replace(hour=h, minute=m, second=0, microsecond=0)
            if dt_emision < utc_now:
                dt_emision += timedelta(days=1)
            mins = int((dt_emision - utc_now).total_seconds() // 60)
            proximos.append((dt_emision, info["nombre"], h_str, mins, info["vhf"]))
    proximos.sort(key=lambda x: x[0])

    for _, nombre, hora_utc, mins, vhf in proximos[:10]:
        if mins <= 15:
            st.error(f"🔴 **{hora_utc}Z** · {nombre} ({vhf}) · en {mins}m")
        else:
            st.info(f"🕒 **{hora_utc}Z** · {nombre} ({vhf}) · en {mins}m")

with col_center:
    st.subheader(f"🗺️ Red Nacional CCS ({len(ccs_data)} Centros) · Carta Náutica")
    m = folium.Map(location=[36.0, -5.5], zoom_start=5, tiles="OpenStreetMap")
    folium.TileLayer(
        tiles="https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png",
        attr="OpenSeaMap",
        name="Carta Náutica (OpenSeaMap)",
        overlay=True,
        control=True,
    ).add_to(m)

    avisos_ccs = avisos_por_ccs(ccs_data)
    for cid, info in ccs_data.items():
        horarios_str = ", ".join(info[campo_horario])
        avisos, completo = avisos_ccs[cid]
        pin_color = "red" if avisos else ("orange" if completo else "gray")
        pin_icon = "aviso" if avisos else "ancla"
        estado_txt = "⚠️ AVISO ACTIVO" if avisos else ("✅ SIN AVISOS" if completo else "❔ AVISOS NO DISPONIBLES")
        if avisos and not completo:
            estado_txt += " (faltan datos de AEMET)"
        avisos_html = "".join(f"• {html.escape(a)}<br>" for a in avisos)

        popup_html = (
            f"<div style='font-family:Arial; color:#003366;'>"
            f"<b style='color:#FF6B00;'>{info['nombre']}</b> ({info['vhf']})<br>"
            f"<b>Estado:</b> {estado_txt}<br>{avisos_html}"
            f"<b>UTC ({temporada_txt}):</b> {horarios_str}<br>"
            f"<b>Costeros:</b> {', '.join(info['xml_costeros'])}<br>"
            f"<b>Alta Mar:</b> {', '.join(info['xml_altamar'])}</div>"
        )
        folium.Marker(
            location=[info["lat"], info["lon"]],
            popup=folium.Popup(popup_html, max_width=270),
            tooltip=f"{info['nombre']} · {estado_txt}",
            icon=pin_ccs(pin_color, pin_icon),
        ).add_to(m)

    st_folium(m, use_container_width=True, height=620, returned_objects=[])

with col_right:
    st.subheader("📄 Emisión Oficial")
    ccs_options = {info["nombre"]: cid for cid, info in ccs_data.items()}
    selected_name = st.selectbox("Centro Coordinador (CCS):", list(ccs_options.keys()))
    selected_id = ccs_options[selected_name]
    selected_info = ccs_data[selected_id]
    horarios_activos = selected_info[campo_horario]

    st.caption(f"📡 Frecuencia: **{selected_info['vhf']}** | UTC: {', '.join(horarios_activos)}")
    tarifa = st.selectbox("Tarifa de Emisión:", selected_info["tarifas"])

    if st.button("🔄 Forzar recarga XML AEMET", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown("---")

    boletin = construir_boletin(selected_id, selected_info, horarios_activos, tarifa)
    if avisos_no_disponibles(boletin):
        st.error(
            "🚨 **AVISOS DE TEMPORAL NO DISPONIBLES** · No se han podido descargar de AEMET. "
            "Consúltalos en aemet.es antes de emitir y pulsa «Forzar recarga» para reintentar."
        )
    if avisos_especiales_no_disponibles(boletin):
        st.error(
            "🚨 **AVISO ESPECIAL DE COSTERAS NO DISPONIBLE** · No se ha podido leer de AEMET (Meteoalerta). "
            "Mira «Avisos» en aemet.es para el litoral de Asturias, escríbelo a mano en la hoja y pulsa «Forzar recarga» para reintentar."
        )
    docx_bytes, docx_filename = generar_docx_oficial_bytes(selected_id, boletin)
    pdf_bytes, pdf_filename = generar_pdf_oficial_bytes(selected_id, boletin)

    dudas = revisar_traducciones(boletin)
    if dudas:
        with st.expander(f"⚠️ Revisar inglés antes de emitir ({len(dudas)})", expanded=True):
            for es, en, motivos in dudas:
                st.markdown(f"**ES:** {es}  \n**EN:** {en}  \n*{'; '.join(motivos)}*")

    st.download_button(
        label="📥 Generar Word (.docx)",
        data=docx_bytes,
        file_name=docx_filename,
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True,
        type="primary",
    )

    st.download_button(
        label="📥 Generar PDF (.pdf)",
        data=pdf_bytes,
        file_name=pdf_filename,
        mime="application/pdf",
        use_container_width=True,
    )
