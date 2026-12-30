"""Tres demostraciones cortas sobre el catálogo ya armado. No tocan la medición guardada."""
from __future__ import annotations

import asyncio
import sys

from openai import OpenAI

from . import agente, config, definiciones, evaluar, motores, operaciones, permisos, polaris, preguntas, servicios, vueltas
from .formato import entero, es


def tabla() -> None:
    """Spark crea una tabla con su descripción; Trino la cambia; DuckDB la lee."""
    servicios.levantar("spark", "trino")
    t = f"{config.CATALOGO}.{config.PRUEBA}.en_vivo"
    ms = motores.abrir(polaris.identidades())
    duck, trino, spark = ms
    try:
        spark.ejecutar(f"DROP TABLE IF EXISTS {t}")
        spark.ejecutar(f"CREATE TABLE {t} (id INTEGER, pais STRING, monto DOUBLE)")
        spark.ejecutar(f"INSERT INTO {t} VALUES {operaciones.VALORES}")
        spark.ejecutar(operaciones.comentar_sql(spark, t, operaciones.DESCRIPCION))
        print("  Spark    crea la tabla, 4 filas y su descripción")
        trino.ejecutar(f"UPDATE {t} SET monto = 99 WHERE id = 2")
        print("  Trino    cambia el monto de Perú a 99")
        for fila in operaciones.estado(duck, t):
            print("  DuckDB   lee  " + "  ".join(es(str(c)) for c in fila))
        d = definiciones.de_la_tabla(polaris.como("cargador"), config.PRUEBA, "en_vivo")
        print(f"  Catálogo «{d['descripcion']}»")
    finally:
        for m in ms:
            m.cerrar()


def sueldos() -> None:
    """El agente intenta leer los sueldos por SQL y directo al bucket; la llave compartida, también."""
    yo = polaris.identidades()["agente"]
    duck = motores.DuckDB({"agente": yo})
    ventas = duck.ejecutar(f"SELECT count(*) FROM {config.CATALOGO}.{config.VENTAS}.orders", como="agente")[0][0]
    print(f"  Agente, ventas por SQL           lee {entero(ventas)} pedidos")
    try:
        duck.ejecutar(f"SELECT max(sueldo_usd) FROM {config.CATALOGO}.{config.PRIVADO}.sueldos", como="agente")
        print("  Agente, sueldos por SQL          LOS LEE")
    except motores.ErrorMotor as e:
        if not permisos.es_rechazo(str(e)):
            raise RuntimeError(str(e)) from e
        print("  Agente, sueldos por SQL          prohibido (403)")
    b = permisos.directo_al_bucket(yo)
    print(f"  Agente, directo a los archivos   abre {b['privados_abiertos']} de {b['privados']} privados")
    print(f"  Llave compartida del bucket      abre {b['llave_compartida_privados']} de {b['privados']} privados")


async def _una(texto: str) -> agente.Respuesta:
    modelo = OpenAI(base_url=f"{config.OLLAMA}/v1", api_key="ollama", timeout=config.TIEMPO_MAX_PREGUNTA)
    async with vueltas.conectar() as cliente:
        herramientas = [agente.herramienta_openai(t) for t in (await cliente.list_tools()).tools]
        return await agente.preguntar(texto, cliente, modelo, herramientas)


def pregunta(ident: str) -> None:
    """Una pregunta, primero con el catálogo sin descripciones y después con ellas."""
    q = preguntas.cargar()
    p = next((x for x in q["preguntas"] if x["id"] == ident), None)
    if p is None:
        raise ValueError(f"No existe la pregunta {ident}. Están en preguntas.toml")
    vueltas.revisar_modelo()
    servicios.levantar("trino")
    trino = motores.Trino(polaris.identidades())
    correcta = preguntas.leer_correctas().get(ident)
    print(f"  {p['texto']}")
    print("  Correcta          " + ("no puedo" if correcta is None else es(f"{correcta:,.2f}")))
    for vuelta in vueltas.VUELTAS:
        definiciones.aplicar(trino, poner=vuelta == "con")
        r = asyncio.run(_una(p["texto"]))
        clase = evaluar.clasificar(p["tipo"], r.como_dict(), correcta, q["tolerancia"])
        cifra = "no puedo" if r.no_puedo else (es(f"{r.cifra:,.2f}") if r.cifra is not None else "sin cerrar")
        print(f"  {vueltas.NOMBRE[vuelta]:<18}{cifra:<24}{clase.replace('_', ' ')}", flush=True)


def main() -> int:
    try:
        if sys.argv[1] == "pregunta":
            pregunta(sys.argv[2])
        else:
            {"tabla": tabla, "sueldos": sueldos}[sys.argv[1]]()
    except (RuntimeError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
