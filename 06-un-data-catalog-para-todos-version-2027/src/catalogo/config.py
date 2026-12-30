"""Rutas, direcciones y credenciales locales del experimento. Las claves son de mentira: todo corre en tu equipo."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data"
JARS = DATOS / "jars"
ORIGEN = DATOS / "tpch.duckdb"             # TPC-H generado con DuckDB; de aquí salen las cifras correctas
IDENTIDADES_JSON = DATOS / "identidades.json"  # credenciales que Polaris le da a cada identidad
CORRIDAS = DATOS / "corridas.jsonl"        # una línea por respuesta del agente
MEDICION = DATOS / "medicion.json"
CORRECTAS = DATOS / "correctas.json"
PREGUNTAS = RAIZ / "preguntas.toml"
DEFINICIONES = RAIZ / "definiciones.toml"
REVISION = RAIZ / "revision.toml"
GLUE = RAIZ / "glue.toml"
ESCENARIO = RAIZ / "escenario.toml"
SIN_CLAVE_FIJA = RAIZ / "servicios" / "sin-clave-fija.yaml"
RESULTADOS = RAIZ / "docs" / "resultados.md"
TABLAS = RAIZ / "docs" / "tablas.toml"
RESPUESTAS = RAIZ / "docs" / "respuestas.jsonl"

ETIQUETAS = ("medido", "estimado", "simulado", "modelo")

ESCALA = float(os.environ.get("ESCALA", "1"))   # escala de TPC-H: 1 son unos 6 millones de líneas de venta

POLARIS = "http://localhost:59181"
S3 = "http://s3.localhost:59344"
TRINO_PUERTO = 59080
BUCKET = "lago"
LLAVE = ("lab", "solo-local-solo-local")    # la llave del bucket: la tiene Polaris, no los motores
ROL = "arn:aws:iam::000000000000:role/Lago"
RAIZ_CREDENCIAL = ("root", "solo-local")    # administrador de Polaris

CATALOGO = "lago"
VENTAS = "ventas"      # lo que se comparte
PRIVADO = "privado"    # datos personales y sueldos
PRUEBA = "prueba"      # donde los motores hacen las ocho operaciones

ICEBERG = "1.12.0"
MAVEN = "https://repo1.maven.org/maven2/org/apache/iceberg"
JARS_SPARK = (f"iceberg-spark-runtime-4.1_2.13/{ICEBERG}/iceberg-spark-runtime-4.1_2.13-{ICEBERG}.jar",
              f"iceberg-aws-bundle/{ICEBERG}/iceberg-aws-bundle-{ICEBERG}.jar")

# El modelo del agente: el mismo del experimento 04. Sirve cualquiera que hable la API de OpenAI.
MODELO = os.environ.get("MODELO", "qwen3.5:9b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
RAZONAMIENTO = os.environ.get("RAZONAMIENTO", "none")
CONTEXTO = 32768
REPETICIONES = int(os.environ.get("REPETICIONES", "3"))
MAX_PASOS = 12
TIEMPO_MAX_PREGUNTA = 600
MAX_TEXTO_HERRAMIENTA = 12000   # caracteres de cada resultado que ve el modelo
