"""Las cuatro columnas que se comparan. Cada una sabe crear su tabla, conectarse, hacer su mantenimiento y medirse.

Todas usan DuckDB como motor y el mismo almacenamiento. Cambia quién lleva la cuenta de los archivos y quién confirma
cada insert: en Iceberg, archivos de metadatos que escribe el servidor del catálogo REST; en DuckLake, Postgres.
"""
from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass

import duckdb

from . import almacen, config

POSTGRES = "host=127.0.0.1 port={puerto} user=postgres password={secreto} dbname={base}"


def _duckdb() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={"threads": config.HILOS, "memory_limit": config.MEMORIA})
    for extension in ("httpfs", "iceberg", "ducklake", "postgres"):
        con.execute(f"LOAD {extension}")
    con.execute(f"""CREATE SECRET (TYPE s3, KEY_ID '{config.CLAVE}', SECRET '{config.SECRETO}', REGION '{config.REGION}',
                    ENDPOINT '127.0.0.1:{config.puerto("S3")}', URL_STYLE 'path', USE_SSL false)""")
    return con


def instalar_extensiones() -> dict[str, str]:
    """Las baja una vez y devuelve la versión de cada una."""
    con = duckdb.connect()
    for extension in ("httpfs", "iceberg", "ducklake", "postgres"):
        con.execute(f"INSTALL {extension}")
        con.execute(f"LOAD {extension}")
    return dict(con.execute("""SELECT extension_name, extension_version FROM duckdb_extensions()
                               WHERE extension_name IN ('iceberg', 'ducklake') ORDER BY 1""").fetchall())


def _cronometro(fases: dict[str, float], nombre: str, hacer: Callable[[], object]) -> None:
    inicio = time.perf_counter()
    hacer()
    fases[nombre] = time.perf_counter() - inicio


@dataclass(frozen=True)
class Iceberg:
    id: str = "iceberg"
    nombre: str = "Iceberg"

    def _espacio(self, corrida: str) -> str:
        return f"lab_{corrida}"

    def conectar(self, corrida: str) -> duckdb.DuckDBPyConnection:
        con = _duckdb()
        con.execute(f"ATTACH 'lago' AS lago (TYPE iceberg, URI 'http://127.0.0.1:{config.puerto('CATALOGO')}', "
                    "AUTHORIZATION_TYPE 'none')")
        return con

    def nombre_tabla(self, corrida: str) -> str:
        return f"lago.{self._espacio(corrida)}.vistas"

    def prefijo(self, corrida: str) -> str:
        return f"iceberg/{self._espacio(corrida)}/"

    def crear(self, corrida: str, columnas: str) -> None:
        with cerrando(self.conectar(corrida)) as con:
            con.execute(f"CREATE SCHEMA lago.{self._espacio(corrida)}")
            con.execute(f"CREATE TABLE {self.nombre_tabla(corrida)} ({columnas})")

    def _metadatos_vigentes(self, corrida: str) -> tuple[str, dict]:
        """Le pregunta al catálogo REST cuál es el archivo de metadatos vigente y qué dice."""
        url = f"http://127.0.0.1:{config.puerto('CATALOGO')}/v1/namespaces/{self._espacio(corrida)}/tables/vistas"
        with urllib.request.urlopen(url, timeout=60) as r:
            respuesta = json.load(r)
        return respuesta["metadata-location"], respuesta["metadata"]

    def en_uso(self, con: duckdb.DuckDBPyConnection, corrida: str) -> set[str]:
        """Los archivos que alguna versión vigente de la tabla todavía necesita."""
        actual, metadatos = self._metadatos_vigentes(corrida)
        vivos = {actual, *(m["metadata-file"] for m in metadatos.get("metadata-log", []))}
        for snapshot in metadatos["snapshots"]:
            vivos.add(snapshot["manifest-list"])
            # Un manifiesto que solo anota borrados también está en uso: la versión lo nombra en su lista.
            for manifiesto, archivo, estado in con.execute(
                    f"SELECT manifest_path, file_path, status FROM iceberg_metadata('{actual}', "
                    f"snapshot_from_id => {snapshot['snapshot-id']})").fetchall():
                vivos |= {manifiesto} if estado == "DELETED" else {manifiesto, archivo}
        return {almacen.clave(uri) for uri in vivos}

    def _expirar(self, con: duckdb.DuckDBPyConnection, tabla: str) -> None:
        """Deja solo la versión vigente. La hora va en UTC: con la local de Chile no expira nada, y no avisa."""
        _, quedan = con.execute(f"CALL iceberg_expire_snapshots('{tabla}', older_than => now() AT TIME ZONE 'UTC', "
                                "retain_last => 1)").fetchone()
        if quedan != 1:
            raise RuntimeError(f"después de expirar quedan {quedan} versiones de {tabla} y tenía que quedar 1")

    def _barrer(self, con: duckdb.DuckDBPyConnection, s3, corrida: str) -> None:
        """Borra lo que ninguna versión usa. DuckDB 2.0.1 expira las versiones, pero deja los archivos."""
        vivos = self.en_uso(con, corrida)
        todos = almacen.listar(s3, self.prefijo(corrida))
        if faltan := vivos - todos.keys():
            raise RuntimeError(f"la tabla usa {len(faltan)} archivos que no están en el bucket: no se borra nada")
        almacen.borrar(s3, todos.keys() - vivos)

    def mantener(self, s3, corrida: str) -> dict[str, float]:
        tabla, fases = self.nombre_tabla(corrida), {}
        with cerrando(self.conectar(corrida)) as con:
            _cronometro(fases, "compactar", lambda: con.execute(
                f"CALL iceberg_rewrite_data_files('{tabla}')").fetchall())
            _cronometro(fases, "expirar", lambda: self._expirar(con, tabla))
            _cronometro(fases, "borrar", lambda: self._barrer(con, s3, corrida))
        return fases

    def bytes_catalogo(self, corrida: str) -> int:
        """El catálogo REST guarda solo un puntero por tabla: no se cuenta."""
        return 0

    def filas_en_catalogo(self, corrida: str) -> int:
        return 0


@dataclass(frozen=True)
class DuckLake:
    id: str
    nombre: str
    umbral: int | None   # None = el valor por defecto de DuckLake, 10 filas

    def _base(self, corrida: str) -> str:
        return f"{self.id}_{corrida}"

    def _postgres(self, base: str) -> str:
        return POSTGRES.format(puerto=config.puerto("POSTGRES"), secreto=config.SECRETO, base=base)

    @contextmanager
    def _catalogo(self, base: str):
        """Una conexión directa a Postgres, para crear la base y medirla."""
        con = duckdb.connect()
        try:
            con.execute("LOAD postgres")
            con.execute(f"ATTACH '{self._postgres(base)}' AS pg (TYPE postgres)")
            yield con
        finally:
            con.close()

    def _consultar(self, base: str, sql: str) -> list[tuple]:
        with self._catalogo(base) as con:
            return con.execute("SELECT * FROM postgres_query('pg', ?)", [sql]).fetchall()

    def conectar(self, corrida: str) -> duckdb.DuckDBPyConnection:
        con = _duckdb()
        con.execute(f"ATTACH 'ducklake:postgres:{self._postgres(self._base(corrida))}' AS lago "
                    f"(DATA_PATH 's3://{config.BUCKET}/{self.prefijo(corrida)}')")
        return con

    def nombre_tabla(self, corrida: str) -> str:
        return "lago.main.vistas"

    def prefijo(self, corrida: str) -> str:
        return f"ducklake/{self._base(corrida)}/"

    def crear(self, corrida: str, columnas: str) -> None:
        with self._catalogo("postgres") as con:
            con.execute("CALL postgres_execute('pg', ?, use_transaction => false)", [f"CREATE DATABASE {self._base(corrida)}"])
        with cerrando(self.conectar(corrida)) as con:
            if self.umbral is not None:
                con.execute(f"CALL lago.set_option('data_inlining_row_limit', {self.umbral})")
            con.execute(f"CREATE TABLE {self.nombre_tabla(corrida)} ({columnas})")

    def mantener(self, s3, corrida: str) -> dict[str, float]:
        fases: dict[str, float] = {}
        with cerrando(self.conectar(corrida)) as con:
            _cronometro(fases, "pasar a Parquet", lambda: con.execute(
                "CALL ducklake_flush_inlined_data('lago')").fetchall())
            _cronometro(fases, "compactar", lambda: con.execute(
                "CALL ducklake_merge_adjacent_files('lago')").fetchall())
            _cronometro(fases, "expirar", lambda: con.execute(
                "CALL ducklake_expire_snapshots('lago', older_than => now())").fetchall())
            _cronometro(fases, "borrar", lambda: con.execute(
                "CALL ducklake_cleanup_old_files('lago', cleanup_all => true)").fetchall())
        return fases

    def bytes_catalogo(self, corrida: str) -> int:
        """Lo que ocupan las tablas y los índices de DuckLake en Postgres."""
        return int(self._consultar(self._base(corrida), """SELECT sum(pg_total_relation_size(c.oid))::bigint FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r'""")[0][0])

    def filas_en_catalogo(self, corrida: str) -> int:
        """Filas de la tabla que viven en Postgres y no en Parquet."""
        base = self._base(corrida)
        tablas = [f[0] for f in self._consultar(base, "SELECT tablename::text FROM pg_tables WHERE tablename ~ '^ducklake_inlined_data_[0-9]'")]
        return sum(int(self._consultar(base, f"SELECT count(*) FROM {t} WHERE _ducklake_end_snapshot IS NULL")[0][0]) for t in tablas)


@contextmanager
def cerrando(con: duckdb.DuckDBPyConnection):
    try:
        yield con
    finally:
        con.close()


COLUMNAS: tuple[Iceberg | DuckLake, ...] = (
    Iceberg(),
    DuckLake("ducklake", "DuckLake", None),
    DuckLake("ducklake_1000", "DuckLake, umbral 1.000", 1000),
    DuckLake("ducklake_0", "DuckLake, umbral 0", 0),
)
