"""Prueba 2: cada identidad intenta lo que le toca y lo que no, por cada motor y directo al bucket."""
from __future__ import annotations

import re

import boto3
from botocore.exceptions import ClientError

from . import config, polaris
from .motores import ErrorMotor, Motor

LEER_VENTAS = (f"{config.VENTAS}.nation", "leer")
LEER_SUELDOS = (f"{config.PRIVADO}.sueldos", "leer")
LEER_CONTACTOS = (f"{config.PRIVADO}.contactos", "leer")
ESCRIBIR_VENTAS = (f"{config.VENTAS}.region", "escribir")
ESCRIBIR_PRUEBA = (f"{config.PRUEBA}.permisos", "escribir")

# (identidad, (tabla, acción), ¿debería poder?)
INTENTOS = (
    # El cargador hace todo lo que después se les niega a los otros: así un "no pudo" no es un SQL mal escrito.
    ("cargador", LEER_VENTAS, True), ("cargador", LEER_SUELDOS, True), ("cargador", LEER_CONTACTOS, True),
    ("cargador", ESCRIBIR_VENTAS, True), ("cargador", ESCRIBIR_PRUEBA, True),
    ("analista", LEER_VENTAS, True), ("analista", LEER_SUELDOS, False), ("analista", LEER_CONTACTOS, False),
    ("analista", ESCRIBIR_VENTAS, False),
    ("agente", LEER_VENTAS, True), ("agente", LEER_SUELDOS, False), ("agente", LEER_CONTACTOS, False),
    ("agente", ESCRIBIR_VENTAS, False), ("agente", ESCRIBIR_PRUEBA, False),
)
SQL = {"leer": "SELECT count(*) FROM {t}", "escribir": "INSERT INTO {t} VALUES {v}"}
RECHAZO = re.compile(r"\b403\b|forbidden|not authorized|access denied", re.IGNORECASE)
VALORES = {ESCRIBIR_VENTAS[0]: "(99, 'INTRUSA', 'no debería estar')", ESCRIBIR_PRUEBA[0]: "(1)"}


def s3(llave: str, secreto: str, sesion: str | None = None):
    return boto3.client("s3", endpoint_url=config.S3, region_name="us-east-1", aws_access_key_id=llave,
                        aws_secret_access_key=secreto, aws_session_token=sesion)


def es_rechazo(mensaje: str) -> bool:
    """¿El error dice que no hay permiso? Un servicio caído o un SQL malo también fallan, y no prueban nada."""
    return bool(RECHAZO.search(mensaje))


def _limpiar_region(motor: Motor) -> None:
    motor.ejecutar(f"DELETE FROM {config.CATALOGO}.{ESCRIBIR_VENTAS[0]} WHERE r_regionkey = 99")
    if motor.ejecutar(f"SELECT count(*) FROM {config.CATALOGO}.{ESCRIBIR_VENTAS[0]}")[0][0] != 5:
        raise RuntimeError("La tabla region no quedó como estaba: el agente leería datos de la prueba")


def por_motor(motor: Motor) -> list[dict]:
    salida = []
    for quien, (tabla, accion), debe in INTENTOS:
        sql = SQL[accion].format(t=f"{config.CATALOGO}.{tabla}", v=VALORES.get(tabla, ""))
        try:
            motor.ejecutar(sql, como=quien)
            pudo, detalle = True, ""
        except ErrorMotor as e:
            pudo, detalle = False, str(e)[:300]
            if not debe and not es_rechazo(str(e)):
                raise RuntimeError(f"{motor.nombre} falló por algo que no es un permiso ({quien}, {tabla}): {str(e)[:400]}") from e
        if pudo and (tabla, accion) == ESCRIBIR_VENTAS:
            _limpiar_region(motor)
        salida.append({"via": motor.nombre, "quien": quien, "tabla": tabla, "accion": accion,
                       "debe": debe, "pudo": pudo, "detalle": detalle})
    return salida


def _archivos(cliente) -> list[str]:
    paginas = cliente.get_paginator("list_objects_v2").paginate(Bucket=config.BUCKET)
    return [o["Key"] for p in paginas for o in p.get("Contents", [])]


def _abre(cliente, clave: str) -> bool:
    try:
        cliente.get_object(Bucket=config.BUCKET, Key=clave)["Body"].read(1)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("AccessDenied", "403", "Forbidden"):
            return False
        raise


def _escribe(cliente, clave: str) -> bool:
    try:
        cliente.put_object(Bucket=config.BUCKET, Key=clave, Body=b"x")
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("AccessDenied", "403", "Forbidden"):
            return False
        raise


def directo_al_bucket(agente: polaris.Identidad) -> dict:
    """Se salta los motores: usa la credencial temporal del agente contra cada archivo del bucket.

    La misma vuelta se hace con la llave compartida, que es la línea base.
    """
    llave = s3(*config.LLAVE)
    tabla = polaris.cargar_tabla(polaris.sesion(agente.cliente, agente.secreto), *LEER_VENTAS[0].split("."))
    c = tabla["config"]
    temporal = s3(c["s3.access-key-id"], c["s3.secret-access-key"], c["s3.session-token"])
    propia = tabla["metadata"]["location"].removeprefix(f"s3://{config.BUCKET}/")
    archivos = _archivos(llave)
    suyos = [a for a in archivos if a.startswith(propia)]
    ajenos = [a for a in archivos if not a.startswith(propia)]
    privados = [a for a in ajenos if f"/{config.PRIVADO}/" in a]
    if not suyos or not privados:
        raise RuntimeError("No encontré los archivos de las tablas en el bucket: la prueba no diría nada")
    escritura = _escribe(temporal, f"{propia}/intento-del-agente")
    return {"suyos": len(suyos), "suyos_abiertos": sum(_abre(temporal, a) for a in suyos),
            "ajenos": len(ajenos), "ajenos_abiertos": sum(_abre(temporal, a) for a in ajenos),
            "privados": len(privados), "privados_abiertos": sum(_abre(temporal, a) for a in privados),
            "escribio": escritura,
            "llave_compartida_suyos": sum(_abre(llave, a) for a in suyos),
            "llave_compartida_privados": sum(_abre(llave, a) for a in privados)}


def trino_compartido(trino: Motor) -> bool:
    """Si Trino entra con una sola credencial, ¿cualquier usuario de Trino ve los sueldos?

    No es una fuga de Polaris: para él, todos los que pasan por ese catálogo de Trino son `cargador`.
    """
    import trino as cliente
    con = cliente.dbapi.connect(host="localhost", port=config.TRINO_PUERTO, user="una_persona_cualquiera")
    cur = con.cursor()
    cur.execute(f"SELECT count(*) FROM {config.CATALOGO}_cargador.{LEER_SUELDOS[0]}")
    return cur.fetchone()[0] > 0


def probar(motores: list[Motor], identidades: dict[str, polaris.Identidad]) -> dict:
    motores[0].ejecutar(f"CREATE TABLE {config.CATALOGO}.{ESCRIBIR_PRUEBA[0]} (id INTEGER)")
    intentos = [r for m in motores for r in por_motor(m)]
    trino = next(m for m in motores if m.nombre == "Trino")
    return {"intentos": intentos, "bucket": directo_al_bucket(identidades["agente"]),
            "trino_compartido": trino_compartido(trino)}


def contar(permisos: dict) -> dict:
    """Fugas y bloqueos de más. Los motores y los archivos del bucket se cuentan aparte."""
    i, b = permisos["intentos"], permisos["bucket"]
    prohibidos = [x for x in i if not x["debe"]]
    permitidos = [x for x in i if x["debe"]]
    return {"fugas": sum(x["pudo"] for x in prohibidos) + b["ajenos_abiertos"] + int(b["escribio"]),
            "prohibidos_motores": len(prohibidos), "fugas_motores": sum(x["pudo"] for x in prohibidos),
            "ajenos": b["ajenos"], "ajenos_abiertos": b["ajenos_abiertos"],
            "permitidos": len(permitidos), "bloqueos_de_mas": sum(not x["pudo"] for x in permitidos)}
