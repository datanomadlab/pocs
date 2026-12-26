"""Cuenta mensual y veredicto. Funciones puras: reciben números y devuelven números."""
from __future__ import annotations

import tomllib

from . import config

MIN_OPERACIONES = 22      # de 24, el criterio escrito en el README antes de medir
BAJA_MINIMA = 0.5         # la tasa de cifras inventadas tiene que bajar al menos a la mitad


def leer_escenario() -> dict:
    return tomllib.loads(config.ESCENARIO.read_text(encoding="utf-8"))


def maquina_mes(e: dict) -> float:
    return e["maquina"]["usd_hora"] * e["maquina"]["horas_mes"]


def glue_mes(e: dict) -> float:
    g, u = e["glue"], e["uso"]
    objetos = max(0, u["tablas"] - g["objetos_gratis"]) / 100_000 * g["usd_por_100_mil_objetos"]
    solicitudes = max(0, u["solicitudes_mes"] - g["solicitudes_gratis"]) / 1_000_000
    return objetos + solicitudes * g["usd_por_millon_solicitudes"]


def veredicto(ok: int, distintas: int, fugas: int, tasa_sin: float, tasa_con: float,
              memoria_mb: float, memoria_maquina_mb: float) -> str:
    """Aplica el criterio tal como está en el README."""
    if fugas or distintas:
        return "No todavía"
    bajan = tasa_sin > 0 and tasa_con <= tasa_sin * BAJA_MINIMA   # si no inventaba, no hay nada que demostrar
    if (ok >= MIN_OPERACIONES and bajan and memoria_mb < memoria_maquina_mb):
        return "Lo usaría"
    return "Depende"
