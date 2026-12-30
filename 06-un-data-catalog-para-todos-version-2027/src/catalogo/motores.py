"""Los tres motores detrás de la misma interfaz: `ejecutar(sql, como)` devuelve filas o lanza ErrorMotor.

Cada identidad entra con su propia credencial de Polaris. Ningún motor conoce la llave del bucket.
"""
from __future__ import annotations

import json
import subprocess
from typing import Protocol

import duckdb
import trino

from . import config, servicios
from .polaris import Identidad

TOKENS = f"{config.POLARIS}/api/catalog/v1/oauth/tokens"
DENTRO = "http://polaris:8181/api/catalog"   # Polaris visto desde los contenedores


class ErrorMotor(Exception):
    """El motor rechazó la sentencia. El mensaje es el del motor."""


class Motor(Protocol):
    nombre: str

    def ejecutar(self, sql: str, como: str = "cargador") -> list[list]: ...
    def cerrar(self) -> None: ...


class DuckDB:
    nombre = "DuckDB"

    def __init__(self, identidades: dict[str, Identidad]) -> None:
        self._id = identidades
        self._con: dict[str, duckdb.DuckDBPyConnection] = {}

    def conexion(self, como: str) -> duckdb.DuckDBPyConnection:
        if como not in self._con:
            i = self._id[como]
            con = duckdb.connect()
            con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg; SET TimeZone='UTC'")
            con.execute(f"CREATE SECRET polaris (TYPE iceberg, CLIENT_ID '{i.cliente}', CLIENT_SECRET '{i.secreto}', "
                        f"OAUTH2_SERVER_URI '{TOKENS}', OAUTH2_SCOPE 'PRINCIPAL_ROLE:ALL')")
            con.execute(f"ATTACH '{config.CATALOGO}' AS {config.CATALOGO} "
                        f"(TYPE iceberg, SECRET polaris, ENDPOINT '{config.POLARIS}/api/catalog')")
            self._con[como] = con
        return self._con[como]

    def ejecutar(self, sql: str, como: str = "cargador") -> list[list]:
        try:
            return [list(f) for f in self.conexion(como).execute(sql).fetchall()]
        except duckdb.Error as e:
            raise ErrorMotor(str(e)) from e

    def cerrar(self) -> None:
        for con in self._con.values():
            con.close()
        self._con = {}


def con_causa(falla: dict | None) -> str:
    """El mensaje de Trino con sus causas: solo, dice "Failed to load table" y esconde que faltaba el permiso."""
    mensajes = []
    while falla:
        mensajes.append(falla.get("message") or falla.get("type") or "")
        falla = falla.get("cause")
    return " · causa: ".join(mensajes)


class Trino:
    """Un catálogo de Trino por identidad: con una credencial de servicio, el catálogo es la identidad."""
    nombre = "Trino"

    def __init__(self, identidades: dict[str, Identidad]) -> None:
        self._con = trino.dbapi.connect(host="localhost", port=config.TRINO_PUERTO, user="lab")
        existentes = {f[0] for f in self._correr("SHOW CATALOGS")}
        for i in identidades.values():
            if f"{config.CATALOGO}_{i.nombre}" in existentes:
                self._correr(f"DROP CATALOG {config.CATALOGO}_{i.nombre}")
            opciones = {
                "iceberg.catalog.type": "rest", "iceberg.rest-catalog.uri": DENTRO,
                "iceberg.rest-catalog.warehouse": config.CATALOGO,
                "iceberg.rest-catalog.security": "OAUTH2",
                "iceberg.rest-catalog.oauth2.credential": f"{i.cliente}:{i.secreto}",
                "iceberg.rest-catalog.oauth2.scope": "PRINCIPAL_ROLE:ALL",
                "iceberg.rest-catalog.oauth2.server-uri": f"{DENTRO}/v1/oauth/tokens",
                "iceberg.rest-catalog.vended-credentials-enabled": "true",
                "fs.native-s3.enabled": "true", "s3.region": "us-east-1",
                "s3.endpoint": config.S3, "s3.path-style-access": "true",
            }
            lista = ", ".join(f"\"{k}\" = '{v}'" for k, v in opciones.items())
            self._correr(f"CREATE CATALOG {config.CATALOGO}_{i.nombre} USING iceberg WITH ({lista})")

    def _correr(self, sql: str) -> list[list]:
        cur = self._con.cursor()
        try:
            cur.execute(sql)
            return [list(f) for f in cur.fetchall()]
        except trino.exceptions.TrinoQueryError as e:
            raise ErrorMotor(con_causa(e.failure_info)) from e
        except trino.exceptions.Error as e:
            raise ErrorMotor(str(e)) from e

    def ejecutar(self, sql: str, como: str = "cargador") -> list[list]:
        return self._correr(sql.replace(f"{config.CATALOGO}.", f"{config.CATALOGO}_{como}."))

    def cerrar(self) -> None:
        self._con.close()


class Spark:
    nombre = "Spark"
    MARCA = "@@lab@@"

    def __init__(self, identidades: dict[str, Identidad]) -> None:
        jars = ",".join(f"/lab/jars/{r.rsplit('/', 1)[1]}" for r in config.JARS_SPARK)
        self._p = subprocess.Popen(
            [*servicios.COMPOSE, "exec", "-T", "-e", f"PYSPARK_SUBMIT_ARGS=--driver-memory 1g --jars {jars} pyspark-shell",
             "-e", "PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.9-src.zip", "spark",
             "python3", "/lab/spark_sesion.py"],   # spark-submit no le pasa la entrada estándar al programa
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        catalogos = {f"{config.CATALOGO}_{i.nombre}": {
            "type": "rest", "uri": DENTRO, "warehouse": config.CATALOGO,
            "credential": f"{i.cliente}:{i.secreto}", "scope": "PRINCIPAL_ROLE:ALL",
            "oauth2-server-uri": f"{DENTRO}/v1/oauth/tokens", "cache-enabled": "false",
            "header.X-Iceberg-Access-Delegation": "vended-credentials",
            "client.region": "us-east-1"} for i in identidades.values()}
        self.version = self._hablar(catalogos)["listo"]

    def _hablar(self, mensaje: dict) -> dict:
        self._p.stdin.write(json.dumps(mensaje) + "\n")
        self._p.stdin.flush()
        for linea in self._p.stdout:
            if linea.startswith(self.MARCA):
                return json.loads(linea[len(self.MARCA):])
        raise RuntimeError("La sesión de Spark se cerró. Mira la memoria de Docker: necesita 2 GB para Spark")

    def ejecutar(self, sql: str, como: str = "cargador") -> list[list]:
        r = self._hablar({"sql": sql.replace(f"{config.CATALOGO}.", f"{config.CATALOGO}_{como}.")})
        if "error" in r:
            raise ErrorMotor(r["error"])
        return r["filas"]

    def cerrar(self) -> None:
        self._p.stdin.close()
        self._p.wait(timeout=60)


def abrir(identidades: dict[str, Identidad]) -> list[Motor]:
    return [DuckDB(identidades), Trino(identidades), Spark(identidades)]
