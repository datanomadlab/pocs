"""Prueba 1: las mismas ocho operaciones en cada motor. Los datos los comprueban los otros dos motores;
las descripciones, Polaris.

Cada operación termina en una de cuatro clases:
- ok          funcionó, y todos ven el resultado esperado.
- no_soporta  el motor la rechazó con un error. Molesta, pero nadie lee un dato equivocado.
- no_lee      funcionó, pero otro motor da error al leer el resultado. Tampoco engaña a nadie.
- distinto    no dio error y alguien lee algo distinto. Es la única que rompe la confianza.
"""
from __future__ import annotations

import time

from . import config
from .motores import ErrorMotor, Motor

OPERACIONES = ("crear", "insertar", "leer", "actualizar", "borrar", "agregar columna",
               "escribir descripción", "leer descripción")
DESCRIPCION = "Ventas de prueba, sin impuesto"
DESCRIPCION_COLUMNA = "Monto en dólares"
FILAS = [[1, "Chile", 10.5], [2, "Perú", 20.0], [3, "México", 30.25], [4, "Chile", 40.0]]
VALORES = ", ".join(f"({i}, '{p}', {m})" for i, p, m in FILAS)


def tabla(motor: Motor) -> str:
    return f"{config.CATALOGO}.{config.PRUEBA}.hecha_por_{motor.nombre.lower()}"


def crear_sql(motor: Motor, t: str | None = None) -> str:
    texto = "STRING" if motor.nombre == "Spark" else "VARCHAR"
    return f"CREATE TABLE {t or tabla(motor)} (id INTEGER, pais {texto}, monto DOUBLE)"


def agregar_sql(motor: Motor) -> str:
    return f"ALTER TABLE {tabla(motor)} ADD COLUMN unidades INTEGER"


def comentar_sql(motor: Motor, t: str, texto: str | None) -> str:
    """Cada motor con su sintaxis. DuckDB no tiene COMMENT ON TABLE para Iceberg, pero sí esta otra."""
    if motor.nombre == "DuckDB":
        return f"ALTER TABLE {t} SET ('comment' = '{texto or ''}')"
    return f"COMMENT ON TABLE {t} IS " + ("NULL" if texto is None else f"'{texto}'")


def comentar_columna_sql(motor: Motor, t: str, columna: str, texto: str | None) -> str:
    if motor.nombre == "Spark":
        return f"ALTER TABLE {t} ALTER COLUMN {columna} COMMENT '{texto or ''}'"
    return f"COMMENT ON COLUMN {t}.{columna} IS " + ("NULL" if texto is None else f"'{texto}'")


def leer_descripcion(motor: Motor, t: str) -> str:
    """La descripción de la tabla tal como la muestra el SQL de cada motor. Vacía si no la muestra."""
    if motor.nombre == "DuckDB":
        return dict(motor.ejecutar(f"SELECT key, value FROM iceberg_table_properties({t})")).get("comment", "")
    if motor.nombre == "Trino":
        return motor.ejecutar(f"SHOW CREATE TABLE {t}")[0][0]
    return " ".join(str(c) for f in motor.ejecutar(f"DESCRIBE TABLE EXTENDED {t}") for c in f)


def estado(motor: Motor, t: str) -> list[list]:
    filas = motor.ejecutar(f"SELECT id, pais, monto FROM {t} ORDER BY id")
    return [[int(i), str(p), float(m)] for i, p, m in filas]


def columna_nueva(motor: Motor, t: str) -> list[list]:
    return motor.ejecutar(f"SELECT unidades FROM {t} ORDER BY id")


def _comprobar(testigos: list[Motor], t: str, esperado: list[list], con_columna: bool = False) -> tuple[str, str]:
    """La clase y, si no es ok, quién leyó qué."""
    fallas, distintos = [], []
    for m in testigos:
        try:
            visto = estado(m, t)
            nueva = columna_nueva(m, t) if con_columna else []
        except ErrorMotor as e:
            fallas.append(f"{m.nombre} no pudo leerla: {str(e)[:200]}")
            continue
        if visto != esperado or (con_columna and nueva != [[None]] * len(esperado)):
            distintos.append(f"{m.nombre} leyó {visto} {nueva or ''}".strip())
    clase = "distinto" if distintos else "no_lee" if fallas else "ok"
    return clase, "; ".join(distintos + fallas)


def _hacer(motor: Motor, nombre: str, sentencias: list[str], comprobar) -> dict:
    inicio = time.monotonic()
    try:
        for s in sentencias:
            motor.ejecutar(s)
    except ErrorMotor as e:
        return {"motor": motor.nombre, "operacion": nombre, "clase": "no_soporta", "detalle": str(e)[:400]}
    segundos = time.monotonic() - inicio
    clase, detalle = comprobar()
    return {"motor": motor.nombre, "operacion": nombre, "clase": clase, "detalle": detalle,
            "segundos": round(segundos, 3)}


def probar_motor(motor: Motor, otros: list[Motor], ajena: str) -> list[dict]:
    """Las ocho operaciones de un motor menos leer la descripción. `ajena` es una tabla que hizo otro motor.

    Una operación que falla no arrastra a las siguientes: otro motor deja la tabla como debía quedar
    (crear, insertar) y las demás se comparan contra lo que de verdad hay en ella.
    """
    t = tabla(motor)
    todos = [motor, *otros]
    ayuda = otros[0]
    salida = []

    def paso(nombre: str, sentencias: list[str], esperado: list[list], con_columna: bool = False) -> str:
        r = _hacer(motor, nombre, sentencias, lambda: _comprobar(todos, t, esperado, con_columna))
        salida.append(r)
        return r["clase"]

    if paso("crear", [crear_sql(motor)], []) == "no_soporta":
        ayuda.ejecutar(crear_sql(ayuda, t))
    if paso("insertar", [f"INSERT INTO {t} VALUES {VALORES}"], FILAS) == "no_soporta":
        ayuda.ejecutar(f"INSERT INTO {t} VALUES {VALORES}")
    salida.append(_hacer(motor, "leer", [], lambda: _comprobar([motor], ajena, FILAS)))
    actual = estado(ayuda, t)
    paso("actualizar", [f"UPDATE {t} SET monto = 99.0 WHERE id = 2"],
         [[i, p, 99.0] if i == 2 else [i, p, m] for i, p, m in actual])
    actual = estado(ayuda, t)
    paso("borrar", [f"DELETE FROM {t} WHERE pais = 'México'"], [f for f in actual if f[1] != "México"])
    paso("agregar columna", [agregar_sql(motor)], estado(ayuda, t), con_columna=True)
    salida.append(_hacer(motor, "escribir descripción",
                         [comentar_sql(motor, t, DESCRIPCION), comentar_columna_sql(motor, t, "monto", DESCRIPCION_COLUMNA)],
                         lambda: ("ok", "")))
    return salida


def probar(motores: list[Motor], descripcion_en_catalogo) -> list[dict]:
    """`descripcion_en_catalogo(tabla)` devuelve lo que guarda Polaris, sin pasar por ningún motor."""
    # Una tabla por motor, para que "leer" siempre sea sobre lo que escribió otro.
    for m in motores:
        nombre = f"{tabla(m)}_ajena"
        m.ejecutar(crear_sql(m, nombre))
        m.ejecutar(f"INSERT INTO {nombre} VALUES {VALORES}")
    salida = []
    for n, m in enumerate(motores):
        otro = motores[(n + 1) % len(motores)]
        r = probar_motor(m, [x for x in motores if x is not m], f"{tabla(otro)}_ajena")
        escrita = r[-1]
        if escrita["clase"] == "ok" and descripcion_en_catalogo(tabla(m)) != (DESCRIPCION, DESCRIPCION_COLUMNA):
            r[-1] = {**escrita, "clase": "distinto", "detalle": "el catálogo no guardó lo que se escribió"}
        salida += r
    escribieron = [x["motor"] for x in salida if x["operacion"] == "escribir descripción" and x["clase"] == "ok"]
    for m in motores:   # cada motor lee la que escribió otro
        salida.append(_leer_descripcion(m, next((tabla(x) for x in motores
                                                 if x is not m and x.nombre in escribieron), None)))
    return salida


def _leer_descripcion(motor: Motor, t: str | None) -> dict:
    base = {"motor": motor.nombre, "operacion": "leer descripción"}
    if t is None:
        return {**base, "clase": "no_soporta", "detalle": "ningún otro motor pudo escribir una descripción"}
    try:
        visto = leer_descripcion(motor, t)
    except ErrorMotor as e:
        return {**base, "clase": "no_soporta", "detalle": str(e)[:400]}
    if DESCRIPCION in visto:
        return {**base, "clase": "ok", "detalle": ""}
    return {**base, "clase": "no_soporta", "detalle": "el SQL del motor no muestra la descripción"}
