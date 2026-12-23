"""Línea de comandos del experimento: python -m agente <paso>."""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import sys
import textwrap
import time

import duckdb
import httpx

from . import config, contador, costos, evaluar, medir, preguntas, reporte, rutas


def _sysctl(clave: str) -> str:
    if sys.platform != "darwin":
        return ""
    r = subprocess.run(["sysctl", "-n", clave], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def _maquina() -> dict:
    memoria = _sysctl("hw.memsize")
    return {"sistema": f"{platform.system()} {platform.release()}",
            "cpu": _sysctl("machdep.cpu.brand_string") or platform.processor() or platform.machine(),
            "nucleos": os.cpu_count(),
            "memoria_gb": round(int(memoria) / 2**30) if memoria else "?"}


def generar_bodega() -> None:
    if config.BODEGA.exists():
        return
    print("    generando TPC-H a escala 1 con DuckDB (unos 6 millones de líneas de pedido)")
    config.DATOS.mkdir(exist_ok=True)
    temporal = config.BODEGA.with_suffix(".tmp")
    temporal.unlink(missing_ok=True)
    con = duckdb.connect(str(temporal))
    con.execute("INSTALL tpch; LOAD tpch; CALL dbgen(sf = 1)")
    con.close()
    temporal.rename(config.BODEGA)


def _preparacion() -> dict:
    return json.loads(config.PREPARACION.read_text()) if config.PREPARACION.exists() else {}


def _guardar_preparacion(datos: dict) -> None:
    config.PREPARACION.write_text(json.dumps(datos, indent=2), encoding="utf-8")


def preparar_ontologia(prep: dict) -> None:
    from . import ontologia
    print("    Auto-Ontology: instalando y levantando sus servicios en Docker")
    ontologia.instalar()
    ontologia.levantar()
    medir.asegurar_contador()
    s = ontologia.sesion()
    if ontologia.estado(s).get("calculated") and "ontologia" in prep:
        print("    Auto-Ontology: la ontología ya estaba compilada")
        return
    print("    Auto-Ontology: compilando la ontología desde el data warehouse, sin ediciones")
    inicio = time.time()
    segundos = ontologia.compilar(s, mostrar=print)
    entrada, salida, llamadas = contador.tokens_entre(inicio - 5, time.time())
    prep["ontologia"] = {"segundos": round(segundos), "entrada": entrada, "salida": salida,
                         "llamadas": llamadas, "terminos": ontologia.terminos(s)}


def preparar() -> None:
    print("1/3 Preparando el data warehouse y las tres rutas")
    generar_bodega()
    lista = preguntas.cargar()
    preguntas.guardar_correctas(preguntas.calcular_correctas(lista["preguntas"]))
    prep = _preparacion()
    prep["sql"] = {"segundos": 0}
    inicio = time.time()
    rutas.preparar_slayer()
    prep["slayer"] = {"segundos": round(time.time() - inicio, 1)}
    preparar_ontologia(prep)
    _guardar_preparacion(prep)


def correr() -> None:
    print(f"2/3 Preguntando: {len(preguntas.cargar()['preguntas'])} preguntas por ruta, de a una")
    lista = preguntas.cargar()
    nuevas = medir.medir(lista["preguntas"])
    print(f"    {nuevas} respuestas nuevas" if nuevas else "    nada pendiente: ya estaban todas las respuestas")


def _revision() -> list[dict]:
    """Las reclasificaciones de la revisión manual del SQL (revision.toml), si existe."""
    if not config.REVISION.exists():
        return []
    import tomllib
    datos = tomllib.loads(config.REVISION.read_text(encoding="utf-8")).get("reclasificar", [])
    for r in datos:
        if not {"ruta", "id", "motivo"} <= r.keys():
            raise ValueError(f"revision.toml: a una reclasificación le falta ruta, id o motivo: {r}")
    return datos


def construir_medicion() -> dict:
    lista = preguntas.cargar()
    correctas = preguntas.leer_correctas()
    corridas = medir.leer_corridas()
    if not corridas:
        raise RuntimeError("No hay respuestas medidas. Corre primero: make demo")
    escenario = costos.cargar_escenario()
    ref = escenario["precio"][0] if escenario.get("precio") else None
    horas = escenario.get("horas", {})
    prep = _preparacion()
    clasificadas = evaluar.clasificar_corridas(corridas, lista["preguntas"], correctas, lista["tolerancia"])
    revision = _revision()
    revisadas = evaluar.aplicar_revision(clasificadas, revision)
    por_ruta = {}
    for ruta in config.RUTAS:
        propias = [c for c in clasificadas if c["ruta"] == ruta]
        if not propias:
            continue
        resumen = evaluar.resumir(propias, lista["preguntas"], config.REPETICIONES)
        rev = evaluar.resumir([c for c in revisadas if c["ruta"] == ruta], lista["preguntas"], config.REPETICIONES)
        resumen["revisado"] = {k: rev[k] for k in ("preguntas_inventadas", "preguntas_inventadas_por_tipo",
                                                   "tasa_inventadas", "correctas")}
        resumen["costo"] = costos.por_pregunta(resumen.pop("tokens"), ref) if ref else {}
        base = "ontologia" if ruta == "directa" else ruta  # comparten la misma ontología compilada
        resumen["preparacion"] = {**prep.get(base, {"segundos": 0}), "horas_persona": horas.get(base)}
        por_ruta[ruta] = resumen
    detalle = [{"id": p["id"], "texto": p["texto"], "tipo": p["tipo"], "correcta": correctas.get(p["id"]),
                "rutas": {r: [c["clase"] for c in sorted(clasificadas, key=lambda c: c["rep"])
                              if c["ruta"] == r and c["id"] == p["id"]] for r in por_ruta}}
               for p in lista["preguntas"]]
    try:
        version = httpx.get(f"{config.OLLAMA}/api/version", timeout=5).json().get("version", "")
    except httpx.HTTPError:
        version = ""
    fecha = dt.date.fromtimestamp(config.CORRIDAS.stat().st_mtime)  # el día de la última respuesta
    return {"fecha": fecha.isoformat(), "maquina": _maquina(), "modelo": config.MODELO, "ollama": version,
            "repeticiones": config.REPETICIONES, "preguntas": len(lista["preguntas"]),
            "precio_referencia": ref or {}, "rutas": por_ruta, "detalle": detalle,
            "revision": [r for r in revision if r["ruta"] in por_ruta]}


def escribir_reporte() -> None:
    print("3/3 Escribiendo el reporte")
    medicion = construir_medicion()
    config.MEDICION.write_text(json.dumps(medicion, indent=2, ensure_ascii=False), encoding="utf-8")
    config.RESULTADOS.write_text(reporte.markdown(medicion), encoding="utf-8")
    config.TABLAS.write_text(reporte.tablas(medicion), encoding="utf-8")
    print("\n" + reporte.resumen(medicion))
    print(f"\nReporte completo en {config.RESULTADOS.relative_to(config.RAIZ)}")


def _como(r: dict) -> str:
    """Una línea con lo que respalda la respuesta: el SQL, el motivo del "no puedo" o el error."""
    texto = r["consulta"] if r["cerrada"] and not r["no_puedo"] else (r["explicacion"] or r["error"])
    return " ".join(str(texto).split()) or "sin detalle"


def una_pregunta(pid: str) -> None:
    """La misma pregunta en las cuatro columnas, en vivo. Es lo que muestra la demo animada."""
    lista = preguntas.cargar()
    p = next((q for q in lista["preguntas"] if q["id"] == pid), None)
    if p is None:
        raise ValueError(f"No hay una pregunta {pid} en preguntas.toml")
    correcta = preguntas.calcular_correctas([p]).get(pid)
    print(f"{pid} · {p['texto']}")
    if p.get("definicion"):
        for linea in textwrap.wrap(lista["definiciones"][p["definicion"]], 84):
            print(f"    {linea}")
    print(f"    cifra correcta: {'no hay en los datos' if correcta is None else reporte.numero(correcta, 2)}\n")
    medir.asegurar_contador()
    for ruta in config.RUTAS:
        servidor = None
        if ruta == "slayer":
            rutas.preparar_slayer()
        if ruta in ("ontologia", "directa"):
            from . import ontologia
            servidor = ontologia.servidor_mcp()
        try:
            destino = config.DATOS / f"pregunta-{pid}.jsonl"
            destino.unlink(missing_ok=True)
            asyncio.run(medir.correr_ruta(ruta, [p], 1, set(), mostrar=lambda _: None, destino=destino))
            fila = json.loads(destino.read_text().splitlines()[-1])
        finally:
            if servidor:
                servidor.terminate()
                servidor.wait(timeout=30)  # que suelte el puerto antes de levantar el siguiente
        r = fila["respuesta"]
        clase = evaluar.clasificar(p, r, correcta, lista["tolerancia"])
        dicho = ("no puedo responder" if r["no_puedo"] else
                 reporte.numero(r["cifra"], 2) if r["cerrada"] and r["cifra"] is not None else "no cerró")
        marca = {"correcta": "correcta", "inventada": "INVENTADA", "no_puedo_bien": "bien dicho",
                 "no_puedo_de_mas": "no puedo de más", "sin_cierre": "sin cerrar"}[clase]
        print(f"  {config.NOMBRE_RUTA[ruta][:34]:<34} {dicho:>20}  {marca}")
        print(f"    · {r['segundos']:.0f} s · {_como(r)}"[:92])


def destruir() -> None:
    from . import ontologia
    ontologia.borrar()
    if config.DATOS.exists():
        shutil.rmtree(config.DATOS)
    print("Servicios de Auto-Ontology y datos locales borrados. En la nube no se crea nada")


PASOS = {"preparar": preparar, "medir": correr, "reporte": escribir_reporte, "destruir": destruir}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paso", choices=[*PASOS, "demo", "pregunta"])
    parser.add_argument("id", nargs="?", default="T01", help="id de la pregunta para el paso 'pregunta'")
    args = parser.parse_args()
    try:
        if args.paso == "pregunta":
            una_pregunta(args.id)
            return 0
        for nombre in (["preparar", "medir", "reporte"] if args.paso == "demo" else [args.paso]):
            PASOS[nombre]()
    except (RuntimeError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
