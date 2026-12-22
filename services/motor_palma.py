with open("enviar_nube.py", "r", encoding="utf-8") as f:
    code = f.read()

base = "https://" + "www.aemet.es/xml/maritima/"
old_block = code[code.find("URLS_AEMET = {"):code.find("DIAS_ES =")]
new_block = f'''URLS_AEMET = {{
    "altamar": "{base}FQMQ42MM.xml",
    "avisos_am": "{base}WOMQ40MM.xml",
    "costera": "{base}FQXX44MM.xml"
}}

'''
code = code.replace(old_block, new_block)

old_tts = '    seg = AudioSegment.from_mp3(tmp_mp3)'
new_tts = '''    import subprocess
    tmp_wav = tmp_mp3 + ".wav"
    subprocess.run(["ffmpeg", "-y", "-i", tmp_mp3, tmp_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seg = AudioSegment.from_wav(tmp_wav)
    if os.path.exists(tmp_wav):
        os.remove(tmp_wav)'''
code = code.replace(old_tts, new_tts)

old_obs = code[code.find("def obtener_datos():"):code.find("def crear_pdf(")]
new_obs = '''def partir_vto_mar(texto_raw):
    t = limpiar_texto(texto_raw).upper()
    if not t:
        return "", ""
    if t in ("ID", "ÍDEM", "ID."):
        return "ID", "ID"
    partes = [limpiar_texto(p) for p in t.split(".") if limpiar_texto(p)]
    vto = (partes[0] + ".") if len(partes) >= 1 else ""
    mar = (". ".join(partes[1:]) + ".") if len(partes) >= 2 else ""
    return vto, mar

def obtener_datos():
    root_am = parsear_xml(descargar_bytes(URLS_AEMET["altamar"]))
    root_cos = parsear_xml(descargar_bytes(URLS_AEMET["costera"]))
    try:
        root_av = parsear_xml(descargar_bytes(URLS_AEMET["avisos_am"], intentos=2))
    except Exception:
        root_av = None

    av_en, av_es, av_meta = [], [], []
    am = {}
    cos = {}

    zonas_am = [("9204", "CABRERA HSA", "AM CABRERA"), ("9205", "BALEARES HSA", "AM BALEARES"), ("9206", "MENORCA HSA", "AM MENORCA")]
    for zid, nom_en, nom_es in zonas_am:
        zona_el = next((z for z in root_am.findall(".//zona") if z.get("id") == zid), None)
        if zona_el is not None:
            txt_el = zona_el.find(".//texto")
            vto_es, mar_es = partir_vto_mar(txt_el.text if txt_el is not None else "")
            am[zid] = {
                "vto_es": vto_es,
                "vto_en": traducir_en(vto_es),
                "mar_es": mar_es,
                "mar_en": traducir_en(mar_es)
            }

        if root_av is not None:
            av_z = next((z for z in root_av.findall(".//zona") if z.get("id") == zid), None)
            if av_z is not None:
                av_txt_el = av_z.find(".//texto")
                if av_txt_el is not None and limpiar_texto(av_txt_el.text):
                    txt_es = limpiar_texto(av_txt_el.text).upper()
                    txt_en = traducir_en(txt_es)
                    av_en.append(f"{nom_en}: {txt_en}")
                    av_es.append(f"{nom_es}: {txt_es}")
                    av_meta.append({"zid": zid, "txt_en": txt_en, "txt_es": txt_es, "en_curso": "EN CURSO" in txt_es})

    subzonas = ["8040731", "8040732", "8040740", "8040711", "8040712", "8040713", "8040714", "8040760", "8040720", "8040770", "8040780"]
    for sid in subzonas:
        sub_el = next((s for s in root_cos.findall(".//subzona") if s.get("id") == sid), None)
        if sub_el is not None:
            txt_el = sub_el.find(".//texto")
            vto_es, mar_es = partir_vto_mar(txt_el.text if txt_el is not None else "")
            cos[sid] = {
                "vto_es": vto_es,
                "vto_en": traducir_en(vto_es),
                "mar_es": mar_es,
                "mar_en": traducir_en(mar_es)
            }

    return av_en, av_es, av_meta, am, cos

'''
code = code.replace(old_obs, new_obs)

with open("prueba_local.py", "w", encoding="utf-8") as f:
    f.write(code)
print("prueba_local.py generado correctamente.")
