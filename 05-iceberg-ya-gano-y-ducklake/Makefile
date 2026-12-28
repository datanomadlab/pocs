.PHONY: setup demo vivo reporte test destroy
export PYTHONPATH := src
export PYTHONUNBUFFERED := 1
# Lo que cambies en .env (ver .env.example) llega al experimento.
-include .env
export

setup:    ## instala dependencias (requiere uv y Docker: https://docs.astral.sh/uv/)
	uv sync

demo:     ## descarga los datos, levanta los servicios, mide las cuatro columnas, escribe docs/resultados.md y muestra el resumen
	$$(command -v caffeinate >/dev/null && echo caffeinate -i) uv run python -m lagos demo

vivo:     ## una hora de inserts de una fila en Iceberg y DuckLake, contando los archivos en vivo (menos de un minuto)
	uv run python -m lagos vivo

reporte:  ## vuelve a escribir el reporte desde la última medición, sin medir de nuevo
	uv run python -m lagos reporte

test:
	uv run pytest

destroy:  ## baja los servicios y borra sus volúmenes y data/. Nada corre en la nube
	uv run python -m lagos destruir
