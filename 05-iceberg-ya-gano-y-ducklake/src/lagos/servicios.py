"""Levanta y baja los tres servicios de compose.yaml, y espera a que respondan."""
from __future__ import annotations

import subprocess
import time
import urllib.request

import duckdb
from botocore.exceptions import BotoCoreError, ClientError

from . import almacen, config

ESPERA_S = 120


def _compose(*args: str) -> str:
    try:
        r = subprocess.run(["docker", "compose", "-f", str(config.RAIZ / "compose.yaml"), *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("falta Docker: instala Docker Desktop y ábrelo") from None
    if r.returncode:
        raise RuntimeError(f"docker compose {args[0]} falló:\n{r.stderr.strip()[-800:]}")
    return r.stdout


def _esperar(nombre: str, probar) -> None:
    limite, ultimo = time.monotonic() + ESPERA_S, None
    while time.monotonic() < limite:
        try:
            return probar()
        except (OSError, duckdb.Error, BotoCoreError, ClientError) as e:
            ultimo = e
            time.sleep(1)
    raise RuntimeError(f"{nombre} no respondió en {ESPERA_S} s: {ultimo}")


def _probar_postgres() -> None:
    con = duckdb.connect()
    try:
        con.execute("LOAD postgres")
        con.execute(f"ATTACH 'host=127.0.0.1 port={config.puerto('POSTGRES')} user=postgres "
                    f"password={config.SECRETO} dbname=postgres' AS pg (TYPE postgres)")
        con.execute("SELECT * FROM postgres_query('pg', 'SELECT 1')").fetchall()
    finally:
        con.close()


def levantar() -> None:
    """Siempre parte de cero: una tabla de una corrida anterior cambiaría los conteos."""
    bajar()
    _compose("up", "-d")
    _esperar("el almacenamiento S3", lambda: almacen.crear_bucket(almacen.cliente()))
    _esperar("Postgres", _probar_postgres)
    url = f"http://127.0.0.1:{config.puerto('CATALOGO')}/v1/config"
    _esperar("el catálogo de Iceberg", lambda: urllib.request.urlopen(url, timeout=5).close())


def bajar() -> None:
    _compose("down", "-v", "--remove-orphans")
    if quedan := _compose("ps", "-aq").split():
        raise RuntimeError(f"quedaron {len(quedan)} contenedores del experimento sin borrar")


def version_docker() -> str:
    r = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("Docker no responde: ábrelo y vuelve a intentar")
    return r.stdout.strip()
