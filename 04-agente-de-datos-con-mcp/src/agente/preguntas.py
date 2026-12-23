"""Las 30 preguntas (preguntas.toml) y la cifra correcta de cada una, calculada con su SQL."""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

import duckdb

from . import config

TIPOS = ("directa", "definicion", "sin_respuesta")


def cargar(ruta: Path = config.PREGUNTAS) -> dict:
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    preguntas = datos.get("pregunta", [])
    ids = [p["id"] for p in preguntas]
    if len(ids) != len(set(ids)):
        raise ValueError("Hay preguntas con el mismo id en preguntas.toml")
    for p in preguntas:
        if p.get("tipo") not in TIPOS:
            raise ValueError(f"{p.get('id')}: tipo '{p.get('tipo')}' no es {', '.join(TIPOS)}")
        if (p["tipo"] == "sin_respuesta") == bool(p.get("correcta")):
            raise ValueError(f"{p['id']}: solo las preguntas sin respuesta van sin SQL de la cifra correcta")
        if p.get("definicion") and p["definicion"] not in datos.get("definiciones", {}):
            raise ValueError(f"{p['id']}: la definición '{p['definicion']}' no está en [definiciones]")
    return {"tolerancia": float(datos.get("tolerancia", 0.005)), "definiciones": datos.get("definiciones", {}),
            "preguntas": preguntas}


def calcular_correctas(preguntas: list[dict], bodega: Path = config.BODEGA) -> dict[str, float]:
    """Corre el SQL escrito a mano de cada pregunta. Las sin respuesta no tienen cifra."""
    con = duckdb.connect(str(bodega), read_only=True)
    try:
        return {p["id"]: float(con.execute(p["correcta"]).fetchone()[0])
                for p in preguntas if p.get("correcta")}
    finally:
        con.close()


def guardar_correctas(correctas: dict[str, float], destino: Path = config.DATOS / "correctas.json") -> None:
    destino.write_text(json.dumps(correctas, indent=2), encoding="utf-8")


def leer_correctas(origen: Path = config.DATOS / "correctas.json") -> dict[str, float]:
    if not origen.exists():
        raise RuntimeError("Faltan las cifras correctas. Corre primero: make demo")
    return json.loads(origen.read_text(encoding="utf-8"))
