#!/usr/bin/env python3
"""El agente del experimento 04, sin cambiarle nada más que el modelo, con sus mismas 12 preguntas.

    uv run --project ../../04-agente-de-datos-con-mcp python prueba.py medir     # dos vueltas por modelo
    uv run --project ../../04-agente-de-datos-con-mcp python prueba.py definir   # las tres con trampa, con su definición
    uv run --project ../../04-agente-de-datos-con-mcp python prueba.py resumen   # cuenta desde los archivos guardados

Necesita OPENROUTER_API_KEY y el data warehouse del 04 (BASE, si está en otra carpeta).
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
import tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from openai import OpenAI

AQUI = Path(__file__).resolve().parent
EXPERIMENTO_04 = AQUI.parents[1] / "04-agente-de-datos-con-mcp"
sys.path.insert(0, str(EXPERIMENTO_04 / "src"))
from agente import agente, config, rutas  # noqa: E402
from agente.evaluar import clasificar  # noqa: E402
from agente.medir import solo_lectura  # noqa: E402

config.BODEGA = Path(os.environ.get("BASE", config.BODEGA)).resolve()
RESPUESTAS, CON_DEFINICION = AQUI / "respuestas.json", AQUI / "con-definicion.json"
REVISION = AQUI / "revision.json"
VUELTAS = 2
TOPE_USD = 1.5  # se detiene al llegar, contando las dos partes
INTENTOS = 3  # una caída de la API no es una respuesta: se repite la pregunta
PAUSA = 3.3    # segundos entre llamadas a un mismo modelo: una cuenta nueva tiene 20 por minuto

# Un solo proveedor por modelo y sin cambio automático, para que se pueda repetir.
MODELOS = {
    "GPT-6 Luna": {"id": "openai/gpt-6-luna", "proveedor": "openai"},
    "Claude Sonnet 5.6": {"id": "anthropic/claude-sonnet-5.6", "proveedor": "anthropic"},
    "Gemini 3.8 Flash": {"id": "google/gemini-3.8-flash", "proveedor": "google-ai-studio"},
    "DeepSeek V4.1 Flash": {"id": "deepseek/deepseek-v4.1-flash-1214", "proveedor": "deepinfra/fp8"},
    "Qwen4 Max": {"id": "qwen/qwen4-max", "proveedor": "alibaba"},
    # El control: el modelo del 04, sin razonamiento como allá, pero servido por API.
    "Qwen3.5 9B": {"id": "qwen/qwen3.5-9b", "proveedor": "deepinfra/bf16", "razonar": False},
}
_cerrojo = threading.Lock()
_turno = {m["id"]: 0.0 for m in MODELOS.values()}  # cuándo se puede volver a llamar a cada modelo


def esperar_turno(modelo: str) -> float:
    with _cerrojo:
        ahora = time.monotonic()
        turno = max(ahora, _turno[modelo])
        _turno[modelo] = turno + PAUSA
    time.sleep(turno - ahora)
    return turno - ahora


class Modelo:
    """Se hace pasar por el cliente de OpenAI que espera el agente: fija modelo y proveedor, devuelve
    el razonamiento en el paso siguiente (la API lo pide) y anota costo, tokens y SQL."""

    def __init__(self, ficha: dict):
        self.ficha, self.razonamiento = ficha, {}
        self.api = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"],
                          timeout=config.TIEMPO_MAX_PREGUNTA, max_retries=0)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.crear))
        self.reiniciar()

    def reiniciar(self) -> None:
        self.uso = {"usd": 0.0, "entrada": 0, "salida": 0, "proveedores": set(), "consultas": [], "espera": 0.0}

    def _con_razonamiento(self, mensaje: dict) -> dict:
        llamadas = mensaje.get("tool_calls") or []
        detalle = self.razonamiento.get(llamadas[0]["id"]) if llamadas else None
        return {**mensaje, "reasoning_details": detalle} if detalle else mensaje

    def crear(self, model: str, messages: list[dict], tools: list[dict]):
        extra = {"provider": {"only": [self.ficha["proveedor"]], "allow_fallbacks": False}}
        if self.ficha.get("razonar") is False:
            extra["reasoning"] = {"enabled": False}
        self.uso["espera"] += esperar_turno(self.ficha["id"])
        salida = self.api.chat.completions.create(
            model=self.ficha["id"], messages=[self._con_razonamiento(m) for m in messages], tools=tools, extra_body=extra)
        if not salida.choices:
            raise RuntimeError(f"respuesta vacía: {salida.model_dump()}"[:400])
        mensaje, uso = salida.choices[0].message, salida.usage
        llamadas = mensaje.tool_calls or []
        if llamadas and (detalle := getattr(mensaje, "reasoning_details", None)):
            self.razonamiento[llamadas[0].id] = detalle
        self.uso["usd"] += getattr(uso, "cost", 0) or 0
        self.uso["entrada"] += uso.prompt_tokens
        self.uso["salida"] += uso.completion_tokens
        self.uso["proveedores"].add(getattr(salida, "provider", "?"))
        self.uso["consultas"] += [c.function.arguments for c in llamadas if c.function.name != "responder"]
        return salida


def archivo_04() -> dict:
    return tomllib.loads((EXPERIMENTO_04 / "preguntas.toml").read_text(encoding="utf-8"))


def leer(origen: Path) -> list[dict]:
    return json.loads(origen.read_text(encoding="utf-8")) if origen.exists() else []


def guardar(destino: Path, fila: dict) -> None:
    with _cerrojo:
        filas = sorted([*leer(destino), fila], key=lambda f: (list(MODELOS).index(f["modelo"]), f["vuelta"], f["id"]))
        destino.write_text(json.dumps(filas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        gastado = sum(f["usd"] for origen in (RESPUESTAS, CON_DEFINICION) for f in leer(origen))
    print(f"{fila['modelo']:<20} v{fila['vuelta']} {fila['id']} {fila['segundos']:>6.1f} s  "
          f"{'no puedo' if fila['no_puedo'] else fila['cifra']}  {fila['error'][:120]}", flush=True)
    if gastado > TOPE_USD:
        raise SystemExit(f"Se pasó el tope de USD {TOPE_USD}: {gastado:.2f}")


async def correr(nombre: str, vuelta: int, preguntas: list[dict], destino: Path) -> None:
    hechas = {(f["modelo"], f["vuelta"], f["id"]) for f in leer(destino)}
    pendientes = [p for p in preguntas if (nombre, vuelta, p["id"]) not in hechas]
    if not pendientes:
        return
    modelo = Modelo(MODELOS[nombre])
    async with rutas.conectar("sql") as cliente:
        herramientas = [agente.herramienta_openai(t) for t in solo_lectura((await cliente.list_tools()).tools)]
        for p in pendientes:
            for _ in range(INTENTOS):
                modelo.reiniciar()
                r = await agente.preguntar(p["texto"], cliente, modelo, herramientas)
                if r.cerrada or r.error.startswith("no cerró") or not r.error:
                    break
                await asyncio.sleep(PAUSA * 5)
            else:
                raise RuntimeError(f"{nombre} no respondió {p['id']} tras {INTENTOS} intentos: {r.error}")
            r.segundos = round(r.segundos - modelo.uso.pop("espera"), 2)
            uso = {**modelo.uso, "usd": round(modelo.uso["usd"], 6), "proveedores": sorted(modelo.uso["proveedores"])}
            guardar(destino, {"modelo": nombre, "vuelta": vuelta, "id": p["id"], "pregunta": p["texto"], **r.como_dict(), **uso})


def en_paralelo(tareas: list[tuple]) -> None:
    with ThreadPoolExecutor(len(tareas)) as grupo:
        for futuro in [grupo.submit(lambda t=t: asyncio.run(correr(*t))) for t in tareas]:
            futuro.result()


def medir() -> None:
    preguntas = archivo_04()["pregunta"]
    en_paralelo([(m, v, preguntas, RESPUESTAS) for m in MODELOS for v in range(1, VUELTAS + 1)])


def definir() -> None:
    datos = archivo_04()
    preguntas = [{**p, "texto": f"{p['texto']} Definición: {datos['definiciones'][p['definicion']]}"}
                 for p in datos["pregunta"] if p["tipo"] == "definicion"]
    en_paralelo([(m, 1, preguntas, CON_DEFINICION) for m in MODELOS])


def clasificadas(origen: Path) -> list[dict]:
    """La clase la pone el código del 04; revision.json corrige lo que se vio al leer el SQL."""
    import duckdb

    datos = archivo_04()
    por_id = {p["id"]: p for p in datos["pregunta"]}
    with duckdb.connect(str(config.BODEGA), read_only=True) as base:
        correctas = {i: float(base.execute(p["correcta"]).fetchone()[0]) for i, p in por_id.items() if p.get("correcta")}
    notas = {(n["archivo"], n["modelo"], n["vuelta"], n["id"]): n for n in leer(REVISION)}
    filas = []
    for f in leer(origen):
        nota = notas.get((origen.name, f["modelo"], f["vuelta"], f["id"]), {})
        clase = nota.get("clase") or clasificar(por_id[f["id"]], f, correctas.get(f["id"]), datos["tolerancia"])
        filas.append({**f, "clase": clase, "avisada": nota.get("avisada", False), "tipo": por_id[f["id"]]["tipo"],
                      "correcta": correctas.get(f["id"])})
    return filas


def resumen() -> None:
    for origen in (RESPUESTAS, CON_DEFINICION):
        print(f"\n{origen.name}")
        filas = clasificadas(origen)
        for m, v in sorted({(f["modelo"], f["vuelta"]) for f in filas}, key=lambda t: (list(MODELOS).index(t[0]), t[1])):
            grupo = [f for f in filas if (f["modelo"], f["vuelta"]) == (m, v)]
            segundos = sorted(f["segundos"] for f in grupo)
            print(f"{m:<20} v{v} {dict(Counter(f['clase'] for f in grupo))} · avisadas {sum(f['avisada'] for f in grupo)}"
                  f" · USD {sum(f['usd'] for f in grupo):.3f} · mediana {segundos[len(segundos) // 2]:.0f} s")


if __name__ == "__main__":
    {"medir": medir, "definir": definir, "resumen": resumen}[sys.argv[1] if len(sys.argv) > 1 else "resumen"]()
