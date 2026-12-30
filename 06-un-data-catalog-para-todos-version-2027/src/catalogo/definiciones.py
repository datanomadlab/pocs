"""Escribe y borra en el catálogo las descripciones de definiciones.toml, y las lee desde Polaris."""
from __future__ import annotations

import tomllib

import httpx

from . import config, polaris
from .motores import Motor
from .operaciones import comentar_columna_sql, comentar_sql


def leer_archivo() -> dict:
    return tomllib.loads(config.DEFINICIONES.read_text(encoding="utf-8"))


def aplicar(motor: Motor, poner: bool) -> int:
    """Pone (o quita) todas las descripciones con el SQL del motor. Devuelve cuántas son."""
    d = leer_archivo()
    n = 0
    for tabla, texto in d["tablas"].items():
        t = f"{config.CATALOGO}.{config.VENTAS}.{tabla}"
        motor.ejecutar(comentar_sql(motor, t, texto if poner else None))
        n += 1
        for columna, detalle in d["columnas"].get(tabla, {}).items():
            motor.ejecutar(comentar_columna_sql(motor, t, columna, detalle if poner else None))
            n += 1
    return n


def de_la_tabla(http: httpx.Client, espacio: str, tabla: str) -> dict:
    """Descripción y columnas de una tabla según Polaris: lo mismo que recibe cualquier motor."""
    return _leer(tabla, polaris.cargar_tabla(http, espacio, tabla)["metadata"])


def _leer(tabla: str, m: dict) -> dict:
    esquema = next(s for s in m["schemas"] if s["schema-id"] == m["current-schema-id"])
    return {"tabla": tabla, "descripcion": m.get("properties", {}).get("comment") or "",
            "columnas": [{"nombre": c["name"], "tipo": c["type"], "descripcion": c.get("doc") or ""}
                         for c in esquema["fields"]]}


def _esta(tabla: str, visto: dict, puestas: bool) -> bool:
    """¿La tabla tiene su descripción y las de sus columnas (o ninguna)?"""
    d = leer_archivo()
    esperado = (d["tablas"][tabla], d["columnas"].get(tabla, {})) if puestas else ("", {})
    return (visto["descripcion"], {c["nombre"]: c["descripcion"] for c in visto["columnas"] if c["descripcion"]}) == esperado


def completa(tabla: str, metadata: dict) -> bool:
    return _esta(tabla, _leer(tabla, metadata), puestas=True)


def comprobar(http: httpx.Client, puestas: bool) -> None:
    """Falla si el catálogo no está como la vuelta necesita: medir con el catálogo equivocado no sirve."""
    for tabla in leer_archivo()["tablas"]:
        visto = de_la_tabla(http, config.VENTAS, tabla)
        if not _esta(tabla, visto, puestas):
            raise RuntimeError(f"El catálogo no tiene lo esperado en {tabla}: {visto['descripcion'][:80]!r}")
