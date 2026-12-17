"""Cuánto costarían por API los tokens que el experimento midió con el modelo local.

Correr el modelo en este equipo no cobra nada. Para quien no tiene una máquina así, la pregunta es
cuánto pagaría por los mismos tokens en un modelo alojado: tokens medidos por la lista de precios
pública de escenario.toml. Es un estimado: otro modelo podría gastar otros tokens en la misma pregunta.
"""
from __future__ import annotations

import tomllib
from pathlib import Path
from statistics import median

from . import config


def cargar_escenario(ruta: Path = config.ESCENARIO) -> dict:
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    for p in datos.get("precio", []):
        for campo in ("modelo", "entrada_usd_millon", "salida_usd_millon", "fuente", "revisado"):
            if campo not in p:
                raise ValueError(f"escenario.toml: a un precio le falta '{campo}'")
    return datos


def usd(tokens: dict, precio: dict) -> float:
    return (tokens["entrada"] * precio["entrada_usd_millon"] + tokens["salida"] * precio["salida_usd_millon"]) / 1e6


def por_pregunta(tokens: list[dict], precio: dict) -> dict:
    costos = [usd(t, precio) for t in tokens]
    return {"mediana": median(costos) if costos else 0.0, "peor": max(costos, default=0.0),
            "total": sum(costos)}
