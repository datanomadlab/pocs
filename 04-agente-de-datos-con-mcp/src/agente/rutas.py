"""Cómo se conecta el agente a cada ruta. Lo único que cambia entre rutas es el servidor MCP."""
from __future__ import annotations

import os
import shutil
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx2
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from . import config, ontologia

SIN_TELEMETRIA = {"SLAYER_USAGE_REPORTING": "off", "DO_NOT_TRACK": "1"}


def _uvx(*args: str, env: dict | None = None) -> StdioServerParameters:
    return StdioServerParameters(command="uvx", args=["-q", *args],
                                 env={**os.environ, **(env or {})})


def servidor_sql() -> StdioServerParameters:
    """La línea base: el servidor MCP de DuckDB, que por defecto abre la bodega en solo lectura."""
    return _uvx(config.MOTHERDUCK_MCP, "--db-path", str(config.BODEGA))


def preparar_slayer() -> None:
    """Copia la capa escrita a mano (capa/) al almacenamiento de SLayer, con la ruta de la bodega."""
    if config.SLAYER_DATOS.exists():
        shutil.rmtree(config.SLAYER_DATOS)
    modelos = config.SLAYER_DATOS / "models" / "bodega"
    modelos.mkdir(parents=True)
    for archivo in sorted((config.CAPA / "bodega").glob("*.yaml")):
        shutil.copy(archivo, modelos / archivo.name)
    (config.SLAYER_DATOS / "datasources").mkdir()
    (config.SLAYER_DATOS / "datasources" / "bodega.yaml").write_text(
        "name: bodega\ntype: duckdb\n"
        f"connection_string: duckdb:///{config.BODEGA}\n"
        'description: "Bodega de ventas. Pedidos desde el 1 de enero de 1992 hasta el 2 de agosto de 1998."\n')


def servidor_slayer() -> StdioServerParameters:
    return _uvx("--from", config.SLAYER, "slayer", "mcp", "--storage", str(config.SLAYER_DATOS),
                env=SIN_TELEMETRIA)


@asynccontextmanager
async def conectar(ruta: str) -> AsyncIterator[Client]:
    """Un cliente MCP abierto contra el servidor de la ruta."""
    # Lo que los servidores escriben en stderr (avisos, trazas con rutas del equipo) va a un log,
    # no a la terminal: así no se mezcla con las respuestas ni aparece en la demo grabada.
    config.DATOS.mkdir(exist_ok=True)
    log = (config.DATOS / "servidores.log").open("a", encoding="utf-8")
    if ruta == "sql":
        servidor = stdio_client(servidor_sql(), errlog=log)
    elif ruta == "slayer":
        servidor = stdio_client(servidor_slayer(), errlog=log)
    elif ruta in ("ontologia", "directa"):
        s = ontologia.sesion()
        http = httpx2.AsyncClient(auth=ontologia.Portador(s), timeout=httpx2.Timeout(900.0, connect=30.0))
        servidor = streamable_http_client(config.AUTO_ONTOLOGY_MCP, http_client=http)
    else:
        raise ValueError(f"Ruta desconocida: {ruta}. Las rutas son {', '.join(config.RUTAS)}")
    try:
        async with Client(servidor, read_timeout_seconds=900) as cliente:
            yield cliente
    finally:
        log.close()
