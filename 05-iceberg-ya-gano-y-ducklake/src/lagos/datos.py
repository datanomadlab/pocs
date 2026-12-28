"""Descarga una hora de vistas de Wikipedia y deja listas las filas que se van a insertar."""
from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from pathlib import Path

import duckdb

from . import config

COLUMNAS = "id BIGINT, momento TIMESTAMP, proyecto VARCHAR, pagina VARCHAR, vistas INTEGER"
INICIO = "2024-01-01 05:00:00"      # la hora del archivo, en UTC


def sha256(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def descargar(destino: Path | None = None) -> Path:
    """Baja el archivo una sola vez y comprueba que sea exactamente el que se midió."""
    destino = destino or config.DATOS / "pageviews.gz"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        parcial = destino.with_suffix(".parcial")
        pedido = urllib.request.Request(config.FUENTE, headers={"User-Agent": "experimento-lagos/0.1"})
        try:
            with urllib.request.urlopen(pedido, timeout=60) as r, parcial.open("wb") as f:
                while trozo := r.read(1 << 20):
                    f.write(trozo)
        except (urllib.error.URLError, TimeoutError) as e:
            raise RuntimeError(f"no se pudo bajar {config.FUENTE}: {e}") from e
        parcial.rename(destino)
    if sha256(destino) != config.FUENTE_SHA256:
        raise RuntimeError(f"{destino.name} no es el archivo que se midió (cambió el sha256). Bórralo y vuelve a intentar")
    return destino


def preparar(origen: Path, destino: Path, filas: int) -> int:
    """Deja `filas` filas numeradas en Parquet, en un orden fijo que mezcla escritorio y móvil."""
    con = duckdb.connect()
    proyectos = ", ".join(f"'{p}'" for p in config.PROYECTOS)
    con.execute(f"""
        COPY (
            SELECT row_number() OVER (ORDER BY md5(proyecto || ' ' || pagina)) - 1 AS id, proyecto, pagina, vistas
            FROM read_csv('{origen}', delim=' ', header=false, quote='', escape='', auto_detect=false,
                          columns={{'proyecto': 'VARCHAR', 'pagina': 'VARCHAR', 'vistas': 'INTEGER', 'bytes': 'BIGINT'}})
            WHERE proyecto IN ({proyectos})
            ORDER BY id LIMIT {filas}
        ) TO '{destino}' (FORMAT parquet)""")
    hay = con.execute(f"SELECT count(*) FROM '{destino}'").fetchone()[0]
    if hay < filas:
        raise ValueError(f"el archivo trae {hay} filas y hacen falta {filas}: baja INSERTS o LOTES")
    return hay


def cargar_en_memoria(con: duckdb.DuckDBPyConnection, parquet: Path) -> None:
    con.execute(f"CREATE TABLE memory.main.filas AS FROM '{parquet}' ORDER BY id")


def sql_lote(tabla: str, i: int, lote: int) -> str:
    """El insert número i: `lote` filas nuevas, con la hora del minuto i. Es igual en las cuatro columnas."""
    return (f"INSERT INTO {tabla} SELECT id, TIMESTAMP '{INICIO}' + INTERVAL {i} MINUTE, proyecto, pagina, vistas "
            f"FROM memory.main.filas WHERE id >= {i * lote} AND id < {(i + 1) * lote}")
