"""Mide una columna con un tamaño de lote: inserta, lee, mantiene y vuelve a leer."""
from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path

from . import almacen, datos
from .config import Parametros
from .formatos import DuckLake, Iceberg, cerrando

ULTIMA_HORA = 60   # minutos


def consultas(tabla: str, inserts: int) -> dict[str, str]:
    """Las tres preguntas de siempre sobre una tabla que se llena sola: total, los más vistos y lo último."""
    desde = max(inserts - ULTIMA_HORA, 0)
    return {
        "total": f"SELECT proyecto, count(*), sum(vistas) FROM {tabla} GROUP BY 1 ORDER BY 1",
        "mas_vistas": f"SELECT pagina, sum(vistas) v FROM {tabla} GROUP BY 1 ORDER BY v DESC, pagina LIMIT 10",
        "ultima_hora": (f"SELECT count(*), sum(vistas), max(id) FROM {tabla} "
                        f"WHERE momento >= TIMESTAMP '{datos.INICIO}' + INTERVAL {desde} MINUTE"),
    }


def _insertar(columna: Iceberg | DuckLake, corrida: str, parquet: Path, lote: int, inserts: int) -> list[float]:
    """Un insert, una transacción confirmada. Devuelve cuánto tardó cada uno."""
    with cerrando(columna.conectar(corrida)) as con:
        datos.cargar_en_memoria(con, parquet)
        tiempos, tabla = [], columna.nombre_tabla(corrida)
        for i in range(inserts):
            sql = datos.sql_lote(tabla, i, lote)
            inicio = time.perf_counter()
            con.execute(sql)
            tiempos.append(time.perf_counter() - inicio)
    return tiempos


def _leer(columna: Iceberg | DuckLake, corrida: str, p: Parametros) -> tuple[dict, dict]:
    """Cada repetición abre DuckDB de nuevo, para que ninguna lea de la caché de la anterior.

    Abrir y conectar no se cuenta. Después se repite todo con una sola conexión, ya con la caché llena.
    """
    sqls = consultas(columna.nombre_tabla(corrida), p.inserts)
    frio, tibio, respuestas = {q: [] for q in sqls}, {q: [] for q in sqls}, {}

    def correr(con, q: str) -> float:
        inicio = time.perf_counter()
        filas = con.execute(sqls[q]).fetchall()
        tardo = time.perf_counter() - inicio
        filas = [list(f) for f in filas]
        if respuestas.setdefault(q, filas) != filas:
            raise RuntimeError(f"{columna.nombre}: la consulta {q} respondió distinto al repetirla")
        return tardo

    for _ in range(p.repeticiones):
        for q in sqls:
            with cerrando(columna.conectar(corrida)) as con:
                frio[q].append(correr(con, q))
    with cerrando(columna.conectar(corrida)) as con:
        for q in sqls:
            correr(con, q)
            tibio[q] = [correr(con, q) for _ in range(p.repeticiones)]
    return {"frio": frio, "tibio": tibio}, respuestas


def _tamano(columna: Iceberg | DuckLake, s3, corrida: str) -> dict:
    conteo = almacen.contar(almacen.listar(s3, columna.prefijo(corrida)))
    return {**asdict(conteo), "archivos": conteo.archivos, "bytes_catalogo": columna.bytes_catalogo(corrida),
            "filas_en_catalogo": columna.filas_en_catalogo(corrida)}


def medir(columna: Iceberg | DuckLake, s3, parquet: Path, lote: int, ronda: int, p: Parametros) -> dict:
    corrida = f"l{lote}_r{ronda}"
    columna.crear(corrida, datos.COLUMNAS)
    tiempos = _insertar(columna, corrida, parquet, lote, p.inserts)
    tamano_antes = _tamano(columna, s3, corrida)
    lectura_antes, respuestas_antes = _leer(columna, corrida, p)
    mantenimiento = columna.mantener(s3, corrida)
    tamano_despues = _tamano(columna, s3, corrida)
    lectura_despues, respuestas_despues = _leer(columna, corrida, p)
    if respuestas_antes != respuestas_despues:
        raise RuntimeError(f"{columna.nombre}, lote {lote}: responde distinto después del mantenimiento")
    return {"columna": columna.id, "lote": lote, "ronda": ronda, "inserts_s": tiempos, "antes": tamano_antes,
            "despues": tamano_despues, "lectura_antes": lectura_antes, "lectura_despues": lectura_despues,
            "mantenimiento": mantenimiento, "respuestas": respuestas_antes}


def respuestas_esperadas(parquet: Path, lote: int, p: Parametros) -> dict:
    """Lo que tienen que responder las cuatro columnas, calculado directo sobre las filas de origen."""
    import duckdb
    with cerrando(duckdb.connect()) as con:
        tabla = (f"(SELECT id, TIMESTAMP '{datos.INICIO}' + to_minutes(id // {lote}) AS momento, proyecto, pagina, vistas "
                 f"FROM '{parquet}' WHERE id < {lote * p.inserts})")
        return {q: [list(f) for f in con.execute(sql).fetchall()] for q, sql in consultas(tabla, p.inserts).items()}
