.PHONY: setup demo catalogo preguntar reporte tabla sueldos pregunta test destroy
export PYTHONPATH := src

setup:     ## instala dependencias (requiere uv: https://docs.astral.sh/uv/) y baja las imágenes y el modelo
	uv sync
	docker compose --profile salida pull --quiet
	ollama pull $${MODELO:-qwen3.5:9b}

demo:      ## corre el experimento completo, escribe docs/resultados.md y muestra el resumen
	uv run python -m catalogo demo

catalogo:  ## solo motores, permisos, caída y salida: no necesita el modelo
	uv run python -m catalogo preparar
	uv run python -m catalogo catalogo
	uv run python -m catalogo sin-clave

preguntar: ## solo las preguntas al agente; si se cortó, retoma donde quedó
	uv run python -m catalogo preguntar

reporte:   ## vuelve a escribir el reporte desde la medición guardada
	uv run python -m catalogo reporte

tabla:     ## en vivo: una tabla que crea Spark, cambia Trino y lee DuckDB
	@uv run python -m catalogo.en_vivo tabla

sueldos:   ## en vivo: el agente intenta leer los sueldos
	@uv run python -m catalogo.en_vivo sueldos

pregunta:  ## en vivo: una pregunta sin y con definiciones; make pregunta P=T01
	@uv run python -m catalogo.en_vivo pregunta $(P)

test:
	uv run pytest

destroy:   ## borra los contenedores, las tablas y data/
	uv run python -m catalogo destruir
