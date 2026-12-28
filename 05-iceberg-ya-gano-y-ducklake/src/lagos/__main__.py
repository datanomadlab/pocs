"""Línea de comandos del experimento: python -m lagos <paso>."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict

import duckdb

from . import almacen, config, datos, formatos, medir, reporte, servicios
from .formato import entero

FILAS = config.DATOS / "filas.parquet"
MINUTOS, CADA = 60, 10   # lo que muestra `make vivo`
CALENTAMIENTO = 5   # inserts que no se cuentan: el primero de cada servicio paga su arranque


def _cpu() -> str:
    if sys.platform == "darwin":
        r = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return platform.processor() or platform.machine()


def _versiones() -> dict[str, str]:
    """Las de Docker salen de compose.yaml, que es donde están fijadas."""
    texto = (config.RAIZ / "compose.yaml").read_text(encoding="utf-8")
    imagenes = dict(re.findall(r"image: \S*?([\w-]+):(\S+)", texto))
    ext = formatos.instalar_extensiones()
    return {"DuckDB": duckdb.__version__, "extensión ducklake": ext["ducklake"], "extensión iceberg": ext["iceberg"],
            "PostgreSQL": imagenes["postgres"], "SeaweedFS": imagenes["seaweedfs"],
            "iceberg-rest-fixture": imagenes["iceberg-rest-fixture"], "Docker": servicios.version_docker()}


def preparar() -> None:
    p = config.parametros()
    print("1/4 Descargando una hora de vistas de Wikipedia (37 MB, una sola vez)")
    filas = datos.preparar(datos.descargar(), FILAS, p.inserts * max(p.lotes))
    print(f"    {entero(filas)} filas listas")


def levantar(paso: str = "") -> None:
    print(f"{paso}Levantando S3, el catálogo de Iceberg y Postgres en Docker")
    formatos.instalar_extensiones()
    servicios.levantar()


def _calentar(s3, p: config.Parametros) -> None:
    corto = config.Parametros(CALENTAMIENTO, p.lotes, 1, 1)
    for columna in formatos.COLUMNAS:
        medir.medir(columna, s3, FILAS, 1, 0, corto)


def _rotar(ronda: int) -> list:
    """El orden de las columnas cambia en cada ronda, para que ninguna quede siempre primera o última."""
    n = (ronda - 1) % len(formatos.COLUMNAS)
    return [*formatos.COLUMNAS[n:], *formatos.COLUMNAS[:n]]


def medir_todo() -> None:
    p, s3, celdas = config.parametros(), almacen.cliente(), []
    print(f"3/4 Midiendo: {entero(p.inserts)} inserts en cada columna, {p.rondas} rondas")
    _calentar(s3, p)
    for ronda in range(1, p.rondas + 1):
        for lote in p.lotes:
            esperadas = medir.respuestas_esperadas(FILAS, lote, p)
            for columna in _rotar(ronda):
                inicio = time.perf_counter()
                celda = medir.medir(columna, s3, FILAS, lote, ronda, p)
                if celda["respuestas"] != esperadas:
                    raise RuntimeError(f"{columna.nombre}, lotes de {lote}: no responde lo mismo que las filas de origen")
                celdas.append(celda)
                print(f"    ronda {ronda}, lotes de {lote:<3} {columna.nombre:<22} "
                      f"{entero(celda['antes']['archivos']):>6} archivos  ({time.perf_counter() - inicio:.0f} s)")
    medicion = {
        "fecha": dt.date.today().isoformat(), "parametros": {**asdict(p), "lotes": list(p.lotes)},
        "maquina": {"sistema": f"{platform.system()} {platform.release()}", "cpu": _cpu(), "nucleos": os.cpu_count()},
        "versiones": _versiones(), "celdas": celdas}
    config.MEDICION.write_text(json.dumps(medicion, ensure_ascii=False), encoding="utf-8")


def escribir_reporte() -> None:
    if not config.MEDICION.exists():
        raise RuntimeError("No hay medición. Corre primero: make demo")
    medicion = json.loads(config.MEDICION.read_text(encoding="utf-8"))
    config.RESULTADOS.write_text(reporte.markdown(medicion), encoding="utf-8")
    config.TABLAS.write_text(reporte.tablas(medicion), encoding="utf-8")
    print("\n" + reporte.resumen(medicion))
    print(f"\nReporte completo en {config.RESULTADOS.relative_to(config.RAIZ)}")


def demo() -> None:
    preparar()
    levantar("2/4 ")
    try:
        medir_todo()
    finally:
        servicios.bajar()
    print("4/4 Escribiendo el reporte")
    escribir_reporte()


def lado_a_lado() -> None:
    """Una hora de inserts de una fila en Iceberg y en DuckLake, contando los archivos mientras se llenan. No mide tiempos."""
    datos.preparar(datos.descargar(), FILAS, MINUTOS)
    levantar()
    s3, pares = almacen.cliente(), formatos.COLUMNAS[:2]
    print(f"\n  {'minuto':<10}{'Iceberg':>16}{'DuckLake':>16}")
    try:
        conexiones = {}
        for columna in pares:
            columna.crear("vivo", datos.COLUMNAS)
            conexiones[columna.id] = columna.conectar("vivo")
            datos.cargar_en_memoria(conexiones[columna.id], FILAS)
        for i in range(MINUTOS):
            for columna in pares:
                conexiones[columna.id].execute(datos.sql_lote(columna.nombre_tabla("vivo"), i, 1))
            if (i + 1) % CADA == 0:
                cuantos = [len(almacen.listar(s3, columna.prefijo("vivo"))) for columna in pares]
                print(f"  {i + 1:<10}" + "".join(f"{entero(n) + ' archivos':>16}" for n in cuantos))
        filas = [conexiones[c.id].execute(f"SELECT count(*) FROM {c.nombre_tabla('vivo')}").fetchone()[0] for c in pares]
        print(f"\n  {'filas':<10}" + "".join(f"{entero(n):>16}" for n in filas))
    finally:
        servicios.bajar()


def destruir() -> None:
    servicios.bajar()
    if config.DATOS.exists():
        shutil.rmtree(config.DATOS)
    print("Servicios, volúmenes y data/ borrados. Nada quedó corriendo.")


PASOS = {"demo": demo, "vivo": lado_a_lado, "reporte": escribir_reporte, "destruir": destruir}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paso", choices=PASOS)
    try:
        PASOS[parser.parse_args().paso]()
    except (RuntimeError, ValueError, OSError, duckdb.Error) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
