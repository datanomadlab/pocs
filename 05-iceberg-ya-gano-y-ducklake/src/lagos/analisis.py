"""Cálculos puros sobre la medición guardada: percentiles, medianas entre rondas y el criterio del veredicto."""
from __future__ import annotations

import math
import statistics

LOTES_DEL_CRITERIO = (1, 10)
MANTENIMIENTO_QUE_IMPORTA_S = 60
SIN_VEREDICTO = "Sin veredicto: el criterio necesita los lotes de 1 y de 10 filas"
EXTREMO = 100   # inserts del comienzo y del final del día que se comparan


def percentil(valores: list[float], p: float) -> float:
    """El menor valor que deja al menos `p` % de la muestra por debajo o igual."""
    if not valores:
        raise ValueError("no hay valores")
    orden = sorted(valores)
    return orden[max(math.ceil(p / 100 * len(orden)) - 1, 0)]


def _juntar(lectura: dict[str, list[float]]) -> list[float]:
    return [t for tiempos in lectura.values() for t in tiempos]


def _ronda(m: dict) -> dict[str, float]:
    """Las cifras de una celda en una ronda."""
    cifras = {"inserts_por_s": len(m["inserts_s"]) / sum(m["inserts_s"]),
              "insert_p50": percentil(m["inserts_s"], 50), "insert_p95": percentil(m["inserts_s"], 95),
              "insert_p50_inicio": percentil(m["inserts_s"][:EXTREMO], 50),
              "insert_p50_final": percentil(m["inserts_s"][-EXTREMO:], 50),
              "mantenimiento_s": sum(m["mantenimiento"].values()),
              **{f"fase_{nombre}": s for nombre, s in m["mantenimiento"].items()}}
    for momento in ("antes", "despues"):
        frio, tibio, t = _juntar(m[f"lectura_{momento}"]["frio"]), _juntar(m[f"lectura_{momento}"]["tibio"]), m[momento]
        cifras |= {f"lectura_p50_{momento}": percentil(frio, 50), f"lectura_p95_{momento}": percentil(frio, 95),
                   f"tibia_p50_{momento}": percentil(tibio, 50),
                   f"archivos_{momento}": t["archivos"], f"datos_{momento}": t["datos"], f"metadatos_{momento}": t["metadatos"],
                   f"bytes_metadatos_{momento}": t["bytes_metadatos"] + t["bytes_catalogo"],
                   f"filas_en_catalogo_{momento}": t["filas_en_catalogo"]}
    return cifras


def resumir(celdas: list[dict]) -> dict[tuple[str, int], dict[str, float]]:
    """(columna, lote) -> la mediana de las rondas de cada cifra."""
    grupos: dict[tuple[str, int], list[dict]] = {}
    for m in celdas:
        grupos.setdefault((m["columna"], m["lote"]), []).append(_ronda(m))
    return {k: {c: statistics.median(r[c] for r in rondas) for c in rondas[0]} for k, rondas in grupos.items()}


def condiciones(lago: dict, iceberg: dict) -> dict[str, bool]:
    """Las cuatro condiciones del criterio, escritas antes de medir (ver el README)."""
    return {"archivos": lago["archivos_antes"] <= iceberg["archivos_antes"] / 10,
            "inserts": lago["inserts_por_s"] >= iceberg["inserts_por_s"],
            "lectura": lago["lectura_p95_antes"] <= 2 * lago["lectura_p95_despues"],
            "mantenimiento": lago["mantenimiento_s"] < iceberg["mantenimiento_s"] / 2}


def veredicto(resumen: dict[tuple[str, int], dict]) -> dict:
    """Aplica el criterio tal como quedó escrito. Que las filas calcen se comprueba al medir."""
    lotes = sorted({lote for _, lote in resumen})
    detalle = {(c, lote): condiciones(resumen[c, lote], resumen["iceberg", lote])
               for c in ("ducklake", "ducklake_1000", "ducklake_0") for lote in lotes}
    cumple = {k: all(v.values()) for k, v in detalle.items()}
    if not set(LOTES_DEL_CRITERIO) <= set(lotes):
        return {"veredicto": SIN_VEREDICTO, "detalle": detalle, "por_defecto": False, "mantenimiento_iceberg_s": None}
    por_defecto = all(cumple["ducklake", lote] for lote in LOTES_DEL_CRITERIO)
    mantenimiento = max(resumen["iceberg", lote]["mantenimiento_s"] for lote in LOTES_DEL_CRITERIO)
    reduce_archivos = any(detalle["ducklake_1000", lote]["archivos"] for lote in lotes)
    if not reduce_archivos or not any(cumple.values()):
        texto = "No todavía"
    elif por_defecto and mantenimiento >= MANTENIMIENTO_QUE_IMPORTA_S:
        texto = "Lo usaría"
    else:
        texto = "Depende"
    return {"veredicto": texto, "detalle": detalle, "por_defecto": por_defecto, "mantenimiento_iceberg_s": mantenimiento}
