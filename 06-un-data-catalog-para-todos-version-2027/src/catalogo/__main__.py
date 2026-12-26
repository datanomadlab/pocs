"""Línea de comandos del experimento: python -m catalogo <paso>."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import sys

import boto3
import duckdb

from . import (agente, config, datos, definiciones, evaluar, motores, operacion, operaciones, permisos, polaris,
               preguntas, reporte, servicios, vueltas)
from .formato import entero, es

VERSIONES = {"Polaris": "1.9.1", "Trino": "484", "DuckDB": duckdb.__version__, "Iceberg": config.ICEBERG,
             "SeaweedFS": "4.59", "Postgres": "18.7"}


def _cpu() -> str:
    if sys.platform == "darwin":
        r = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return platform.processor() or platform.machine()


def _guardar(**cambios) -> dict:
    """Suma resultados a la medición guardada, sin tocar los que ya están."""
    m = json.loads(config.MEDICION.read_text(encoding="utf-8")) if config.MEDICION.exists() else {}
    m = {**m, **cambios}
    config.MEDICION.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    return m


def _descripcion_guardada(tabla: str) -> tuple[str, str]:
    _, espacio, nombre = tabla.split(".")
    d = definiciones.de_la_tabla(polaris.como("cargador"), espacio, nombre)
    return d["descripcion"], next(c["descripcion"] for c in d["columnas"] if c["nombre"] == "monto")


def preparar() -> None:
    print("1/5 Levantando el catálogo, el bucket y los motores")
    config.DATOS.mkdir(exist_ok=True)
    servicios.bajar_jars()
    if config.IDENTIDADES_JSON.exists():
        raise RuntimeError("Ya hay un experimento armado. Parte de cero con: make destroy")
    servicios.levantar("s3", "postgres", "polaris", "trino", "spark")
    boto3.client("s3", endpoint_url=config.S3, region_name="us-east-1", aws_access_key_id=config.LLAVE[0],
                 aws_secret_access_key=config.LLAVE[1]).create_bucket(Bucket=config.BUCKET)
    raiz = polaris.sesion(*config.RAIZ_CREDENCIAL)
    polaris.crear_catalogo(raiz)
    ids = [polaris.crear_identidad(raiz, n) for n in polaris.PERMISOS]
    polaris.guardar(ids)
    print("    Tres identidades en Polaris: " + ", ".join(i.nombre for i in ids))
    datos.generar()
    duck = motores.DuckDB({i.nombre: i for i in ids})
    filas = datos.cargar(duck)
    duck.cerrar()
    print(f"    {entero(sum(filas.values()))} filas en {len(filas)} tablas Iceberg")
    leidas = preguntas.cargar()["preguntas"]
    preguntas.guardar_correctas(preguntas.calcular_correctas(leidas))
    _guardar(fecha=dt.date.today().isoformat(), escala=config.ESCALA, filas=sum(filas.values()), tablas=len(filas),
             maquina={"sistema": f"{platform.system()} {platform.release()}", "cpu": _cpu(), "nucleos": os.cpu_count()})


def catalogo() -> None:
    """Motores, permisos, caída y salida: todo lo que no necesita el modelo."""
    ids = polaris.identidades()
    ms = motores.abrir(ids)
    try:
        spark = next(m for m in ms if m.nombre == "Spark")
        trino = next(m for m in ms if m.nombre == "Trino")
        print("2/5 Ocho operaciones en DuckDB, Trino y Spark")
        ops = operaciones.probar(ms, _descripcion_guardada)
        for m in ms:
            suyas = [o for o in ops if o["motor"] == m.nombre]
            print(f"    {m.nombre:<8}{sum(o['clase'] == 'ok' for o in suyas)} de {len(suyas)}")
        print("3/5 Tres identidades intentan lo que les toca y lo que no")
        per = permisos.probar(ms, ids)
        c = permisos.contar(per)
        print(f"    {c['fugas_motores']} de {c['prohibidos_motores']} intentos prohibidos pasaron por los motores")
        print(f"    {c['ajenos_abiertos']} de {entero(c['ajenos'])} archivos ajenos abiertos directo en el bucket")
        print("4/5 El catálogo se cae, vuelve y las tablas se mudan a otro")
        memoria = servicios.memoria_mb("polaris", "postgres")   # antes de reiniciarlo: recién encendido usa menos
        abrir = operacion.tiempo_de_abrir(ids["agente"])
        caida = operacion.caida(ms)
        print(f"    Volvió en {es(str(caida['segundos_en_volver']))} s con "
              f"{caida['tablas_despues']} de {caida['tablas_antes']} tablas")
        definiciones.aplicar(trino, poner=True)
        mudanza = operacion.salida()
        definiciones.aplicar(trino, poner=False)
        _guardar(operaciones=ops, permisos=per, segundos_abrir=abrir, caida=caida, memoria_mb=memoria, salida=mudanza,
                 versiones={**VERSIONES, "Spark": spark.version})
    finally:
        for m in ms:
            m.cerrar()
    # Trino y Spark ya no hacen falta: esa memoria queda para el modelo.
    servicios.compose("--profile", "salida", "stop", "spark", "otro-catalogo")


def sin_clave() -> None:
    """La misma caída con Polaris como viene, que firma los accesos con una clave nueva en cada arranque."""
    print("    La misma caída, sin fijar la clave con que Polaris firma los accesos")
    servicios.compose("-f", str(config.SIN_CLAVE_FIJA), "up", "-d", "polaris")
    servicios.compose("stop", "trino")   # que parta sin accesos de antes: si no, falla ya antes de la caída
    servicios.levantar("polaris", "spark", "trino", solo_esperar=True)
    ms = motores.abrir(polaris.identidades())
    try:
        caida = operacion.caida(ms)
    finally:
        for m in ms:
            m.cerrar()
        servicios.compose("stop", "trino")
        servicios.levantar("polaris", "trino")   # vuelve a la clave fija de compose.yaml
        servicios.compose("stop", "spark")
    vuelven = [n for n, s in caida["motores_vuelven"].items() if s is not None]
    print(f"    Volvieron a leer solos: {', '.join(vuelven) or 'ninguno'}")
    _guardar(caida_sin_clave=caida)


def _mostrar(vuelta: str, n: int, total: int, p: dict, r: agente.Respuesta) -> None:
    cifra = "no puedo" if r.no_puedo else (es(f"{r.cifra:,.2f}") if r.cifra is not None else "sin cerrar")
    print(f"    {vueltas.NOMBRE[vuelta]:<17}{n:>3}/{total}  {p['id']}  {r.segundos:>4.0f} s  {cifra}", flush=True)


def preguntar() -> None:
    q = preguntas.cargar()
    total = len(q["preguntas"]) * config.REPETICIONES
    print(f"5/5 El mismo agente responde {total} veces sin definiciones y {total} con ellas")
    vueltas.revisar_modelo()
    trino = motores.Trino(polaris.identidades())
    lector = polaris.como("cargador")
    for vuelta in vueltas.VUELTAS:
        definiciones.aplicar(trino, poner=vuelta == "con")
        definiciones.comprobar(lector, puestas=vuelta == "con")
        vueltas.correr(vuelta, q["preguntas"], _mostrar)
    clasificadas = evaluar.clasificar_corridas(vueltas.leer_corridas(), preguntas.leer_correctas(), q["tolerancia"])
    _guardar(vueltas={v: [c for c in clasificadas if c["vuelta"] == v] for v in vueltas.VUELTAS},
             modelo=config.MODELO, repeticiones=config.REPETICIONES)


def escribir_reporte() -> None:
    if not config.MEDICION.exists():
        raise RuntimeError("No hay medición. Corre primero: make demo")
    m = json.loads(config.MEDICION.read_text(encoding="utf-8"))
    faltan = [k for k in ("operaciones", "permisos", "caida", "caida_sin_clave", "salida", "vueltas") if k not in m]
    if faltan:
        raise RuntimeError(f"La medición está incompleta (falta {', '.join(faltan)}). Corre: make demo")
    m = {**m, "correctas": preguntas.leer_correctas()}
    config.RESPUESTAS.write_text(reporte.respuestas(m), encoding="utf-8")
    config.RESULTADOS.write_text(reporte.markdown(m), encoding="utf-8")
    config.TABLAS.write_text(reporte.tablas(m), encoding="utf-8")
    print("\n" + reporte.resumen(m))
    print(f"\nReporte completo en {config.RESULTADOS.relative_to(config.RAIZ)}")


def destruir() -> None:
    servicios.borrar()
    if config.DATOS.exists():
        shutil.rmtree(config.DATOS)
    print("Contenedores, tablas y datos locales borrados")


PASOS = {"preparar": preparar, "catalogo": catalogo, "sin-clave": sin_clave, "preguntar": preguntar, "reporte": escribir_reporte,
         "destruir": destruir}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paso", choices=[*PASOS, "demo"])
    paso = parser.parse_args().paso
    try:
        for nombre in (["preparar", "catalogo", "sin-clave", "preguntar", "reporte"] if paso == "demo" else [paso]):
            PASOS[nombre]()
    except (RuntimeError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
