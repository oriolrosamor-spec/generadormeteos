"""Motor de deriva SAR: posición, hora y objeto -> zonas de búsqueda por horizonte."""
from .caso import Ajustes, Caso, Serie
from .motor import calcular

__all__ = ["Ajustes", "Caso", "Serie", "calcular"]
