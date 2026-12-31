H2_15 = [f"{h:02d}:15" for h in range(0, 24, 2)]
H2_33 = [f"{h:02d}:33" for h in range(0, 24, 2)]

TARIFAS_STD = [
    "Tarifa 2 (Avisos + Alta Mar + Costero)",
    "Tarifa 1 (Avisos + Costero)",
]

ZONAS_CCS = {
    "CCS_BILBAO": {
        "nombre": "CCS Bilbao", "zona": "Norte y Noroeste", "vhf": "Ch. 10 / 74",
        "lat": 43.3389, "lon": -3.0169,
        "horarios_utc_invierno": ["04:33", "08:33", "10:33", "18:33", "20:33"],
        "horarios_utc_verano": ["04:33", "08:33", "10:33", "18:33", "20:33"],
        "xml_costeros": ["FQXX41MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["CANTABRICO", "CANTÁBRICO"], "filtro_ac": ["GIPUZKOA", "BIZKAIA", "GUIPUZCOA", "VIZCAYA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_SANTANDER": {
        "nombre": "CCS Santander", "zona": "Norte y Noroeste", "vhf": "Ch. 72",
        "lat": 43.4623, "lon": -3.8099,
        "horarios_utc_invierno": ["05:00", "11:00", "15:00", "21:00"],
        "horarios_utc_verano": ["05:00", "11:00", "15:00", "21:00"],
        "xml_costeros": ["FQXX41MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["CANTABRICO", "CANTÁBRICO"], "filtro_ac": ["CANTABRIA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_GIJON": {
        "nombre": "CCS Gijón", "zona": "Norte y Noroeste", "vhf": "Ch. 10",
        "lat": 43.5453, "lon": -5.6619,
        "horarios_utc_invierno": ["09:00", "21:00"], "horarios_utc_verano": ["09:00", "21:00"],
        "xml_costeros": ["FQXX41MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["CANTABRICO", "CANTÁBRICO"], "filtro_ac": ["ASTURIAS"],
        "tarifas": TARIFAS_STD,
        # Hoja de Gijón con el formato del papel, los colores de Palma y el logo SM
        # (services/formato_gijon.py). Sin «formato» sale el boletín genérico, sin logo.
        "formato": "gijon",
        "validez_costeros_utc": "19:00",  # hora de validez de las costeras en la hoja (el día sale del XML)
        # Avisos de costeros de Meteoalerta (feed CAP_AFAZ<id>_RSS.xml) de las zonas litorales de
        # Asturias: rellenan el «aviso especial para las aguas costeras» de la hoja.
        "avisos_costeros": [
            {"id": "633301", "es": "LITORAL OCCIDENTAL ASTURIANO", "en": "WESTERN ASTURIAS COAST"},
            {"id": "633302", "es": "LITORAL ORIENTAL ASTURIANO", "en": "EASTERN ASTURIAS COAST"},
        ],
    },
    "CCS_CORUNA": {
        "nombre": "CCS A Coruña", "zona": "Norte y Noroeste", "vhf": "Ch. 10",
        "lat": 43.3665, "lon": -8.3960,
        "horarios_utc_invierno": ["00:05", "04:05", "08:05", "16:05", "20:05"],
        "horarios_utc_verano": ["00:05", "04:05", "08:05", "16:05", "20:05"],
        "xml_costeros": ["FQXX40MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["FINISTERRE", "CANTABRICO", "CANTÁBRICO"], "filtro_ac": ["LUGO", "CORUÑA", "CORUNA", "BARES", "ARTABRO", "ÁRTABRO"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_FINISTERRE": {
        "nombre": "CCS Finisterre", "zona": "Norte y Noroeste", "vhf": "Ch. 11",
        "lat": 42.9242, "lon": -9.2619,
        "horarios_utc_invierno": H2_33, "horarios_utc_verano": H2_33,
        "xml_costeros": ["FQXX40MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["PAZENN", "FINISTERRE", "CANTABRICO", "CANTÁBRICO", "PORTO"], "filtro_ac": ["CORUÑA", "CORUNA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_VIGO": {
        "nombre": "CCS Vigo", "zona": "Norte y Noroeste", "vhf": "Ch. 10",
        "lat": 42.2406, "lon": -8.7267,
        "horarios_utc_invierno": H2_15, "horarios_utc_verano": H2_15,
        "xml_costeros": ["FQXX40MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["FINISTERRE", "PORTO", "SAO VICENTE"], "filtro_ac": ["PONTEVEDRA", "BAIXAS", "BAJAS", "MIÑO", "VIGO"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_HUELVA": {
        "nombre": "CCS Huelva", "zona": "Sur y Estrecho", "vhf": "Ch. 10",
        "lat": 37.2571, "lon": -6.9504,
        "horarios_utc_invierno": ["04:15", "08:15", "12:15", "20:15"], "horarios_utc_verano": ["04:15", "08:15", "12:15", "20:15"],
        "xml_costeros": ["FQXX42MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["SAO VICENTE", "CADIZ", "CÁDIZ", "ESTRECHO"], "filtro_ac": ["HUELVA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_CADIZ": {
        "nombre": "CCS Cádiz", "zona": "Sur y Estrecho", "vhf": "Ch. 74",
        "lat": 36.5297, "lon": -6.2925,
        "horarios_utc_invierno": ["03:15", "07:15", "11:15", "15:15", "19:15", "23:15"],
        "horarios_utc_verano": ["03:15", "07:15", "11:15", "15:15", "19:15", "23:15"],
        "xml_costeros": ["FQXX42MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["CADIZ", "CÁDIZ", "ESTRECHO"], "filtro_ac": ["CADIZ", "CÁDIZ", "TRAFALGAR"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_TARIFA": {
        "nombre": "CCS Tarifa", "zona": "Sur y Estrecho", "vhf": "Ch. 10",
        "lat": 36.0127, "lon": -5.6056,
        "horarios_utc_invierno": H2_15, "horarios_utc_verano": H2_15,
        "xml_costeros": ["FQXX42MM.xml", "FQXX47MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml", "WOMQ40MM.xml"],
        "filtro_am": ["ESTRECHO"], "filtro_ac": ["ESTRECHO", "TARIFA", "CEUTA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_ALGECIRAS": {
        "nombre": "CCS Algeciras", "zona": "Sur y Estrecho", "vhf": "Ch. 74",
        "lat": 36.1285, "lon": -5.4412,
        "horarios_utc_invierno": ["05:15", "15:15", "23:15"], "horarios_utc_verano": ["05:15", "15:15", "23:15"],
        "xml_costeros": ["FQXX42MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["ESTRECHO"], "filtro_ac": ["ALGECIRAS", "CEUTA"],
        "tarifas": TARIFAS_STD,
    },
}

ZONAS_CCS.update({
    "CCS_ALMERIA": {
        "nombre": "CCS Almería", "zona": "Sur y Estrecho", "vhf": "Ch. 72",
        "lat": 36.8340, "lon": -2.4637,
        "horarios_utc_invierno": ["04:15", "20:15"], "horarios_utc_verano": ["03:15", "20:15"],
        "xml_costeros": ["FQXX47MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["ALBORAN", "ALBORÁN", "PALOS"],
        "filtro_ac": ["MALAGA", "MÁLAGA", "GRANADA", "ALMERIA", "ALMERÍA", "MELILLA", "ALBORAN", "ALBORÁN", "GATA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_CARTAGENA": {
        "nombre": "CCS Cartagena", "zona": "Mediterránea y Baleares", "vhf": "Ch. 06",
        "lat": 37.5960, "lon": -0.9850,
        "horarios_utc_invierno": ["01:15", "05:15", "09:15", "13:15", "17:15", "21:15"],
        "horarios_utc_verano": ["01:15", "05:15", "09:15", "13:15", "17:15", "21:15"],
        "xml_costeros": ["FQXX46MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["PALOS", "CABRERA"], "filtro_ac": ["MURCIA", "MAR MENOR", "ALICANTE"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_VALENCIA": {
        "nombre": "CCS Valencia", "zona": "Mediterránea y Baleares", "vhf": "Ch. 10 / 74",
        "lat": 39.4468, "lon": -0.3208,
        "horarios_utc_invierno": ["04:15", "12:15", "20:15"], "horarios_utc_verano": ["03:15", "12:15", "20:15"],
        "xml_costeros": ["FQXX46MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["PALOS", "CABRERA", "BALEARES"], "filtro_ac": ["VALENCIA", "ALICANTE"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_CASTELLON": {
        "nombre": "CCS Castellón", "zona": "Mediterránea y Baleares", "vhf": "Ch. 72",
        "lat": 39.9690, "lon": 0.0150,
        "horarios_utc_invierno": ["08:33", "21:33"], "horarios_utc_verano": ["07:33", "20:33"],
        "xml_costeros": ["FQXX46MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["BALEARES"], "filtro_ac": ["CASTELLON", "CASTELLÓN", "COLUMBRETES"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_TARRAGONA": {
        "nombre": "CCS Tarragona", "zona": "Mediterránea y Baleares", "vhf": "Ch. 74",
        "lat": 41.1070, "lon": 1.2480,
        "horarios_utc_invierno": ["12:33", "22:33"], "horarios_utc_verano": ["11:33", "21:33"],
        "xml_costeros": ["FQXX45MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["BALEARES"], "filtro_ac": ["TARRAGONA", "EBRO"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_BARCELONA": {
        "nombre": "CCS Barcelona", "zona": "Mediterránea y Baleares", "vhf": "Ch. 10",
        "lat": 41.3642, "lon": 2.1725,
        "horarios_utc_invierno": ["06:00", "15:00", "22:00"], "horarios_utc_verano": ["05:00", "14:00", "21:00"],
        "xml_costeros": ["FQXX45MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["LEON", "LEÓN", "MENORCA", "BALEARES"], "filtro_ac": ["BARCELONA", "GIRONA", "GERONA", "BRAVA", "CREUS"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_PALMA": {
        "nombre": "CCS Palma", "zona": "Mediterránea y Baleares", "vhf": "Ch. 10 / 11",
        "lat": 39.5517, "lon": 2.6258,
        "horarios_utc_invierno": ["07:35", "10:35", "15:35", "20:35"], "horarios_utc_verano": ["06:35", "09:35", "14:35", "19:35"],
        "xml_costeros": ["FQXX44MM.xml"], "xml_altamar": ["FQMQ42MM.xml"], "xml_avisos": ["WOMQ40MM.xml"],
        "filtro_am": ["MENORCA", "CABRERA", "BALEARES"], "filtro_ac": ["MALLORCA", "MENORCA", "IBIZA", "FORMENTERA", "CABRERA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_TENERIFE": {
        "nombre": "CCS Tenerife", "zona": "Canarias", "vhf": "Ch. 72",
        "lat": 28.4682, "lon": -16.2546,
        "horarios_utc_invierno": H2_15, "horarios_utc_verano": H2_15,
        "xml_costeros": ["FQXX43MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["MADEIRA", "CASABLANCA"], "filtro_ac": ["TENERIFE", "PALMA", "GOMERA", "HIERRO", "ANAGA"],
        "tarifas": TARIFAS_STD,
    },
    "CCS_LAS_PALMAS": {
        "nombre": "CCS Las Palmas", "zona": "Canarias", "vhf": "Ch. 10 / 67",
        "lat": 28.1411, "lon": -15.4244,
        "horarios_utc_invierno": H2_15, "horarios_utc_verano": H2_15,
        "xml_costeros": ["FQXX43MM.xml"], "xml_altamar": ["FQNT42MM.xml"], "xml_avisos": ["WONT40MM.xml"],
        "filtro_am": ["MADEIRA", "CASABLANCA", "AGADIR"], "filtro_ac": ["GRAN CANARIA", "FUERTEVENTURA", "LANZAROTE", "JANDÍA", "JANDIA"],
        "tarifas": TARIFAS_STD,
    },
})
