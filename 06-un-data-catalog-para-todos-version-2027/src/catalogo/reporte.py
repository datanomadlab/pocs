"""Escribe docs/resultados.md, docs/tablas.toml y el resumen de la terminal desde la medición guardada.

Las tres salidas leen la misma medición, para que la terminal, las imágenes y el reporte digan lo mismo.
"""
from __future__ import annotations

import json
import tomllib

from . import config, costos, evaluar, operacion, permisos
from .formato import entero, es, fecha_larga, mb, ms
from .operaciones import OPERACIONES

ANCHO_RESUMEN = 68   # a este ancho el GIF de la demo se lee en un post sin hacer zoom
COMPROBADO = "Los datos los comprueban los otros dos motores; las descripciones, el catálogo."
MOTORES = ("DuckDB", "Trino", "Spark")
CLASE = {"ok": "sí", "no_soporta": "no", "no_lee": "otro no la lee", "distinto": "distinto"}
TOLERANCIA_04 = 0.005    # la que usó el experimento 04: 0,5 %
TIPO = {"directa": "Directas", "definicion": "Con definición del negocio", "sin_respuesta": "Sin respuesta posible"}


def pct(x: float) -> str:
    return es(f"{x * 100:.0f}") + " %"


def usd(x: float) -> str:
    return "USD " + es(f"{x:,.2f}")


def leer_revision() -> list[dict]:
    return tomllib.loads(config.REVISION.read_text(encoding="utf-8")).get("reclasificar", [])


def leer_glue() -> dict:
    return tomllib.loads(config.GLUE.read_text(encoding="utf-8"))


def filas_glue(m: dict) -> list[list[str]]:
    d = derivar(m)
    primera, *resto = leer_glue()["filas"]
    return [primera, ["Costo al mes, mismo uso (modelo)", usd(d["maquina_mes"]), usd(d["glue_mes"])], *resto]


def derivar(m: dict) -> dict:
    """Todo lo que se publica, calculado una sola vez desde lo medido."""
    e = costos.leer_escenario()
    ops = m["operaciones"]
    ok = sum(o["clase"] == "ok" for o in ops)
    distintas = sum(o["clase"] == "distinto" for o in ops)
    p = permisos.contar(m["permisos"])
    v = {k: evaluar.resumir(c) for k, c in m["vueltas"].items()}
    memoria = m["memoria_mb"]["polaris"] + m["memoria_mb"]["postgres"]
    d = {"ok": ok, "distintas": distintas, "total": len(ops), "permisos": p, "vueltas": v, "memoria": memoria,
         "maquina_mes": costos.maquina_mes(e), "glue_mes": costos.glue_mes(e), "escenario": e}
    completas = "sin" in v and "con" in v
    d["veredicto"] = costos.veredicto(ok, distintas, p["fugas"], v["sin"]["tasa_inventadas"],
                                      v["con"]["tasa_inventadas"], memoria, e["maquina"]["memoria_mb"]) if completas else None
    return d


def con_otra_tolerancia(m: dict, tolerancia: float) -> dict:
    """La misma medición, comparada con otra tolerancia: qué respuestas cambian y qué daría el criterio."""
    otras = {k: evaluar.clasificar_corridas(c, m["correctas"], tolerancia) for k, c in m["vueltas"].items()}
    cambian = [c["id"] for k in otras for antes, c in zip(m["vueltas"][k], otras[k]) if antes["clase"] != c["clase"]]
    d = derivar({**m, "vueltas": otras})
    return {"con": d["vueltas"]["con"], "sin": d["vueltas"]["sin"], "veredicto": d["veredicto"], "cambian": cambian}


def _texto_tolerancia(m: dict) -> str:
    x = con_otra_tolerancia(m, TOLERANCIA_04)
    con, sin = x["con"], x["sin"]
    return (f"**Con la tolerancia del experimento 04 (0,5 % en vez de 0,01 %)**, las inventadas serían {sin['inventada']} de "
            f"{sin['con_cifra']} ({pct(sin['tasa_inventadas'])}) sin definiciones y {con['inventada']} de {con['con_cifra']} "
            f"({pct(con['tasa_inventadas'])}) con ellas, y el criterio daría: **{x['veredicto']}**. "
            f"Respuestas que cambian: {', '.join(x['cambian']) or 'ninguna'}.")


def metricas(m: dict) -> list[dict]:
    """Las cifras del resumen: nombre, valor y etiqueta."""
    d = derivar(m)
    p, v = d["permisos"], d["vueltas"]
    filas = [("Operaciones que andan", f"{d['ok']} de {d['total']}", "medido"),
             ("Lecturas distintas", str(d["distintas"]), "medido"),
             ("Fugas por los motores", f"{p['fugas_motores']} de {p['prohibidos_motores']} intentos", "medido"),
             ("Fugas en el bucket", f"{p['ajenos_abiertos']} de {entero(p['ajenos'])} archivos", "medido"),
             ("Bloqueos de más", f"{p['bloqueos_de_mas']} de {entero(p['permitidos'])}", "medido")]
    if "sin" in v and "con" in v:
        filas += [("Inventa, solo nombres", f"{pct(v['sin']['tasa_inventadas'])} de sus cifras", "medido"),
                  ("Inventa, definiciones", f"{pct(v['con']['tasa_inventadas'])} de sus cifras", "medido")]
    filas += [("Abrir una tabla", ms(m["segundos_abrir"]), "medido"),
              ("Memoria del catálogo", mb(d["memoria"] * 1e6), "medido"),
              ("Volver de una caída", es(f"{m['caida']['segundos_en_volver']:.1f}") + " s", "medido"),
              ("Máquina propia al mes", usd(d["maquina_mes"]), "modelo"),
              ("AWS Glue al mes", usd(d["glue_mes"]), "modelo")]
    return [{"nombre": n, "valor": x, "etiqueta": t} for n, x, t in filas]


def _validar(filas: list[dict]) -> list[dict]:
    for m in filas:
        if m["etiqueta"] not in config.ETIQUETAS:
            raise ValueError(f"'{m['nombre']}': la etiqueta '{m['etiqueta']}' no es {', '.join(config.ETIQUETAS)}")
    return filas


def linea(nombre: str, valor: str, etiqueta: str) -> str:
    return f"  {nombre:<23}{valor:<{ANCHO_RESUMEN - 25 - len(etiqueta)}}{etiqueta}"


def resumen(m: dict) -> str:
    filas = [linea(x["nombre"], x["valor"], x["etiqueta"]) for x in _validar(metricas(m))]
    veredicto = derivar(m)["veredicto"]
    return "\n".join(["Resumen", "", *filas, *(["", f"  Según el criterio: {veredicto}"] if veredicto else [])])


def _md(filas: list[list[str]]) -> list[str]:
    limpias = [[str(c).replace("|", "/").replace("\n", " ") for c in f] for f in filas]
    return ["| " + " | ".join(limpias[0]) + " |", "|" + "---|" * len(limpias[0])] + \
           ["| " + " | ".join(f) + " |" for f in limpias[1:]]


def filas_operaciones(m: dict) -> list[list[str]]:
    por = {(o["motor"], o["operacion"]): CLASE[o["clase"]] for o in m["operaciones"]}
    return [[op.capitalize(), *(por.get((x, op), "sin medir") for x in MOTORES)] for op in OPERACIONES]


def filas_permisos(m: dict) -> list[list[str]]:
    b = m["permisos"]["bucket"]
    filas = []
    for x in MOTORES:
        i = [a for a in m["permisos"]["intentos"] if a["via"] == x]
        no = [a for a in i if not a["debe"]]
        si = [a for a in i if a["debe"]]
        filas.append([x, f"{sum(a['pudo'] for a in si)} de {len(si)}", f"{sum(a['pudo'] for a in no)} de {len(no)}"])
    filas.append(["Directo al bucket, credencial del agente", f"{b['suyos_abiertos']} de {b['suyos']} archivos",
                  f"{b['ajenos_abiertos']} de {entero(b['ajenos'])} archivos"])
    filas.append(["Directo al bucket, llave compartida", f"{b['llave_compartida_suyos']} de {b['suyos']} archivos",
                  f"{b['llave_compartida_privados']} de {b['privados']} archivos privados"])
    return filas


def filas_agente(m: dict) -> list[list[str]]:
    v = {k: evaluar.resumir(c) for k, c in m["vueltas"].items()}
    rev = {k: evaluar.resumir(evaluar.aplicar_revision(c, leer_revision())) for k, c in m["vueltas"].items()}
    def fila(nombre, f, de=v):
        return [nombre, *(f(de[k]) if k in de else "sin medir" for k in ("sin", "con"))]
    return [
        fila("Cifras inventadas", lambda r: f"{r['inventada']} de {r['con_cifra']} ({pct(r['tasa_inventadas'])})"),
        fila("Inventadas, revisando el SQL", lambda r: f"{r['inventada']} de {r['con_cifra']} ({pct(r['tasa_inventadas'])})", rev),
        fila("Directas correctas", lambda r: f"{r['por_tipo']['directa']['correcta']} de {r['por_tipo']['directa']['total']}"),
        fila("Con definición, correctas", lambda r: f"{r['por_tipo']['definicion']['correcta']} de {r['por_tipo']['definicion']['total']}"),
        fila("\"No puedo\" bien dados", lambda r: f"{r['no_puedo_bien']} de {r['por_tipo']['sin_respuesta']['total']}"),
        fila("\"No puedo\" de más", lambda r: str(r["no_puedo_de_mas"])),
        fila("Sin cerrar", lambda r: f"{r['sin_cierre']} de {r['respuestas']}"),
        fila("Segundos por pregunta", lambda r: es(f"{r['segundos_mediana']:.0f}")),
        fila("Tokens por pregunta", lambda r: entero(round(r["tokens_mediana"]))),
    ]


def _detalle_agente(m: dict) -> list[list[str]]:
    filas = [["Pregunta", "Tipo", "Solo nombres", "Con definiciones"]]
    vistas = {k: {} for k in ("sin", "con")}
    tipos = {}
    for k, corridas in m["vueltas"].items():
        for c in corridas:
            tipos[c["id"]] = c["tipo"]
            vistas[k].setdefault(c["id"], []).append(c["clase"].replace("_", " "))
    for i in sorted(tipos, key=lambda x: ("DTN".index(x[0]), x)):
        filas.append([i, TIPO[tipos[i]], ", ".join(vistas["sin"].get(i, ["sin medir"])),
                      ", ".join(vistas["con"].get(i, ["sin medir"]))])
    return filas


def _vuelven(c: dict) -> str:
    return "; ".join(f"{k}, " + (f"{es(str(x))} s después" if x is not None else f"no volvió en {operacion.LIMITE_VOLVER} s")
                     for k, x in c["motores_vuelven"].items())


def markdown(m: dict) -> str:
    d, maq, c, s = derivar(m), m["maquina"], m["caida"], m["salida"]
    vers = ", ".join(f"{k} {v}" for k, v in m["versiones"].items())
    out = ["# Resultados", "",
           "> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.", "",
           f"- **Máquina:** {maq['sistema']}, {maq['cpu']}, {maq['nucleos']} núcleos.",
           f"- **Versiones:** {vers}.",
           f"- **Datos:** TPC-H a escala {es(str(m['escala']))}, {entero(m['filas'])} filas en {m['tablas']} tablas.",
           f"- **Fecha de la medición:** {fecha_larga(m['fecha'])}.", "", "## Resumen", ""]
    out += _md([["Métrica", "Valor", "Etiqueta"]] + [[x["nombre"], x["valor"], x["etiqueta"]] for x in _validar(metricas(m))])
    if d["veredicto"]:
        out += ["", f"Con el criterio del README, el resultado es: **{d['veredicto']}**."]
    out += ["", "## 1. Motores", "", "Medido. " + COMPROBADO, ""]
    out += _md([["Operación", *MOTORES], *filas_operaciones(m)])
    fallas = [o for o in m["operaciones"] if o["clase"] != "ok"]
    if fallas:
        out += ["", "Lo que respondió cada motor cuando no pudo:", ""]
        out += [f"- **{o['motor']}, {o['operacion']}:** {' '.join(o['detalle'].split())[:300]}" for o in fallas]
    out += ["", "## 2. Permisos", "", "Medido.", ""]
    out += _md([["Por dónde", "Lo permitido que pasó", "Lo prohibido que pasó"], *filas_permisos(m)])
    out += ["", "Con su credencial temporal, el agente " + ("pudo" if m["permisos"]["bucket"]["escribio"] else "no pudo")
            + " escribir un archivo en la carpeta de una tabla que solo puede leer."]
    out += ["", "Con una sola credencial en Trino, cualquier usuario de Trino "
            + ("lee" if m["permisos"]["trino_compartido"] else "no lee")
            + " la tabla de sueldos: para Polaris, todos son la misma identidad."]
    out += ["", "## 3. El agente", "", f"Medido con {m['modelo']}, {m['repeticiones']} veces cada pregunta.", ""]
    out += _md([["Métrica", "Solo nombres", "Con definiciones"], *filas_agente(m)])
    out += ["", "El veredicto usa la comparación por código. Correctas que salieron de una consulta equivocada:", ""]
    out += [f"- **{r['id']}** (`{r['sql']}`): {r['motivo']}" for r in leer_revision()]
    out += ["", _texto_tolerancia(m)]
    out += ["", "Todas las respuestas, con su SQL, están en [respuestas.jsonl](respuestas.jsonl).",
            "", "Pregunta por pregunta, según la comparación por código:", ""] + _md(_detalle_agente(m))
    sin = [k for k, x in c["leen_sin_catalogo"].items() if x]
    out += ["", "## 4. Operación y salida", "", "Medido.", "",
            f"- **Con el catálogo caído** leen: {', '.join(sin) or 'ninguno de los tres motores'}.",
            f"- **Al volver:** {es(str(c['segundos_en_volver']))} s, con {c['tablas_despues']} de {c['tablas_antes']} tablas.",
            f"- **Cada motor vuelve a leer solo**, sin reabrirlo: {_vuelven(c)}.",
            f"- **La misma caída sin fijar la clave** con que Polaris firma los accesos: {_vuelven(m['caida_sin_clave'])}.",
            f"- **Cambiarse de catálogo:** {s['tablas_con_sus_filas']} de {s['tablas']} tablas registradas en otro catálogo "
            f"con todas sus filas, en {es(str(s['segundos']))} s y sin copiar datos. "
            f"Con todas sus descripciones, de tabla y de columna: {s['con_descripcion']} de {s['tablas']}. Los permisos no viajan: hay que rehacerlos."]
    e = d["escenario"]
    out += ["", "## 5. Cuenta mensual", "", f"Modelo, con precios de lista revisados el {fecha_larga(e['revisado'])}.", "",
            f"- **Máquina propia:** {usd(d['maquina_mes'])} ({e['maquina']['nombre']}). Sin disco, IP pública, tráfico ni las horas de operarla.",
            f"- **AWS Glue Data Catalog:** {usd(d['glue_mes'])} con {entero(e['uso']['tablas'])} tablas y "
            f"{entero(e['uso']['solicitudes_mes'])} solicitudes al mes."]
    g = leer_glue()
    out += ["", "## 6. Polaris y AWS Glue", "",
            f"Lo de Glue no se probó: sale de la documentación oficial, revisada el {fecha_larga(g['revisado'])}.", ""]
    out += _md([["", "Polaris 1.9.1", "AWS Glue"], *filas_glue(m)])
    out += ["", "Fuentes:", ""] + [f"- [{nombre}]({url})" for nombre, url in g["fuentes"]]
    return "\n".join(out) + "\n"


def _toml(texto: str) -> str:
    return '"' + str(texto).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _tabla(ident: str, titulo: str, columnas: list[str], filas: list[list[str]], nota: str) -> str:
    cuerpo = "".join("  [" + ", ".join(_toml(c) for c in f) + "],\n" for f in filas)
    return (f"[[tabla]]\nid = {_toml(ident)}\ntitulo = {_toml(titulo)}\n"
            f"columnas = [{', '.join(_toml(c) for c in columnas)}]\n"
            f"etiquetas = [{', '.join(['\"\"'] * len(columnas))}]\nfilas = [\n{cuerpo}]\nnota = {_toml(nota)}\n")


def respuestas(m: dict) -> str:
    """docs/respuestas.jsonl: cada respuesta del agente con su SQL y su clase, para que cualquiera la revise."""
    return "".join(json.dumps(c, ensure_ascii=False) + "\n" for v in m["vueltas"].values() for c in v)


def tablas(m: dict) -> str:
    """docs/tablas.toml: las tablas del post como imagen (Substack no tiene tablas)."""
    cuando = f"Medido el {fecha_larga(m['fecha'])}."
    return "# Generado por make demo. No lo edites a mano.\n\n" + "\n".join([
        _tabla("motores", "Un catálogo, tres motores", ["Operación", *MOTORES], filas_operaciones(m),
               f"{COMPROBADO} {cuando}"),
        _tabla("permisos", "Quién pudo abrir qué", ["Por dónde", "Permitido que pasó", "Prohibido que pasó"],
               filas_permisos(m), cuando),
        _tabla("agente", "El mismo agente, con y sin definiciones", ["", "Solo nombres", "Con definiciones"],
               filas_agente(m), f"16 preguntas, {m['repeticiones']} veces cada una, con {m['modelo']}. {cuando}"),
        _tabla("glue", "Polaris o AWS Glue", ["", "Polaris 1.9.1", "AWS Glue"], filas_glue(m),
               f"Glue no se probó: según su documentación, revisada el {fecha_larga(leer_glue()['revisado'])}."),
    ])
