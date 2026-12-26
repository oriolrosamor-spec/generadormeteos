"""Traducción de los boletines: motor de reglas + autocorrector + revisor.

Sin IA: usa lo ya aprendido en meteo-ccs-palma (data/aprendido.json) y señala
las frases que el revisor no da por buenas."""
import re
from pathlib import Path

from services import motor_palma
from services.autocorrector import Autocorrector, leer_memoria

_MEMORIA = Path(__file__).resolve().parent.parent / "data" / "aprendido.json"


def _original(f):
    return getattr(f, "motor_original", f)


_auto = Autocorrector(_original(motor_palma.traducir_en), leer_memoria(_MEMORIA))


def traducir_en(texto):
    en = _auto.traducir(texto)
    # Avisos con dos rumbos («N Y NW 7 A 9»): el motor los deja como
    # «7 WINDS EXPECTED TO 9» o «VIENTOS DEL N & NW 7 TO 9 IN PROGRESS».
    en = re.sub(r"\b(\d+) WINDS (EXPECTED|IN PROGRESS) (TO|OR) (\d+)\b", r"\1 \3 \4 WINDS \2", en)
    return re.sub(r"\bVIENTOS DEL ([NSEW]{1,3}(?: (?:&|OR) [NSEW]{1,3})* \d+(?: (?:TO|OR) \d+)?) IN PROGRESS\b",
                  r"\1 WINDS IN PROGRESS", en)


def problemas(es, en):
    return _auto.problemas(es, en)


# obtener_datos() (CCS Palma) llama a traducir_en dentro del motor: que pase también por aquí.
traducir_en.motor_original = _auto.motor
motor_palma.traducir_en = traducir_en
