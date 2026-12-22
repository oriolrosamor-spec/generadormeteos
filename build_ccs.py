import json
from data.zonas_sasemar import ZONAS_CCS

with open("data/ccs_config.json", "w", encoding="utf-8") as f:
    json.dump(ZONAS_CCS, f, ensure_ascii=False, indent=2)

print(f"OK: {len(ZONAS_CCS)} CCS generados en data/ccs_config.json")
