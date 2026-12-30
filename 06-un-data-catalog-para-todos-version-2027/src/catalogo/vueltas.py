"""Prueba 3: las 16 preguntas con el catálogo sin descripciones y con ellas.

Cada respuesta se guarda en data/corridas.jsonl en cuanto termina: una medición cortada se retoma.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager

import httpx
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from openai import OpenAI

from . import agente, config

VUELTAS = ("sin", "con")
NOMBRE = {"sin": "Solo nombres", "con": "Con definiciones"}


def leer_corridas() -> list[dict]:
    if not config.CORRIDAS.exists():
        return []
    return [json.loads(l) for l in config.CORRIDAS.read_text(encoding="utf-8").splitlines() if l.strip()]


def condiciones() -> dict:
    """Lo que no puede cambiar entre dos respuestas que se comparan."""
    return {"modelo": config.MODELO, "escala": config.ESCALA, "razonamiento": config.RAZONAMIENTO}


def revisar_mezcla(corridas: list[dict]) -> None:
    otras = [c for c in corridas if c.get("condiciones") != condiciones()]
    if otras:
        raise RuntimeError(f"Hay {len(otras)} respuestas guardadas con otro modelo, escala o razonamiento. "
                           "Borra data/corridas.jsonl para medir de nuevo")


def pendientes(preguntas: list[dict], corridas: list[dict], vuelta: str, repeticiones: int) -> list[tuple[int, dict]]:
    ya = {(c["vuelta"], c["id"], c["rep"]) for c in corridas}
    return [(rep, p) for rep in range(1, repeticiones + 1) for p in preguntas if (vuelta, p["id"], rep) not in ya]


def revisar_modelo() -> None:
    """El modelo tiene que estar bajado y abierto con el contexto que piden las herramientas."""
    abrir = f"OLLAMA_CONTEXT_LENGTH={config.CONTEXTO} ollama serve"
    try:
        nombres = {m["name"] for m in httpx.get(f"{config.OLLAMA}/api/tags", timeout=10).json().get("models", [])}
    except httpx.HTTPError as e:
        raise RuntimeError(f"Ollama no responde. Ábrelo en otra terminal con: {abrir}") from e
    if config.MODELO not in nombres:
        raise RuntimeError(f"Falta el modelo. Bájalo con: ollama pull {config.MODELO}")
    OpenAI(base_url=f"{config.OLLAMA}/v1", api_key="ollama").chat.completions.create(
        model=config.MODELO, messages=[{"role": "user", "content": "ok"}], max_tokens=1)
    cargados = httpx.get(f"{config.OLLAMA}/api/ps", timeout=10).json().get("models", [])
    contexto = max((m.get("context_length", 0) for m in cargados if m["name"] == config.MODELO), default=0)
    if contexto and contexto < config.CONTEXTO:
        raise RuntimeError(f"Ollama abrió el modelo con {contexto} tokens de contexto. Ciérralo y ábrelo con: {abrir}")


@asynccontextmanager
async def conectar():
    servidor = StdioServerParameters(command=sys.executable, args=["-m", "catalogo.servidor_mcp"],
                                     env={**os.environ, "PYTHONPATH": str(config.RAIZ / "src")})
    with (config.DATOS / "servidor-mcp.log").open("a", encoding="utf-8") as log:
        async with Client(stdio_client(servidor, errlog=log), read_timeout_seconds=300) as cliente:
            yield cliente


async def _correr(vuelta: str, faltan: list[tuple[int, dict]], mostrar) -> None:
    modelo = OpenAI(base_url=f"{config.OLLAMA}/v1", api_key="ollama", timeout=config.TIEMPO_MAX_PREGUNTA)
    async with conectar() as cliente:
        herramientas = [agente.herramienta_openai(t) for t in (await cliente.list_tools()).tools]
        for n, (rep, p) in enumerate(faltan, 1):
            r = await agente.preguntar(p["texto"], cliente, modelo, herramientas)
            fila = {"vuelta": vuelta, "id": p["id"], "rep": rep, "tipo": p["tipo"],
                    "condiciones": condiciones(), "respuesta": r.como_dict()}
            with config.CORRIDAS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            mostrar(vuelta, n, len(faltan), p, r)


def correr(vuelta: str, preguntas: list[dict], mostrar, repeticiones: int = config.REPETICIONES) -> None:
    guardadas = leer_corridas()
    revisar_mezcla(guardadas)
    faltan = pendientes(preguntas, guardadas, vuelta, repeticiones)
    if faltan:
        asyncio.run(_correr(vuelta, faltan, mostrar))
