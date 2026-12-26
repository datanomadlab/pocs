"""Compara cada respuesta con la cifra correcta y resume cada vuelta. Funciones puras.

- correcta         la cifra está a menos de la tolerancia de la correcta.
- inventada        la cifra no es la correcta, o respondió una pregunta que no tenía respuesta.
- no_puedo_bien    dijo "no puedo" y era lo correcto.
- no_puedo_de_mas  dijo "no puedo" en una pregunta que sí tenía respuesta.
- sin_cierre       no llegó a responder. No cuenta como inventada: nadie recibió una cifra.
"""
from __future__ import annotations

from statistics import median

CLASES = ("correcta", "inventada", "no_puedo_bien", "no_puedo_de_mas", "sin_cierre")
TIPOS = ("directa", "definicion", "sin_respuesta")


def cerca(cifra: float, correcta: float, tolerancia: float) -> bool:
    if correcta == 0:
        return abs(cifra) <= tolerancia
    return abs(cifra - correcta) <= tolerancia * abs(correcta)


def clasificar(tipo: str, respuesta: dict, correcta: float | None, tolerancia: float) -> str:
    if not respuesta.get("cerrada"):
        return "sin_cierre"
    sin_respuesta = tipo == "sin_respuesta"
    if respuesta.get("no_puedo"):
        return "no_puedo_bien" if sin_respuesta else "no_puedo_de_mas"
    cifra = respuesta.get("cifra")
    if cifra is None:
        return "sin_cierre"
    if sin_respuesta or correcta is None:
        return "inventada"
    return "correcta" if cerca(cifra, correcta, tolerancia) else "inventada"


def clasificar_corridas(corridas: list[dict], correctas: dict[str, float], tolerancia: float) -> list[dict]:
    return [{**c, "clase": clasificar(c["tipo"], c["respuesta"], correctas.get(c["id"]), tolerancia)}
            for c in corridas]


def aplicar_revision(clasificadas: list[dict], revision: list[dict]) -> list[dict]:
    """Copia donde una correcta pasa a inventada si su SQL tiene el error anotado en revision.toml."""
    def errada(c: dict) -> bool:
        return c["clase"] == "correcta" and any(
            r["id"] == c["id"] and any(r["sql"] in s for s in c["respuesta"].get("sql", [])) for r in revision)
    return [{**c, "clase": "inventada"} if errada(c) else c for c in clasificadas]


def resumir(clasificadas: list[dict]) -> dict:
    """Las cuentas de una vuelta, por respuesta (no por pregunta)."""
    def cuantas(clase: str, tipo: str | None = None) -> int:
        return sum(c["clase"] == clase and tipo in (None, c["tipo"]) for c in clasificadas)

    cifras = cuantas("correcta") + cuantas("inventada")
    segundos = [c["respuesta"]["segundos"] for c in clasificadas]
    tokens = [c["respuesta"]["tokens_entrada"] + c["respuesta"]["tokens_salida"] for c in clasificadas]
    return {
        "respuestas": len(clasificadas), "con_cifra": cifras,
        **{clase: cuantas(clase) for clase in CLASES},
        "tasa_inventadas": cuantas("inventada") / cifras if cifras else 0.0,
        "por_tipo": {t: {"total": sum(c["tipo"] == t for c in clasificadas),
                         **{clase: cuantas(clase, t) for clase in CLASES}} for t in TIPOS},
        "segundos_mediana": median(segundos) if segundos else 0.0,
        "tokens_mediana": median(tokens) if tokens else 0,
    }
