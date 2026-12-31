#!/usr/bin/env python3
"""Le hace a dux las 12 preguntas del experimento 04, sin red, y guarda cada respuesta.

    python3 prueba.py medir     # hace las preguntas que falten, una por una
    python3 prueba.py definir   # repite las tres con trampa, con la definición escrita en la pregunta
    python3 prueba.py resumen   # cuenta desde respuestas.json y revision.json

Necesita dux 0.4.1, su modelo Qwen3.5 9B y el data warehouse del 04 (`make demo` o `make setup` allá).
Rutas por variable de entorno: DUX, MODELO, BASE. Solo usa la biblioteca estándar.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EXPERIMENTO_04 = AQUI.parents[1] / "04-agente-de-datos-con-mcp"
DUX = Path(os.environ.get("DUX", "/Applications/dux.app")) / "Contents/MacOS/DuckDB"
MODELO = Path(os.environ.get(
    "MODELO", Path.home() / "Library/Application Support/DuckDB/Models/Qwen3.5-9B-Q4_K_M.gguf"))
BASE = Path(os.environ.get("BASE", EXPERIMENTO_04 / "data/bodega.duckdb"))
RESPUESTAS, REVISION = AQUI / "respuestas.json", AQUI / "revision.json"
CON_DEFINICION = AQUI / "con-definicion.json"
VUELTAS = 2              # la primera se compara con el 04; la segunda dice si es estable
SEGUNDOS_MAX = 300


def archivo_04() -> dict:
    return tomllib.loads((EXPERIMENTO_04 / "preguntas.toml").read_text(encoding="utf-8"))


def preguntas() -> list[dict]:
    return archivo_04()["pregunta"]


def preguntar(texto: str) -> dict:
    """Una conversación nueva por pregunta. Cada paso trae su SQL y lo que devolvió."""
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "respuesta.json"
        orden = ["sandbox-exec", "-f", str(AQUI / "sin_red.sb"), str(DUX), "--ask", texto,
                 "--database", str(BASE), "--model", str(MODELO), "--cache", tmp, "--json", str(salida)]
        proceso = subprocess.run(orden, capture_output=True, text=True, timeout=SEGUNDOS_MAX)
        if not salida.exists() or not (turnos := json.loads(salida.read_text(encoding="utf-8"))):
            raise RuntimeError(f"dux no respondió: {(proceso.stdout + proceso.stderr)[-800:]}")
        turno = turnos[0]
    return {"estado": turno["state"], "segundos": round(turno["seconds"], 1), "respuesta": turno["prose"],
            "sql": [p["sql"] for p in turno["steps"] if p.get("sql")],
            "resultados": [{"sql": r["sql"], "filas": r.get("rows", [])[:5]} for r in turno["results"]]}


def medir() -> None:
    hechas = json.loads(RESPUESTAS.read_text(encoding="utf-8")) if RESPUESTAS.exists() else []
    listas = {(r["id"], r["vuelta"]) for r in hechas}
    for vuelta in range(1, VUELTAS + 1):
        for p in preguntas():
            if (p["id"], vuelta) in listas:
                continue
            hechas = [*hechas, {"id": p["id"], "vuelta": vuelta, "pregunta": p["texto"], **preguntar(p["texto"])}]
            RESPUESTAS.write_text(json.dumps(hechas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(vuelta, p["id"], hechas[-1]["segundos"], "s ·", hechas[-1]["respuesta"][:110].replace("\n", " "), flush=True)


def definir() -> None:
    """Se agregó después de medir, al ver que las tres inventadas eran las tres con trampa."""
    definiciones, hechas = archivo_04()["definiciones"], []
    for p in (p for p in preguntas() if p["tipo"] == "definicion"):
        texto = f"{p['texto']} Definición: {definiciones[p['definicion']]}"
        hechas = [*hechas, {"id": p["id"], "pregunta": texto, **preguntar(texto)}]
        print(p["id"], hechas[-1]["segundos"], "s ·", hechas[-1]["respuesta"][:300], flush=True)
    CON_DEFINICION.write_text(json.dumps(hechas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def resumen() -> None:
    revision = json.loads(REVISION.read_text(encoding="utf-8"))
    respuestas = json.loads(RESPUESTAS.read_text(encoding="utf-8"))
    for vuelta in range(1, VUELTAS + 1):
        clases = Counter(r["clase"] for r in revision if r["vuelta"] == vuelta)
        segundos = sorted(r["segundos"] for r in respuestas if r["vuelta"] == vuelta)
        print(f"vuelta {vuelta}: {dict(clases)} · mediana {segundos[len(segundos) // 2]} s · peor {segundos[-1]} s")


if __name__ == "__main__":
    {"medir": medir, "definir": definir, "resumen": resumen}.get(sys.argv[1] if len(sys.argv) > 1 else "medir", medir)()
