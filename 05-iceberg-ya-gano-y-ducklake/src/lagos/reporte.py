"""Escribe docs/resultados.md, docs/tablas.toml y el resumen de la terminal desde la medición guardada.

Las tres salidas leen la misma medición y las mismas tablas, para que la terminal, las imágenes y el
reporte digan siempre lo mismo.
"""
from __future__ import annotations

from . import analisis, config
from .formato import decimal, entero, fecha_larga, mb1, ms, segundos

# El resumen se graba en el GIF de la demo: a este ancho se lee en un post sin hacer zoom.
ANCHO_RESUMEN = 68
INSERTS_DE_UN_DIA = 1440   # uno por minuto
NOMBRES = {"iceberg": "Iceberg", "ducklake": "DuckLake", "ducklake_1000": "DuckLake, umbral 1.000", "ducklake_0": "DuckLake, umbral 0"}
CONDICIONES = {"archivos": "Una décima parte de los archivos, o menos", "inserts": "Inserta al menos igual de rápido",
               "lectura": "Leer sin mantenimiento: p95 hasta el doble", "mantenimiento": "Mantenimiento: menos de la mitad"}


def _lotes(resumen: dict) -> list[int]:
    return sorted({lote for _, lote in resumen})


def _filas(n: int) -> str:
    return "1 fila" if n == 1 else f"{entero(n)} filas"


def _por_lote(resumen: dict, cifra) -> list[list[str]]:
    """Una fila por columna del experimento y una celda por tamaño de lote."""
    return [[nombre, *(cifra(resumen[c, lote]) for lote in _lotes(resumen))] for c, nombre in NOMBRES.items()]


def _tabla(resumen: dict, id_: str, titulo: str, cifra, nota: str) -> dict:
    lotes = _lotes(resumen)
    return {"id": id_, "titulo": titulo, "columnas": ["", *(f"Lotes de {_filas(n)}" for n in lotes)],
            "etiquetas": ["", *("medido" for _ in lotes)], "filas": _por_lote(resumen, cifra), "nota": nota}


def _periodo(medicion: dict) -> str:
    """Solo se habla de un día si se corrieron los inserts de un día."""
    n = medicion["parametros"]["inserts"]
    return "un día de inserts" if n == INSERTS_DE_UN_DIA else f"{entero(n)} inserts"


def armar_tablas(medicion: dict) -> list[dict]:
    r, p = analisis.resumir(medicion["celdas"]), medicion["parametros"]
    donde = (f"Medido el {fecha_larga(medicion['fecha'])} en {medicion['maquina']['cpu']}, todo en local. "
             f"{entero(p['inserts'])} inserts{', los de un día a uno por minuto' if p['inserts'] == INSERTS_DE_UN_DIA else ''}. "
             f"Mediana de {p['rondas']} rondas.")
    return [
        _tabla(r, "archivos", f"Archivos en el almacenamiento después de {_periodo(medicion)}",
               lambda c: entero(round(c["archivos_antes"])),
               f"{donde} Cuenta datos y metadatos. Con 0 archivos, las filas están guardadas en Postgres."),
        _tabla(r, "inserts", "Inserts por segundo (entre paréntesis, el p95 de cada insert)",
               lambda c: f"{decimal(c['inserts_por_s'])} ({ms(c['insert_p95'])})",
               f"{donde} Un solo escritor, un insert tras otro, cada uno confirmado."),
        _tabla(r, "lectura", "Leer antes y después del mantenimiento, p95",
               lambda c: f"{ms(c['lectura_p95_antes'])} / {ms(c['lectura_p95_despues'])}",
               f"{donde} Tres consultas, {p['repeticiones']} veces cada una, con DuckDB recién abierto."),
        _tabla(r, "mantenimiento", f"Mantenimiento de {_periodo(medicion)}",
               lambda c: segundos(c["mantenimiento_s"]),
               f"{donde} Compactar, expirar versiones y borrar archivos viejos; en DuckLake, también pasar a Parquet lo "
               "guardado en Postgres. En Iceberg, el borrado es código de este experimento: DuckDB no lo trae."),
    ]


def _celda_metadatos(c: dict) -> str:
    return f"{mb1(c['bytes_metadatos_antes'])} / {mb1(c['bytes_metadatos_despues'])}"


def _fases(c: dict) -> str:
    return ", ".join(f"{k.removeprefix('fase_')} {segundos(s)}" for k, s in c.items() if k.startswith("fase_"))


def _tablas_del_reporte(medicion: dict) -> list[dict]:
    """Las del post más las que solo van en docs/resultados.md."""
    r = analisis.resumir(medicion["celdas"])
    return [*armar_tablas(medicion),
            _tabla(r, "despues", "Archivos después del mantenimiento", lambda c: entero(round(c["archivos_despues"])),
                   "En Iceberg quedan los últimos 100 archivos de metadatos, que la tabla lleva anotados, y los manifiestos que anotan "
                   "lo reemplazado, que la versión vigente nombra hasta el próximo insert."),
            _tabla(r, "metadatos", "Tamaño de los metadatos, antes y después del mantenimiento", _celda_metadatos,
                   "Archivos de metadatos en el almacenamiento más las tablas de DuckLake en Postgres, incluidas las filas "
                   "guardadas ahí. No cuenta el puntero que guarda el catálogo REST de Iceberg."),
            _tabla(r, "catalogo", "Filas guardadas en Postgres antes del mantenimiento",
                   lambda c: entero(round(c["filas_en_catalogo_antes"])), "Las demás están en Parquet."),
            _tabla(r, "mediana", "Leer, p50 con DuckDB recién abierto, antes y después del mantenimiento",
                   lambda c: f"{ms(c['lectura_p50_antes'])} / {ms(c['lectura_p50_despues'])}", "Las mismas tres consultas."),
            _tabla(r, "tibia", "Leer, p50 con la caché de DuckDB llena, antes y después del mantenimiento",
                   lambda c: f"{ms(c['tibia_p50_antes'])} / {ms(c['tibia_p50_despues'])}",
                   "Las mismas consultas repetidas con una sola conexión abierta."),
            _tabla(r, "insert_en_el_dia", "Insert al empezar y al terminar",
                   lambda c: f"{ms(c['insert_p50_inicio'])} / {ms(c['insert_p50_final'])}",
                   f"p50 de los primeros y de los últimos {analisis.EXTREMO} inserts."),
            _tabla(r, "fases", "Mantenimiento, paso por paso", _fases,
                   "Cada paso es la mediana de las rondas, así que su suma puede no calzar justo con el total.")]


def _markdown_tabla(t: dict) -> list[str]:
    return [f"## {t['titulo']}", "", "| " + " | ".join(t["columnas"]) + " |", "|" + "---|" * len(t["columnas"]),
            *("| " + " | ".join(f) + " |" for f in t["filas"]), "", t["nota"], ""]


def _si(v: bool) -> str:
    return "sí" if v else "no"


def _criterio(medicion: dict) -> list[str]:
    r = analisis.resumir(medicion["celdas"])
    v = analisis.veredicto(r)
    claves = sorted((k for k in v["detalle"] if k[0] != "ducklake_0"), key=lambda k: (k[0] != "ducklake", k[1]))
    out = ["## El criterio, aplicado por el código", "",
           "| Condición | " + " | ".join(f"{NOMBRES[c]}, {_filas(n)}" for c, n in claves) + " |", "|" + "---|" * (len(claves) + 1)]
    out += [f"| {texto} | " + " | ".join(_si(v["detalle"][k][cond]) for k in claves) + " |" for cond, texto in CONDICIONES.items()]
    if v["mantenimiento_iceberg_s"] is None:
        return [*out, "", f"**{v['veredicto']}.**", ""]
    return [*out, "", f"Mantenimiento de Iceberg en los lotes de 1 y 10 filas: {segundos(v['mantenimiento_iceberg_s'])} como máximo "
            f"(el criterio pide al menos {analisis.MANTENIMIENTO_QUE_IMPORTA_S} s para que importe).", "",
            f"**Resultado del criterio: {v['veredicto']}.**", ""]


def markdown(medicion: dict) -> str:
    maq, p, ver = medicion["maquina"], medicion["parametros"], medicion["versiones"]
    out = ["# Resultados", "", "> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.", "",
           f"- **Máquina:** {maq['sistema']}, {maq['cpu']}, {maq['nucleos']} núcleos. DuckDB limitado a {config.HILOS} hilos y "
           f"{config.MEMORIA.replace('GB', ' GB')}; cada servicio de Docker, a 2 núcleos y 2 GB.",
           f"- **Versiones:** {', '.join(f'{k} {v}' for k, v in ver.items())}.",
           f"- **Fecha de la medición:** {medicion['fecha']}.",
           f"- **Qué se corrió:** {entero(p['inserts'])} inserts por columna y tamaño de lote, {p['rondas']} rondas. "
           "Cada cifra es la mediana de las rondas. Todo es **medido**.",
           "- **Comprobado:** en cada ronda, las cuatro columnas respondieron lo mismo que las filas de origen, antes y "
           "después del mantenimiento.", ""]
    for t in _tablas_del_reporte(medicion):
        out += _markdown_tabla(t)
    return "\n".join([*out, *_criterio(medicion)])


def _linea(celdas: list[str]) -> str:
    return "  " + f"{celdas[0]:<24}" + "".join(f"{c:>14}" for c in celdas[1:])


def resumen(medicion: dict) -> str:
    """Lo que muestra la terminal al terminar: las cuatro tablas del post, en corto."""
    r = analisis.resumir(medicion["celdas"])
    lotes = _lotes(r)
    titulo = f"Resumen: {_periodo(medicion)}"
    out = [titulo + "medido".rjust(ANCHO_RESUMEN - len(titulo))]
    for titulo, cifra in (("Archivos que quedan", lambda c: entero(round(c["archivos_antes"]))),
                          ("Inserts por segundo", lambda c: decimal(c["inserts_por_s"])),
                          ("Leer, p95 antes del mantenimiento", lambda c: ms(c["lectura_p95_antes"])),
                          ("Mantenimiento", lambda c: segundos(c["mantenimiento_s"]))):
        out += ["", titulo, _linea(["", *(_filas(n) for n in lotes)])]
        out += [_linea(f) for f in _por_lote(r, cifra)]
    v = analisis.veredicto(r)["veredicto"]
    return "\n".join([*out, "", v if v == analisis.SIN_VEREDICTO else f"Resultado del criterio: {v}"])


def _toml(texto: str) -> str:
    return '"' + str(texto).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _lista(valores: list[str]) -> str:
    return "[" + ", ".join(_toml(v) for v in valores) + "]"


def tablas(medicion: dict) -> str:
    """docs/tablas.toml: las tablas del post (Substack no tiene tablas), que se dibujan como imagen."""
    out = "# Generado por make demo. No lo edites a mano.\n"
    for t in armar_tablas(medicion):
        filas = "".join(f"  {_lista(f)},\n" for f in t["filas"])
        out += (f"\n[[tabla]]\nid = {_toml(t['id'])}\ntitulo = {_toml(t['titulo'])}\ncolumnas = {_lista(t['columnas'])}\n"
                f"etiquetas = {_lista(t['etiquetas'])}\nfilas = [\n{filas}]\nnota = {_toml(t['nota'])}\n")
    return out
