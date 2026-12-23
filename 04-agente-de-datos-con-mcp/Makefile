P ?= T01

.PHONY: setup modelos demo medir reporte pregunta test destroy
export PYTHONPATH := src
export PYTHONUNBUFFERED := 1

setup:    ## instala dependencias y baja los modelos (requiere uv, Docker y Ollama)
	uv sync
	$(MAKE) modelos

modelos:  ## baja el modelo que se pone a prueba y el de embeddings que usa Auto-Ontology
	ollama pull $${MODELO:-qwen3.5:9b}
	ollama pull $${MODELO_EMBEDDINGS:-qwen3-embedding:4b}

demo:     ## genera el data warehouse, prepara las tres rutas, hace las 48 preguntas, escribe docs/resultados.md y muestra el resumen
	$$(command -v caffeinate >/dev/null && echo caffeinate -i) uv run python -m agente demo

medir:    ## solo las preguntas que falten (retoma una medición cortada)
	uv run python -m agente medir

reporte:  ## vuelve a escribir el reporte desde las respuestas guardadas, sin preguntar de nuevo
	uv run python -m agente reporte

pregunta: ## una pregunta en las tres rutas y el control, en vivo: make pregunta P=T01
	uv run python -m agente pregunta $(P)

test:
	uv run pytest

destroy:  ## borra los servicios de Auto-Ontology, sus volúmenes y data/. En la nube no se crea nada
	uv run python -m agente destruir
