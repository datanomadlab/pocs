"""Rutas y parámetros del experimento. Lo que el lector quiera cambiar va en .env (ver .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data"
MEDICION = DATOS / "medicion.json"
RESULTADOS = RAIZ / "docs" / "resultados.md"
TABLAS = RAIZ / "docs" / "tablas.toml"

ETIQUETAS = ("medido", "estimado", "simulado", "modelo")

FUENTE = "https://dumps.wikimedia.org/other/pageviews/2024/2024-01/pageviews-20240101-050000.gz"
FUENTE_SHA256 = "eccf2808f75db1df463c8e48ba7f56eb80f12b387700565f48095a770b77817e"
PROYECTOS = ("es", "es.m")          # Wikipedia en español, escritorio y móvil

BUCKET, CLAVE, SECRETO, REGION = "lago", "lab", "solo-local", "us-east-1"
HILOS, MEMORIA = 4, "4GB"           # DuckDB, para parecerse a un contenedor chico


@dataclass(frozen=True)
class Parametros:
    inserts: int
    lotes: tuple[int, ...]
    rondas: int
    repeticiones: int


def _entero(nombre: str, defecto: int) -> int:
    crudo = os.environ.get(nombre) or str(defecto)
    try:
        valor = int(crudo)
    except ValueError:
        raise ValueError(f"{nombre}={crudo!r} no es un número entero") from None
    if valor < 1:
        raise ValueError(f"{nombre} tiene que ser 1 o más, no {valor}")
    return valor


def parametros() -> Parametros:
    crudo = os.environ.get("LOTES") or "1,10,100"
    try:
        lotes = tuple(sorted({int(x) for x in crudo.split(",")}))
    except ValueError:
        raise ValueError(f"LOTES={crudo!r}: van números separados por coma, como 1,10,100") from None
    if lotes[0] < 1:
        raise ValueError("cada lote tiene que tener al menos 1 fila")
    return Parametros(_entero("INSERTS", 1440), lotes, _entero("RONDAS", 3), _entero("REPETICIONES", 10))


def puerto(servicio: str) -> int:
    return _entero(f"PUERTO_{servicio}", {"S3": 58333, "CATALOGO": 58181, "POSTGRES": 55432}[servicio])
