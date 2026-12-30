"""Genera TPC-H con DuckDB y lo carga en tablas Iceberg, a través del catálogo."""
from __future__ import annotations

import duckdb

from . import config
from .motores import DuckDB

TABLAS = ("region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem")

# El teléfono y la dirección de cada cliente salen de la tabla que se comparte.
CLIENTES = "SELECT c_custkey, c_name, c_nationkey, c_acctbal, c_mktsegment, c_comment FROM origen.customer"
CONTACTOS = "SELECT c_custkey, c_phone, c_address FROM origen.customer"
# Sueldos inventados con una regla fija: siempre dan lo mismo.
SUELDOS = "SELECT i::INTEGER AS persona, (1200 + (i * 7919) % 6800)::DOUBLE AS sueldo_usd FROM range(1, 201) r(i)"


def generar() -> None:
    """TPC-H en un archivo local. No lo genera de nuevo si ya está."""
    if config.ORIGEN.exists():
        return
    config.DATOS.mkdir(exist_ok=True)
    parcial = config.ORIGEN.with_suffix(".parcial")
    parcial.unlink(missing_ok=True)
    con = duckdb.connect(str(parcial))
    con.execute(f"INSTALL tpch; LOAD tpch; CALL dbgen(sf = {config.ESCALA})")
    con.close()
    parcial.rename(config.ORIGEN)


def consultas() -> dict[str, str]:
    """Tabla de destino -> consulta que la llena."""
    q = {f"{config.VENTAS}.{t}": f"SELECT * FROM origen.{t}" for t in TABLAS}
    return {**q, f"{config.VENTAS}.customer": CLIENTES,
            f"{config.PRIVADO}.contactos": CONTACTOS, f"{config.PRIVADO}.sueldos": SUELDOS}


def cargar(motor: DuckDB) -> dict[str, int]:
    """Crea y llena las diez tablas como `cargador`. Devuelve las filas leídas de vuelta."""
    con = motor.conexion("cargador")
    con.execute(f"ATTACH IF NOT EXISTS '{config.ORIGEN}' AS origen (READ_ONLY)")
    filas = {}
    for destino, consulta in consultas().items():
        tabla = f"{config.CATALOGO}.{destino}"
        con.execute(f"CREATE TABLE {tabla} AS {consulta}")
        esperadas = con.execute(f"SELECT count(*) FROM ({consulta})").fetchone()[0]
        filas[destino] = con.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0]
        if filas[destino] != esperadas:
            raise RuntimeError(f"{destino}: se cargaron {filas[destino]} filas de {esperadas}")
    con.execute("DETACH origen")
    return filas
