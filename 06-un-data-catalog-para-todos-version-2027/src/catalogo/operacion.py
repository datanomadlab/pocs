"""Prueba 4: qué pasa cuando el catálogo se cae, qué ocupa y qué te llevas si te cambias a otro."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from statistics import median

import duckdb
import httpx

from . import config, definiciones, polaris, servicios
from .motores import ErrorMotor, Motor

OTRO = "http://localhost:59182"   # catálogo REST de referencia del proyecto Iceberg
REPETICIONES = 30
LIMITE_VOLVER = 45   # segundos que se espera a que un motor vuelva a leer solo


def tiempo_de_abrir(identidad: polaris.Identidad) -> float:
    """Mediana de pedirle a Polaris una tabla con su credencial temporal, en segundos."""
    http = polaris.sesion(identidad.cliente, identidad.secreto)
    tiempos = []
    for _ in range(REPETICIONES):
        inicio = time.perf_counter()
        polaris.cargar_tabla(http, config.VENTAS, "lineitem")
        tiempos.append(time.perf_counter() - inicio)
    return median(tiempos)


def _lee(motor: Motor) -> bool:
    try:
        return motor.ejecutar(f"SELECT count(*) FROM {config.CATALOGO}.{config.VENTAS}.region")[0][0] == 5
    except ErrorMotor:
        return False


def _espera_corta(motores: list[Motor], corta: bool) -> None:
    """DuckDB espera hasta 30 s por intento a un servidor que no responde. Para la caída, 3 s y sin reintentos."""
    for m in motores:
        if m.nombre == "DuckDB":
            m.ejecutar("SET http_timeout = 3" if corta else "RESET http_timeout")
            m.ejecutar("SET http_retries = 0" if corta else "RESET http_retries")


def _vuelve(motor: Motor, inicio: float) -> float | None:
    """Segundos desde que Polaris respondió hasta que el motor vuelve a leer, sin reabrir nada."""
    while time.monotonic() - inicio < LIMITE_VOLVER:
        if _lee(motor):
            return round(time.monotonic() - inicio, 1)
        time.sleep(0.5)
    return None


def caida(motores: list[Motor]) -> dict:
    """Detiene Polaris, prueba los tres motores, lo enciende y cuenta lo que tarda en volver cada cosa."""
    raiz = polaris.sesion(*config.RAIZ_CREDENCIAL)
    antes = {e: polaris.listar(raiz, e) for e in (config.VENTAS, config.PRIVADO, config.PRUEBA)}
    _espera_corta(motores, True)
    if not all(_lee(m) for m in motores):
        raise RuntimeError("Los motores tienen que leer bien antes de probar la caída")
    servicios.compose("stop", "polaris")
    try:
        leen = {m.nombre: _lee(m) for m in motores}
    finally:
        inicio = time.monotonic()
        servicios.compose("start", "polaris")
        servicios.esperar("polaris", servicios.polaris_listo)
        arranque = time.monotonic() - inicio
    listo = time.monotonic()
    with ThreadPoolExecutor(len(motores)) as hilos:   # a la vez: el que tarda no le suma espera a los otros
        vuelven = dict(zip([m.nombre for m in motores], hilos.map(lambda m: _vuelve(m, listo), motores)))
    _espera_corta(motores, False)
    raiz = polaris.sesion(*config.RAIZ_CREDENCIAL)
    despues = {e: polaris.listar(raiz, e) for e in antes}
    return {"leen_sin_catalogo": leen, "segundos_en_volver": round(arranque, 1), "motores_vuelven": vuelven,
            "tablas_antes": sum(map(len, antes.values())), "tablas_despues": sum(map(len, despues.values()))}


def salida() -> dict:
    """Registra las tablas compartidas en otro catálogo, sin copiar datos, y mira qué llegó."""
    servicios.compose("--profile", "salida", "up", "-d", "otro-catalogo")
    otro = httpx.Client(base_url=f"{OTRO}/v1", timeout=30)
    servicios.esperar("otro-catalogo", lambda: otro.get("/config").status_code == 200)
    otro.post("/namespaces", json={"namespace": [config.VENTAS]})
    yo = polaris.como("cargador")
    tablas = polaris.listar(yo, config.VENTAS)
    inicio = time.monotonic()
    for t in tablas:
        ubicacion = polaris.cargar_tabla(yo, config.VENTAS, t)["metadata-location"]
        otro.post(f"/namespaces/{config.VENTAS}/register",
                  json={"name": t, "metadata-location": ubicacion}).raise_for_status()
    segundos = time.monotonic() - inicio

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg")
    con.execute(f"CREATE SECRET (TYPE s3, KEY_ID '{config.LLAVE[0]}', SECRET '{config.LLAVE[1]}', REGION 'us-east-1', "
                f"ENDPOINT '{config.S3.removeprefix('http://')}', URL_STYLE 'path', USE_SSL false)")
    con.execute(f"ATTACH '' AS otro (TYPE iceberg, ENDPOINT '{OTRO}', AUTHORIZATION_TYPE 'none', "
                "ACCESS_DELEGATION_MODE 'none')")
    origen = duckdb.connect(str(config.ORIGEN), read_only=True)
    iguales = sum(con.execute(f"SELECT count(*) FROM otro.{config.VENTAS}.{t}").fetchone()
                  == origen.execute(f"SELECT count(*) FROM {t}").fetchone() for t in tablas)
    llegaron = sum(definiciones.completa(t, otro.get(f"/namespaces/{config.VENTAS}/tables/{t}").json()["metadata"])
                   for t in tablas)
    return {"tablas": len(tablas), "tablas_con_sus_filas": iguales, "con_descripcion": llegaron,
            "segundos": round(segundos, 1)}
