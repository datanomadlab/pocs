"""Levanta, espera, mide y borra los contenedores del experimento."""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request

import httpx

from . import config

COMPOSE = ["docker", "compose", "-f", str(config.RAIZ / "compose.yaml")]
ESPERA = 120  # segundos como máximo para que un servicio responda


def compose(*args: str) -> str:
    r = subprocess.run([*COMPOSE, *args], capture_output=True, text=True, cwd=config.RAIZ)
    if r.returncode:
        raise RuntimeError(f"docker compose {args[0]} falló: {r.stderr.strip()[-600:]}")
    return r.stdout


def esperar(nombre: str, listo, segundos: float = ESPERA) -> float:
    """Repite `listo` hasta que dé verdadero. Devuelve cuánto tardó."""
    inicio = time.monotonic()
    while time.monotonic() - inicio < segundos:
        try:
            if listo():
                return time.monotonic() - inicio
        except (httpx.HTTPError, OSError, ValueError, KeyError):
            pass
        time.sleep(0.25)
    raise RuntimeError(f"{nombre} no respondió en {segundos:.0f} s. Mira: docker compose logs {nombre}")


def polaris_listo() -> bool:
    datos = {"grant_type": "client_credentials", "client_id": config.RAIZ_CREDENCIAL[0],
             "client_secret": config.RAIZ_CREDENCIAL[1], "scope": "PRINCIPAL_ROLE:ALL"}
    return httpx.post(f"{config.POLARIS}/api/catalog/v1/oauth/tokens", data=datos, timeout=3).status_code == 200


def trino_listo() -> bool:
    return not httpx.get(f"http://localhost:{config.TRINO_PUERTO}/v1/info", timeout=3).json()["starting"]


def s3_listo() -> bool:
    return httpx.get(f"{config.S3}/status", timeout=3).status_code < 500


def bajar_jars() -> None:
    """Los dos jars de Iceberg que Spark necesita. No baja lo que ya está."""
    config.JARS.mkdir(parents=True, exist_ok=True)
    for ruta in config.JARS_SPARK:
        destino = config.JARS / ruta.rsplit("/", 1)[1]
        if destino.exists():
            continue
        parcial = destino.with_suffix(".parcial")
        try:
            urllib.request.urlretrieve(f"{config.MAVEN}/{ruta}", parcial)
        except OSError as e:
            raise RuntimeError(f"No pude bajar {destino.name} de Maven Central: {e}") from e
        parcial.rename(destino)


def levantar(*cuales: str, solo_esperar: bool = False) -> None:
    """Enciende los servicios y espera a que respondan. `solo_esperar` no toca a Polaris, que ya está arriba."""
    compose("up", "-d", "--no-deps", *(c for c in cuales if c != "polaris")) if solo_esperar else compose("up", "-d", *cuales)
    if not cuales or "s3" in cuales:
        esperar("s3", s3_listo)
    if not cuales or "polaris" in cuales:
        esperar("polaris", polaris_listo)
    if not cuales or "trino" in cuales:
        esperar("trino", trino_listo)


def memoria_mb(*cuales: str) -> dict[str, float]:
    """Memoria en uso de cada servicio, en MB, según Docker."""
    ids = compose("ps", "-q", *cuales).split()
    salida = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{json .}}", *ids],
                            capture_output=True, text=True, check=True).stdout
    unidades = {"KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}
    uso = {}
    for linea in salida.splitlines():
        d = json.loads(linea)
        texto = d["MemUsage"].split("/")[0].strip()
        uso[d["Name"].split("-")[1]] = float(texto[:-3]) * unidades[texto[-3:]] / 1e6
    return uso


def borrar() -> None:
    compose("--profile", "salida", "down", "-v", "--remove-orphans")
