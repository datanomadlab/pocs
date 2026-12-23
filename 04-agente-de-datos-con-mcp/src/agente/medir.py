"""Corre las preguntas por cada ruta, las veces que diga REPETICIONES, y guarda cada respuesta.

Cada respuesta se agrega a data/corridas.jsonl en cuanto termina, así que una medición cortada se
retoma donde quedó: lo que ya está no se vuelve a preguntar. Las preguntas van de a una, para que
los tokens de cada una se puedan contar por tiempo en el contador.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import httpx
from openai import OpenAI

from . import agente, config, contador, rutas


def leer_corridas(origen: Path = config.CORRIDAS) -> list[dict]:
    if not origen.exists():
        return []
    return [json.loads(l) for l in origen.read_text(encoding="utf-8").splitlines() if l.strip()]


def hechas(corridas: list[dict]) -> set[tuple[str, str, int]]:
    return {(c["ruta"], c["id"], c["rep"]) for c in corridas}


def asegurar_contador() -> None:
    """Usa el contador si ya está corriendo; si no, lo levanta dentro de este proceso."""
    try:
        httpx.get(f"http://127.0.0.1:{config.PUERTO_CONTADOR}/api/version", timeout=5).raise_for_status()
        return
    except httpx.HTTPError:
        contador.servir()


def revisar_modelo() -> None:
    """El modelo tiene que estar bajado y Ollama tiene que dar el contexto que piden las herramientas."""
    try:
        etiquetas = httpx.get(f"{config.OLLAMA}/api/tags", timeout=10).json()
    except httpx.HTTPError as e:
        raise RuntimeError(f"Ollama no responde en {config.OLLAMA}. Ábrelo con: "
                           f"OLLAMA_CONTEXT_LENGTH={config.CONTEXTO} ollama serve") from e
    nombres = {m["name"] for m in etiquetas.get("models", [])}
    for m in (config.MODELO, config.MODELO_EMBEDDINGS):
        if m not in nombres:
            raise RuntimeError(f"Falta el modelo {m}. Bájalo con: make modelos")
    OpenAI(base_url=f"{config.OLLAMA}/v1", api_key="ollama").chat.completions.create(
        model=config.MODELO, messages=[{"role": "user", "content": "ok"}], max_tokens=1)
    cargados = httpx.get(f"{config.OLLAMA}/api/ps", timeout=10).json().get("models", [])
    contexto = max((m.get("context_length", 0) for m in cargados if m["name"] == config.MODELO), default=0)
    if contexto and contexto < config.CONTEXTO:
        raise RuntimeError(f"Ollama carga el modelo con {contexto} tokens de contexto y hacen falta "
                           f"{config.CONTEXTO}: ciérralo y ábrelo con OLLAMA_CONTEXT_LENGTH={config.CONTEXTO} ollama serve")


def solo_lectura(herramientas: list) -> list:
    """El agente solo ve las herramientas que el servidor marca como de lectura."""
    marcadas = [t for t in herramientas if t.annotations is not None]
    if not marcadas:
        return list(herramientas)
    return [t for t in herramientas if t.annotations and t.annotations.read_only_hint]


async def correr_ruta(ruta: str, preguntas: list[dict], repeticiones: int, ya: set,
                      mostrar=print, destino: Path = config.CORRIDAS) -> int:
    pendientes = [(rep, p) for rep in range(1, repeticiones + 1) for p in preguntas
                  if (ruta, p["id"], rep) not in ya]
    if not pendientes:
        return 0
    modelo = OpenAI(base_url=f"http://127.0.0.1:{config.PUERTO_CONTADOR}/v1", api_key="ollama",
                    timeout=config.TIEMPO_MAX_PREGUNTA)
    async with rutas.conectar(ruta) as cliente:
        visibles = solo_lectura((await cliente.list_tools()).tools)
        herramientas = [agente.herramienta_openai(t) for t in visibles]
        for n, (rep, p) in enumerate(pendientes, 1):
            inicio = time.time()
            if ruta == "directa":
                respuesta = await agente.preguntar_directo(p["texto"], cliente)
            else:
                respuesta = await agente.preguntar(p["texto"], cliente, modelo, herramientas)
            entrada, salida, llamadas = contador.tokens_entre(inicio, time.time())
            fila = {"ruta": ruta, "id": p["id"], "rep": rep, "tipo": p["tipo"],
                    "respuesta": respuesta.como_dict(),
                    "tokens": {"entrada": entrada, "salida": salida, "llamadas": llamadas}}
            with destino.open("a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            cifra = "no puedo" if respuesta.no_puedo else (respuesta.cifra if respuesta.cerrada else "sin cierre")
            mostrar(f"    {config.NOMBRE_RUTA[ruta][:22]:<22} {n:>3}/{len(pendientes)}  {p['id']} "
                    f"rep {rep}  {respuesta.segundos:>5.0f} s  {cifra}")
    return len(pendientes)


def medir(preguntas: list[dict], rutas_a_medir: tuple[str, ...] = config.RUTAS,
          repeticiones: int = config.REPETICIONES, mostrar=print) -> int:
    asegurar_contador()
    revisar_modelo()
    ya = hechas(leer_corridas())
    total = 0
    for ruta in rutas_a_medir:
        servidor = None
        if ruta == "slayer":
            rutas.preparar_slayer()
        if ruta in ("ontologia", "directa"):
            from . import ontologia
            servidor = ontologia.servidor_mcp()
        try:
            total += asyncio.run(correr_ruta(ruta, preguntas, repeticiones, ya, mostrar))
        finally:
            if servidor:
                servidor.terminate()
                servidor.wait(timeout=30)  # que suelte el puerto antes de levantar el siguiente
    return total
