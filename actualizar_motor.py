"""Trae el motor de traducción desde una copia local de meteo-ccs-palma.

Uso: python actualizar_motor.py ../meteo-ccs-palma
Copia motor, autocorrector (sin la parte de Gemini, que aquí no se usa), revisor,
frases de prueba y lo aprendido (rama «aprendizaje»). Después hay que pasar:
python -m unittest discover tests"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def main(origen):
    def leer(nombre):
        return (origen / nombre).read_text(encoding="utf-8")

    # El audio no se genera en la web: sin edge_tts ni pydub.
    motor = re.sub(r"^(import edge_tts|from pydub import)", r"# \1", leer("enviar_nube.py"), flags=re.M)

    capa, corte, _ = leer("autocorrector.py").partition("# --- Gemini ---")
    if not corte or "\nimport revisor\n" not in capa:
        sys.exit("autocorrector.py ha cambiado de estructura: revisa actualizar_motor.py")
    capa = capa.replace("\nimport revisor\n", "\nfrom services import revisor\n")
    capa = capa.replace("import urllib.error\nimport urllib.request\n", "").rstrip() + "\n"

    git = ["git", "-C", str(origen)]
    subprocess.run([*git, "fetch", "-q", "--depth=1", "origin", "aprendizaje"], check=True)
    memoria = json.loads(subprocess.run([*git, "show", "FETCH_HEAD:aprendido.json"], check=True,
                                        capture_output=True, encoding="utf-8").stdout)
    memoria = {k: memoria[k] for k in ("reglas", "frases", "toponimos")}

    salida = {
        "services/motor_palma.py": motor,
        "services/autocorrector.py": capa,
        "services/revisor.py": leer("revisor.py"),
        "data/aprendido.json": json.dumps(memoria, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        "tests/baseline_espana.json": leer("baseline_espana.json"),
        "tests/frases_dificiles.json": leer("frases_dificiles.json"),
    }
    for ruta, texto in salida.items():      # nada se escribe si algún fichero está roto
        if ruta.endswith(".py"):
            ast.parse(texto, ruta)
        else:
            json.loads(texto)
    for ruta, texto in salida.items():
        destino = AQUI / ruta
        destino.parent.mkdir(exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        print("Actualizado", ruta)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
