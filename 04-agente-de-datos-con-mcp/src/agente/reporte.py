"""Escribe docs/resultados.md, docs/tablas.toml y el resumen de la terminal desde la medición guardada.

Las tres salidas leen la misma medición (data/medicion.json) para que la terminal, las imágenes del
post y el reporte digan siempre lo mismo.
"""
from __future__ import annotations

from . import config
from .formato import fecha_larga, numero, porcentaje, usd

# El resumen se graba en el GIF de la demo: a este ancho se lee en un post sin hacer zoom.
ANCHO_RESUMEN = 68
CORTO = {"sql": "SQL", "slayer": "Capa", "ontologia": "Ontol.", "directa": "Directa"}
COLUMNA = {"sql": "SQL directo", "slayer": "Capa a mano", "ontologia": "Ontología automática",
           "directa": "Ontología sin agente"}


# En las tablas del post (1.600 px) caben cuatro columnas si los encabezados son cortos.
COLUMNA_TABLA = {"sql": "SQL directo", "slayer": "Capa a mano", "ontologia": "Ontología", "directa": "Sin agente"}

# En la terminal, con cuatro columnas, el nombre de la métrica tiene 21 caracteres.
NOMBRE_CORTO = {"Inventadas, revisando el SQL": "  revisando el SQL", "Falsas, revisando el SQL":
                "  revisando el SQL", "Correctas, revisando el SQL": "  revisando el SQL",
                "Segundos, peor caso": "  peor caso", "USD, peor caso": "  peor caso",
                "Preguntas con cifra inventada": "Inventa una cifra", "Cifras falsas entre las entregadas":
                "Falsas / entregadas", "Preparación automática": "Preparación sola",
                "Segundos por pregunta": "Segundos/pregunta", "Tokens por pregunta": "Tokens/pregunta"}


def _rutas(medicion: dict) -> list[str]:
    return [r for r in config.RUTAS if r in medicion["rutas"]]


def _horas(h: float | None) -> str:
    if h is None:
        return "por confirmar"
    return "0 h" if h == 0 else f"{numero(h, 1)} h"


def _minutos(segundos: float) -> str:
    return f"{numero(segundos / 60, 0)} min" if segundos >= 60 else f"{numero(segundos, 0)} s"


def filas(medicion: dict) -> list[tuple[str, dict[str, str], str]]:
    """Las métricas por ruta, ya formateadas: (nombre, {ruta: valor}, etiqueta)."""
    rs = _rutas(medicion)
    m = {r: medicion["rutas"][r] for r in rs}
    n_preg = medicion["preguntas"]
    ref = medicion.get("precio_referencia", {})
    out = [
        ("Preguntas con cifra inventada", {r: f"{m[r]['preguntas_inventadas']} de {n_preg}" for r in rs}, "medido"),
        ("Cifras falsas entre las entregadas", {r: porcentaje(m[r]["tasa_inventadas"]) for r in rs}, "medido"),
        ("Correctas" if medicion["repeticiones"] == 1 else f"Correctas en las {medicion['repeticiones']} veces",
         {r: f"{m[r]['correctas']} de {m[r]['con_respuesta']}" for r in rs}, "medido"),
        ('"No puedo" bien dados', {r: f"{m[r]['no_puedo_bien']} de {m[r]['sin_respuesta']}" for r in rs}, "medido"),
        ('"No puedo" de más', {r: f"{m[r]['no_puedo_de_mas']} de {m[r]['respuestas']}" for r in rs}, "medido"),
        ("Sin cerrar", {r: f"{m[r]['sin_cierre']} de {m[r]['respuestas']}" for r in rs}, "medido"),
        ("Segundos por pregunta", {r: numero(m[r]["segundos_mediana"], 0) for r in rs}, "medido"),
        ("Segundos, peor caso", {r: numero(m[r]["segundos_peor"], 0) for r in rs}, "medido"),
        ("Tokens por pregunta", {r: numero(m[r]["entrada_mediana"] + m[r]["salida_mediana"], 0) for r in rs},
         "medido"),
    ]
    if all("revisado" in m[r] for r in rs) and medicion.get("revision"):
        # Cada cifra revisada va debajo de la de la comparación por código, para leerlas juntas.
        out.insert(1, ("Inventadas, revisando el SQL",
                       {r: f"{m[r]['revisado']['preguntas_inventadas']} de {n_preg}" for r in rs}, "medido"))
        out.insert(3, ("Falsas, revisando el SQL",
                       {r: porcentaje(m[r]["revisado"]["tasa_inventadas"]) for r in rs}, "medido"))
        out.insert(5, ("Correctas, revisando el SQL",
                       {r: f"{m[r]['revisado']['correctas']} de {m[r]['con_respuesta']}" for r in rs}, "medido"))
    if ref:  # tokens de este modelo al precio de otro: supone que gastaría los mismos tokens
        out.append((f"USD por pregunta ({ref['modelo']})",
                    {r: usd(m[r]["costo"]["mediana"], 4) for r in rs}, "modelo"))
        out.append(("USD, peor caso", {r: usd(m[r]["costo"]["peor"], 4) for r in rs}, "modelo"))
    out.append(("Preparación automática", {r: _minutos(m[r]["preparacion"]["segundos"]) for r in rs}, "medido"))
    out.append(("Horas de una persona", {r: _horas(m[r]["preparacion"].get("horas_persona")) for r in rs},
                "estimado"))
    return out


def resumen(medicion: dict) -> str:
    rs = _rutas(medicion)
    if not rs:
        return "Resumen: todavía no hay respuestas medidas"
    ancho_nombre = ANCHO_RESUMEN - 9 * len(rs) - 9
    cab = f"  {'':<{ancho_nombre - 2}}" + "".join(f"{CORTO[r]:>9}" for r in rs)
    lineas = [f"Resumen · {medicion['preguntas']} preguntas × {medicion['repeticiones']} · {medicion['modelo']} local",
              "", cab]
    for nombre, valores, etiqueta in filas(medicion):
        nombre = NOMBRE_CORTO.get(nombre, "USD por pregunta, API" if nombre.startswith("USD") else nombre)
        # En la terminal la unidad va en el nombre: "USD 0,0071" ocupa columna y media.
        valores_cortos = "".join(f"{v.replace(' de ', '/').replace('USD ', ''):>9}" for v in valores.values())
        lineas.append(f"  {nombre[:ancho_nombre - 2]:<{ancho_nombre - 2}}{valores_cortos}{etiqueta:>9}")
    return "\n".join(lineas)


def _criterio(medicion: dict) -> list[str]:
    """Cómo queda cada ruta contra los umbrales del README. El veredicto lo decide una persona."""
    out = ["## Contra el criterio", "",
           "Los umbrales están en el README, escritos antes de medir. Aquí solo se aplican.", "",
           "| Ruta | Explorar | Cifras que salen a decidir |", "|---|---|---|"]
    for r in _rutas(medicion):
        m = medicion["rutas"][r]
        costo = m.get("costo", {}).get("mediana", 0.0)
        # 10 % de las preguntas: 3 de 30, 1 de 12
        explorar = (m["preguntas_inventadas"] <= int(0.1 * medicion["preguntas"] + 1e-9) and m["correctas"] >= 0.75 * m["con_respuesta"]
                    and costo < 0.05)
        decidir = m["respuestas_inventadas"] == 0 and m["no_puedo_bien"] == m["sin_respuesta"]
        out.append(f"| {COLUMNA[r]} | {'cumple' if explorar else 'no cumple'} | "
                   f"{'cumple' if decidir else 'no cumple'} |")
    return out + [""]


def markdown(medicion: dict) -> str:
    maq = medicion["maquina"]
    rs = _rutas(medicion)
    out = ["# Resultados", "",
           "> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.", "",
           f"- **Máquina:** {maq['sistema']}, {maq['cpu']}, {maq['nucleos']} núcleos, {maq['memoria_gb']} GB.",
           f"- **Modelo:** {medicion['modelo']} en Ollama {medicion.get('ollama', '')}, en este equipo, "
           f"sin la etapa de razonamiento.",
           f"- **Preguntas:** {medicion['preguntas']}, " + ("una vez cada una" if medicion['repeticiones'] == 1 else f"cada una {medicion['repeticiones']} veces") + " por ruta.",
           f"- **Fecha de la medición:** {medicion['fecha']}.", "",
           "| Métrica | " + " | ".join(COLUMNA[r] for r in rs) + " | Etiqueta |",
           "|---|" + "---|" * len(rs) + "---|"]
    for nombre, valores, etiqueta in filas(medicion):
        out.append(f"| {nombre} | " + " | ".join(valores[r] for r in rs) + f" | {etiqueta} |")
    out += ["", "Preguntas con cifra inventada, por tipo:", "",
            "| Tipo | " + " | ".join(COLUMNA[r] for r in rs) + " |", "|---|" + "---|" * len(rs)]
    cuantas = {t: sum(1 for p in medicion["detalle"] if p.get("tipo") == t)
               for t in ("directa", "definicion", "sin_respuesta")}
    nombres = {"directa": f"Directas ({cuantas['directa']})",
               "definicion": f"Con trampa de definición ({cuantas['definicion']})",
               "sin_respuesta": f"Sin respuesta en los datos ({cuantas['sin_respuesta']})"}
    for t, nombre in nombres.items():
        out.append(f"| {nombre} | " + " | ".join(
            str(medicion["rutas"][r]["preguntas_inventadas_por_tipo"][t]) for r in rs) + " |")
    out += [""] + _criterio(medicion)
    if medicion.get("revision"):
        out += ["## Revisión manual del SQL", "",
                "Estas respuestas cayeron dentro de la tolerancia de 0,5 %, pero su SQL calcula otra cosa. "
                "Las filas \"revisando el SQL\" las cuentan como inventadas. La lista está en "
                "[revision.toml](../revision.toml).", ""]
        out += [f"- **{p['id']}, {COLUMNA[p['ruta']]}:** {p['motivo']}" for p in medicion["revision"]] + [""]
    ref = medicion.get("precio_referencia")
    if ref:
        out += ["## Costo por API", "",
                f"Tokens medidos por el precio de lista de {ref['modelo']} "
                f"(USD {numero(ref['entrada_usd_millon'], 2)} por millón de entrada y "
                f"USD {numero(ref['salida_usd_millon'], 2)} de salida, revisado el {fecha_larga(ref['revisado'])}, "
                f"[fuente]({ref['fuente']})). Es un estimado: otro modelo puede gastar otros tokens.", ""]
    out += ["## Pregunta por pregunta", "",
            "Cada celda dice qué pasó en cada vez que se preguntó: ✓ correcta, ✗ inventada, ○ \"no puedo\", "
            "· sin cerrar.", "",
            "| Pregunta | Cifra correcta | " + " | ".join(COLUMNA[r] for r in rs) + " |",
            "|---|---|" + "---|" * len(rs)]
    signo = {"correcta": "✓", "inventada": "✗", "no_puedo_bien": "○", "no_puedo_de_mas": "○", "sin_cierre": "·"}
    for p in medicion["detalle"]:
        correcta = "no hay" if p["correcta"] is None else numero(p["correcta"], 2)
        celdas = []
        for r in rs:
            clases = p["rutas"].get(r, [])
            celdas.append("".join(signo[c] for c in clases) or "-")
        out.append(f"| {p['id']} {p['texto']} | {correcta} | " + " | ".join(celdas) + " |")
    return "\n".join(out) + "\n"


def _toml(texto: str) -> str:
    return '"' + str(texto).replace("\\", "\\\\").replace('"', '\\"') + '"'


def tablas(medicion: dict) -> str:
    """docs/tablas.toml: las tablas del post (Substack no tiene tablas), que dibuja `make tablas`."""
    rs = _rutas(medicion)
    cols = ", ".join(_toml(c) for c in ["Métrica", *[COLUMNA_TABLA[r] for r in rs], "De dónde sale"])
    etiquetas = ", ".join(_toml(e) for e in ["", *[""] * len(rs), ""])
    filas_toml = "".join(f"  [{', '.join(_toml(x) for x in [n, *[v[r] for r in rs], e])}],\n"
                         for n, v, e in filas(medicion))
    nota = (f"Medido el {fecha_larga(medicion['fecha'])} con {medicion['modelo']} en un "
            f"{medicion['maquina']['cpu']}, {medicion['preguntas']} preguntas, " + _veces(medicion) +
            ". «Sin agente»: la pregunta va directo a ask_question de Auto-Ontology. "
            "El costo por API es un modelo: tokens medidos, a precio de lista.")
    tipos = {"directa": "Directas", "definicion": "Trampa de definición", "sin_respuesta": "Sin respuesta"}
    revisado = bool(medicion.get("revision")) and all("revisado" in medicion["rutas"][r] for r in rs)

    def celda(r: str, codigo: int, rev: int, sufijo: str = "") -> str:
        # Con revisión, la celda dice "por código (revisando el SQL)" cuando cambian.
        return f"{codigo}{sufijo}" if not revisado or codigo == rev else f"{codigo} ({rev}){sufijo}"

    def por_tipo(r: str, t: str) -> str:
        m = medicion["rutas"][r]
        rev = m["revisado"]["preguntas_inventadas_por_tipo"][t] if revisado else 0
        return celda(r, m["preguntas_inventadas_por_tipo"][t], rev)

    filas_tipo = "".join(f"  [{', '.join(_toml(x) for x in [nombre, *[por_tipo(r, t) for r in rs]])}],\n"
                         for t, nombre in tipos.items())
    cols_tipo = ", ".join(_toml(c) for c in ["Tipo de pregunta", *[COLUMNA_TABLA[r] for r in rs]])
    etq_tipo = ", ".join(_toml(e) for e in ["", *["medido"] * len(rs)])
    total = ", ".join(_toml(x) for x in ["Total", *[
        celda(r, medicion["rutas"][r]["preguntas_inventadas"],
              medicion["rutas"][r]["revisado"]["preguntas_inventadas"] if revisado else 0,
              f" de {medicion['preguntas']}") for r in rs]])
    return ("# Generado por make demo. No lo edites a mano.\n\n"
            f"[[tabla]]\nid = \"resultados\"\ntitulo = \"Tres formas de darle la bodega a un agente\"\n"
            f"columnas = [{cols}]\netiquetas = [{etiquetas}]\nfilas = [\n{filas_toml}]\nnota = {_toml(nota)}\n\n"
            f"[[tabla]]\nid = \"inventadas\"\ntitulo = \"Preguntas en que el agente inventó una cifra\"\n"
            f"columnas = [{cols_tipo}]\netiquetas = [{etq_tipo}]\nfilas = [\n{filas_tipo}]\n"
            f"total = [{total}]\n"
            f"nota = {_toml(_nota_inventada(medicion))}\n")


def _veces(medicion: dict) -> str:
    n = medicion["repeticiones"]
    return "una vez cada una" if n == 1 else f"{n} veces cada una"


def _nota_inventada(medicion: dict) -> str:
    cuando = ("el agente dio" if medicion["repeticiones"] == 1
              else f"en alguna de las {medicion['repeticiones']} veces el agente dio")
    texto = (f"Una pregunta cuenta como inventada si {cuando} una cifra falsa o respondió una pregunta "
             "que los datos no permiten responder.")
    if medicion.get("revision"):
        texto += (" «2 (3)»: 2 por la comparación por código, 3 revisando el SQL, que cuenta además las "
                  "respuestas que cayeron dentro de la tolerancia con una consulta equivocada (revision.toml).")
    return texto
