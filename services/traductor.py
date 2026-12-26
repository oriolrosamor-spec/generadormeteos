"""Traducción de los boletines: motor de reglas + autocorrector + revisor.

Sin IA: usa lo ya aprendido en meteo-ccs-palma (data/aprendido.json) y señala
las frases que el revisor no da por buenas."""
from pathlib import Path

from services import motor_palma
from services.autocorrector import Autocorrector, leer_memoria

_MEMORIA = Path(__file__).resolve().parent.parent / "data" / "aprendido.json"


def _original(f):
    return getattr(f, "motor_original", f)


_auto = Autocorrector(_original(motor_palma.traducir_en), leer_memoria(_MEMORIA))


def traducir_en(texto):
    return _auto.traducir(texto)


def problemas(es, en):
    return _auto.problemas(es, en)


# obtener_datos() (CCS Palma) llama a traducir_en dentro del motor: que pase también por aquí.
traducir_en.motor_original = _auto.motor
motor_palma.traducir_en = traducir_en
