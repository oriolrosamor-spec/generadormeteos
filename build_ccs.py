import json

H2_15 = [f"{h:02d}:15" for h in range(0, 24, 2)]
H2_33 = [f"{h:02d}:33" for h in range(0, 24, 2)]
H1_15 = [f"{h:02d}:15" for h in range(1, 24, 2)]

# Solo CCS oficiales activos (19 centros costeros: excluidos Málaga, Motril, estaciones costeras/bases y NAVTEX)
CENTROS = {
    # Zona Norte y Noroeste
    "CCS_BILBAO": ("CCS Bilbao", "Norte y Noroeste", "Ch. 16 - 10", 43.3389, -3.0169, H2_33, H2_33, ["FQXX41MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_SANTANDER": ("CCS Santander", "Norte y Noroeste", "Ch. 16 - 11 / 74", 43.4623, -3.8099, ["02:45","04:45","06:45","08:45","10:45","14:45","18:45","22:45"], ["02:45","04:45","06:45","08:45","10:45","14:45","18:45","22:45"], ["FQXX41MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_GIJON": ("CCS Gijón", "Norte y Noroeste", "Ch. 16 - 10", 43.5453, -5.6619, H2_15, H2_15, ["FQXX41MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_CORUNA": ("CCS A Coruña", "Norte y Noroeste", "Ch. 16 - 13 / 10", 43.3665, -8.3960, ["00:05","04:05","08:05","12:05","16:05","20:05"], ["00:05","04:05","08:05","12:05","16:05","20:05"], ["FQXX40MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_FINISTERRE": ("CCS Finisterre", "Norte y Noroeste", "Ch. 16 - 11", 42.9242, -9.2619, H2_33, H2_33, ["FQXX40MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_VIGO": ("CCS Vigo", "Norte y Noroeste", "Ch. 16 - 10", 42.2406, -8.7267, ["00:15","04:15","08:15","12:15","16:15","20:15"], ["00:15","04:15","08:15","12:15","16:15","20:15"], ["FQXX40MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    # Zona Sur y Estrecho
    "CCS_HUELVA": ("CCS Huelva", "Sur y Estrecho", "Ch. 16 - 11 / 10", 37.2571, -6.9504, ["04:15","08:15","12:15","16:15","20:15"], ["04:15","08:15","12:15","16:15","20:15"], ["FQXX42MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_CADIZ": ("CCS Cádiz", "Sur y Estrecho", "Ch. 16 - 74", 36.5297, -6.2925, ["03:15","07:15","11:15","15:15","19:15","23:15"], ["03:15","07:15","11:15","15:15","19:15","23:15"], ["FQXX42MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_TARIFA": ("CCS Tarifa", "Sur y Estrecho", "Ch. 16 - 10 / 67", 36.0127, -5.6056, H2_15, H2_15, ["FQXX42MM.xml", "FQXX47MM.xml"], ["FQNT42MM.xml", "FQMQ42MM.xml"], ["WONT40MM.xml", "WOMQ40MM.xml"]),
    "CCS_ALGECIRAS": ("CCS Algeciras", "Sur y Estrecho", "Ch. 16 - 74", 36.1285, -5.4412, ["03:15","05:15","07:15","11:15","15:15","19:15","23:15"], ["03:15","05:15","07:15","11:15","15:15","19:15","23:15"], ["FQXX47MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_ALMERIA": ("CCS Almería", "Sur y Estrecho", "Ch. 16 - 74 / 10", 36.8340, -2.4637, H1_15, H1_15, ["FQXX47MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    # Zona Mediterránea y Baleares
    "CCS_CARTAGENA": ("CCS Cartagena", "Mediterránea y Baleares", "Ch. 16 - 10", 37.5960, -0.9850, ["01:15","05:15","09:15","13:15","17:15","21:15"], ["01:15","05:15","09:15","13:15","17:15","21:15"], ["FQXX46MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_VALENCIA": ("CCS Valencia", "Mediterránea y Baleares", "Ch. 16 - 10 / 11", 39.4468, -0.3208, H2_15, H2_15, ["FQXX46MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_CASTELLON": ("CCS Castellón", "Mediterránea y Baleares", "Ch. 16 - 74", 39.9690, 0.0150, ["06:03","10:03","16:03","20:03"], ["05:03","09:03","15:03","19:03"], ["FQXX46MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_TARRAGONA": ("CCS Tarragona", "Mediterránea y Baleares", "Ch. 16 - 13 / 74", 41.1070, 1.2480, ["05:33","09:33","15:33","20:33"], ["04:33","08:33","14:33","19:33"], ["FQXX45MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_BARCELONA": ("CCS Barcelona", "Mediterránea y Baleares", "Ch. 16 - 10", 41.3642, 2.1725, ["06:00","10:00","15:00","20:00"], ["05:00","09:00","14:00","19:00"], ["FQXX45MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    "CCS_PALMA": ("CCS Palma", "Mediterránea y Baleares", "Ch. 16 - 10", 39.5517, 2.6258, ["07:35","10:35","15:35","20:35"], ["06:35","09:35","14:35","19:35"], ["FQXX44MM.xml"], ["FQMQ42MM.xml"], ["WOMQ40MM.xml"]),
    # Zona Canarias
    "CCS_TENERIFE": ("CCS Tenerife", "Canarias", "Ch. 16 - 11 / 74", 28.4682, -16.2546, ["00:15","04:15","08:15","12:15","16:15","20:15"], ["00:15","04:15","08:15","12:15","16:15","20:15"], ["FQXX43MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"]),
    "CCS_LAS_PALMAS": ("CCS Las Palmas", "Canarias", "Ch. 16 - 10 / 67", 28.1411, -15.4244, ["00:15","04:15","08:15","12:15","16:15","20:15"], ["00:15","04:15","08:15","12:15","16:15","20:15"], ["FQXX43MM.xml"], ["FQNT42MM.xml"], ["WONT40MM.xml"])
}

data = {}
for cid, (nom, zona, vhf, lat, lon, h_inv, h_ver, cost, alt, av) in CENTROS.items():
    data[cid] = {
        "nombre": nom,
        "zona": zona,
        "vhf": vhf,
        "lat": lat,
        "lon": lon,
        "horarios_utc_invierno": h_inv,
        "horarios_utc_verano": h_ver,
        "xml_costeros": cost,
        "xml_altamar": alt,
        "xml_avisos": av,
        "tarifas": ["Tarifa 1 (Costero + Avisos)", "Tarifa 2 (Alta Mar + Costero)"]
    }

with open("data/ccs_config.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"OK: {len(data)} CCS generados en data/ccs_config.json")
