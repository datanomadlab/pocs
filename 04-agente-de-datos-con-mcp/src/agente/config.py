"""Rutas y lo configurable del experimento. Lo que el lector quiera cambiar va aquí o en escenario.toml."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data"
BODEGA = DATOS / "bodega.duckdb"
PREGUNTAS = RAIZ / "preguntas.toml"
REVISION = RAIZ / "revision.toml"
ESCENARIO = RAIZ / "escenario.toml"
CAPA = RAIZ / "capa"                       # la capa semántica escrita a mano, versionada
SLAYER_DATOS = DATOS / "slayer"            # donde SLayer guarda la capa mientras corre
ONTOLOGIA_DATOS = DATOS / "auto-ontology"  # el repo de Auto-Ontology, clonado en el commit fijado
CORRIDAS = DATOS / "corridas.jsonl"        # una línea por respuesta del agente
PREPARACION = DATOS / "preparacion.json"   # lo que tomó dejar lista cada ruta
MEDICION = DATOS / "medicion.json"
RESULTADOS = RAIZ / "docs" / "resultados.md"
TABLAS = RAIZ / "docs" / "tablas.toml"

ETIQUETAS = ("medido", "estimado", "simulado", "modelo")

# El modelo que se pone a prueba. Cualquier endpoint compatible con la API de OpenAI sirve:
# por defecto, Ollama en este equipo, sin cuenta ni costo.
MODELO = os.environ.get("MODELO", "qwen3.5:9b")
MODELO_EMBEDDINGS = os.environ.get("MODELO_EMBEDDINGS", "qwen3-embedding:4b")
# Auto-Ontology guarda vectores de 2048 dimensiones (las del embedding de NVIDIA que trae por
# defecto). qwen3-embedding:4b puede entregar ese largo, y el contador se lo pide en cada llamada.
DIMENSIONES_EMBEDDINGS = 2048
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
# Todo el tráfico al modelo pasa por un contador de tokens en este puerto, también el de
# Auto-Ontology, cuyo agente interno llama al modelo por su cuenta.
PUERTO_CONTADOR = int(os.environ.get("PUERTO_CONTADOR", "11435"))
# "none" apaga la etapa de razonamiento del modelo. Con ella, cada llamada tardaba minutos en este
# equipo y la compilación de Auto-Ontology se vencía; sin ella, la medición cabe en unos 45 minutos.
RAZONAMIENTO = os.environ.get("RAZONAMIENTO", "none")
CONTEXTO = 32768  # tokens de contexto que se le piden a Ollama: las herramientas de SLayer son largas

REPETICIONES = int(os.environ.get("REPETICIONES", "1"))
MAX_PASOS = 12            # llamadas al modelo por pregunta antes de darla por no cerrada
TIEMPO_MAX_PREGUNTA = 600  # segundos por pregunta antes de darla por no cerrada
MAX_TEXTO_HERRAMIENTA = 6000  # caracteres de cada resultado de herramienta que ve el modelo

RUTAS = ("sql", "slayer", "ontologia", "directa")
NOMBRE_RUTA = {
    "sql": "SQL directo (línea base)",
    "slayer": "Capa a mano (SLayer)",
    "ontologia": "Ontología automática (Auto-Ontology)",
    "directa": "Ontología sin agente (ask_question)",
}

# Versiones fijadas de los servidores MCP. Cada uno corre en su propio entorno.
MOTHERDUCK_MCP = "mcp-server-motherduck==1.1.1"
SLAYER = "motley-slayer==2.2.0"
AUTO_ONTOLOGY_REPO = "https://github.com/NVIDIA/auto-ontology.git"
AUTO_ONTOLOGY_COMMIT = "7070611"
AUTO_ONTOLOGY_WEB = "http://localhost:3000"
AUTO_ONTOLOGY_MCP = "http://localhost:3003/mcp"
