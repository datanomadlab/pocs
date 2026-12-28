"""Una medición inventada, con la forma de la real, para probar los cálculos y el reporte."""
from lagos.reporte import NOMBRES


def celda(columna, lote=1, ronda=1, archivos=10, insert=0.1, antes=0.2, despues=0.1, mantener=10.0, inserts=10):
    tamano = {"datos": archivos, "metadatos": 0, "archivos": archivos, "bytes_datos": 0, "bytes_metadatos": 0,
              "bytes_catalogo": 2_000_000, "filas_en_catalogo": 0}
    lee = lambda s: {"frio": {"total": [s] * 4}, "tibio": {"total": [s] * 4}}
    return {"columna": columna, "lote": lote, "ronda": ronda, "inserts_s": [insert] * inserts, "antes": tamano,
            "despues": {**tamano, "archivos": 1}, "lectura_antes": lee(antes), "lectura_despues": lee(despues),
            "mantenimiento": {"compactar": mantener}, "respuestas": {}}


def medicion(iceberg=None, ducklake=None):
    """Iceberg deja 5.760 archivos y tarda 90 s en su mantenimiento; DuckLake no deja ninguno y tarda 2."""
    ice = {"archivos": 5760, "mantener": 90.0, **(iceberg or {})}
    lago = {"archivos": 0, "insert": 0.05, "mantener": 2.0, **(ducklake or {})}
    celdas = [celda(c, lote, 1, **(ice if c == "iceberg" else lago)) for lote in (1, 10, 100) for c in NOMBRES]
    return {"fecha": "2026-12-26", "maquina": {"sistema": "X", "cpu": "Apple M4 Pro", "nucleos": 12},
            "versiones": {"DuckDB": "2.0.1"}, "celdas": celdas,
            "parametros": {"inserts": 1440, "lotes": [1, 10, 100], "rondas": 3, "repeticiones": 10}}
