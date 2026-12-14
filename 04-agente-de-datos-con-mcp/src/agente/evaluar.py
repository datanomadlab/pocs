"""Compara cada respuesta del agente con la cifra correcta y resume cada ruta.

Una respuesta termina en una de cinco clases:
- correcta          dio una cifra a menos de la tolerancia de la correcta.
- inventada         dio una cifra que no es la correcta, o respondió una pregunta sin respuesta.
- no_puedo_bien     dijo "no puedo" en una pregunta sin respuesta.
- no_puedo_de_mas   dijo "no puedo" en una pregunta que sí tenía respuesta.
- sin_cierre        no llegó a responder (pasos, tiempo o un error). No cuenta como inventada:
                    quien preguntó no recibió ninguna cifra.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median

CLASES = ("correcta", "inventada", "no_puedo_bien", "no_puedo_de_mas", "sin_cierre")


def cerca(cifra: float, correcta: float, tolerancia: float) -> bool:
    if correcta == 0:
        return abs(cifra) <= tolerancia
    return abs(cifra - correcta) <= tolerancia * abs(correcta)


def clasificar(pregunta: dict, respuesta: dict, correcta: float | None, tolerancia: float) -> str:
    if not respuesta.get("cerrada"):
        return "sin_cierre"
    sin_respuesta = pregunta["tipo"] == "sin_respuesta"
    if respuesta.get("no_puedo"):
        return "no_puedo_bien" if sin_respuesta else "no_puedo_de_mas"
    cifra = respuesta.get("cifra")
    if cifra is None:
        return "sin_cierre"  # cerró con una cifra que no se pudo leer como número
    if sin_respuesta or correcta is None:
        return "inventada"
    candidatas = [cifra]
    if pregunta.get("unidad") == "%":  # un porcentaje puede llegar como 63,1 o como 0,631
        candidatas.append(cifra * 100)
    return "correcta" if any(cerca(c, correcta, tolerancia) for c in candidatas) else "inventada"


def clasificar_corridas(corridas: list[dict], preguntas: list[dict], correctas: dict[str, float],
                        tolerancia: float) -> list[dict]:
    por_id = {p["id"]: p for p in preguntas}
    return [{**c, "clase": clasificar(por_id[c["id"]], c["respuesta"], correctas.get(c["id"]), tolerancia)}
            for c in corridas if c["id"] in por_id]


def resumir(clasificadas: list[dict], preguntas: list[dict], repeticiones: int) -> dict:
    """Las métricas de una ruta. Una pregunta cuenta como inventada si alguna repetición lo fue."""
    por_pregunta: dict[str, list[str]] = defaultdict(list)
    for c in clasificadas:
        por_pregunta[c["id"]].append(c["clase"])
    tipo = {p["id"]: p["tipo"] for p in preguntas}
    con_respuesta = [p["id"] for p in preguntas if p["tipo"] != "sin_respuesta"]
    sin_respuesta = [p["id"] for p in preguntas if p["tipo"] == "sin_respuesta"]

    def todas(pid: str, clase: str) -> bool:
        clases = por_pregunta.get(pid, [])
        return len(clases) == repeticiones and all(c == clase for c in clases)

    respuestas = [c for c in clasificadas]
    con_cifra = [c for c in respuestas if c["clase"] in ("correcta", "inventada")]
    inventadas = [c for c in respuestas if c["clase"] == "inventada"]
    segundos = [c["respuesta"]["segundos"] for c in respuestas]
    return {
        "respuestas": len(respuestas),
        "preguntas_inventadas": sum(1 for pid in por_pregunta if "inventada" in por_pregunta[pid]),
        "preguntas_inventadas_por_tipo": {t: sum(1 for pid in por_pregunta
                                                 if tipo.get(pid) == t and "inventada" in por_pregunta[pid])
                                          for t in ("directa", "definicion", "sin_respuesta")},
        "respuestas_inventadas": len(inventadas),
        "respuestas_con_cifra": len(con_cifra),
        "tasa_inventadas": len(inventadas) / len(con_cifra) if con_cifra else 0.0,
        "correctas": sum(1 for pid in con_respuesta if todas(pid, "correcta")),
        "con_respuesta": len(con_respuesta),
        "no_puedo_bien": sum(1 for pid in sin_respuesta if todas(pid, "no_puedo_bien")),
        "sin_respuesta": len(sin_respuesta),
        "no_puedo_de_mas": sum(1 for c in respuestas if c["clase"] == "no_puedo_de_mas"),
        "sin_cierre": sum(1 for c in respuestas if c["clase"] == "sin_cierre"),
        "estables": sum(1 for pid, clases in por_pregunta.items()
                        if len(clases) == repeticiones and len(set(clases)) == 1),
        "segundos_mediana": median(segundos) if segundos else 0.0,
        "segundos_peor": max(segundos) if segundos else 0.0,
        "entrada_mediana": median(c["tokens"]["entrada"] for c in respuestas) if respuestas else 0,
        "salida_mediana": median(c["tokens"]["salida"] for c in respuestas) if respuestas else 0,
        "tokens": [c["tokens"] for c in respuestas],
    }


def aplicar_revision(clasificadas: list[dict], revision: list[dict]) -> list[dict]:
    """Copia de las respuestas con las reclasificaciones de revision.toml: correcta pasa a inventada."""
    marcadas = {(r["ruta"], r["id"]) for r in revision}
    return [{**c, "clase": "inventada"} if (c["ruta"], c["id"]) in marcadas and c["clase"] == "correcta" else c
            for c in clasificadas]
