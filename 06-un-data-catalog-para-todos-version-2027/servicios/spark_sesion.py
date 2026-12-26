"""Una sesión de Spark que recibe una sentencia SQL por línea (JSON) y responde una línea con las filas.

Corre dentro del contenedor. Los catálogos (uno por identidad) llegan en la primera línea.
"""
import json
import sys

from pyspark.sql import SparkSession

MARCA = "@@lab@@"


def responder(datos):
    sys.stdout.write(MARCA + json.dumps(datos, default=str) + "\n")
    sys.stdout.flush()


def con_causa(texto):
    """La primera línea y las causas, sin la traza de Java: ahí abajo dice si faltaba un permiso."""
    lineas = [x.strip() for x in texto.splitlines() if x.strip()]
    causas = [x[:400] for x in lineas[1:] if x.startswith((": ", "Caused by"))]
    return " · ".join([lineas[0][:400], *causas])


def abrir(catalogos):
    b = (SparkSession.builder.master("local[2]").appName("lab06")
         .config("spark.ui.enabled", "false")
         .config("spark.sql.shuffle.partitions", "2")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions"))
    for nombre, opciones in catalogos.items():
        b = b.config(f"spark.sql.catalog.{nombre}", "org.apache.iceberg.spark.SparkCatalog")
        for clave, valor in opciones.items():
            b = b.config(f"spark.sql.catalog.{nombre}.{clave}", valor)
    return b.getOrCreate()


spark = abrir(json.loads(sys.stdin.readline()))
spark.sparkContext.setLogLevel("OFF")
responder({"listo": spark.version})
for linea in sys.stdin:
    try:
        filas = [list(f) for f in spark.sql(json.loads(linea)["sql"]).collect()]
        responder({"filas": filas})
    except Exception as e:
        responder({"error": con_causa(f"{type(e).__name__}: {e}")})
