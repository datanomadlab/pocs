"""El almacenamiento S3 que comparten las cuatro columnas: crear el bucket, listar, contar y borrar."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import boto3
from botocore.config import Config

from . import config

POR_BORRADO = 1000   # máximo de objetos por llamada en S3


@dataclass(frozen=True)
class Conteo:
    datos: int
    metadatos: int
    bytes_datos: int
    bytes_metadatos: int

    @property
    def archivos(self) -> int:
        return self.datos + self.metadatos


def cliente():
    return boto3.client("s3", endpoint_url=f"http://127.0.0.1:{config.puerto('S3')}", region_name=config.REGION,
                        aws_access_key_id=config.CLAVE, aws_secret_access_key=config.SECRETO,
                        config=Config(s3={"addressing_style": "path"}))


def crear_bucket(s3) -> None:
    if config.BUCKET not in {b["Name"] for b in s3.list_buckets()["Buckets"]}:
        s3.create_bucket(Bucket=config.BUCKET)


def listar(s3, prefijo: str) -> dict[str, int]:
    """Cada objeto bajo el prefijo, con su tamaño."""
    paginas = s3.get_paginator("list_objects_v2").paginate(Bucket=config.BUCKET, Prefix=prefijo)
    return {o["Key"]: o["Size"] for p in paginas for o in p.get("Contents", [])}


def contar(objetos: dict[str, int]) -> Conteo:
    """Parquet son datos; el resto (json, avro) son metadatos."""
    datos = {k: n for k, n in objetos.items() if k.endswith(".parquet")}
    return Conteo(len(datos), len(objetos) - len(datos), sum(datos.values()), sum(objetos.values()) - sum(datos.values()))


def borrar(s3, claves: Iterable[str]) -> int:
    pendientes = sorted(claves)
    for i in range(0, len(pendientes), POR_BORRADO):
        r = s3.delete_objects(Bucket=config.BUCKET,
                              Delete={"Objects": [{"Key": k} for k in pendientes[i:i + POR_BORRADO]], "Quiet": True})
        if r.get("Errors"):
            raise RuntimeError(f"S3 no pudo borrar {len(r['Errors'])} archivos: {r['Errors'][0]}")
    return len(pendientes)


def clave(uri: str) -> str:
    """s3://lago/a/b -> a/b"""
    return uri.removeprefix(f"s3://{config.BUCKET}/")
