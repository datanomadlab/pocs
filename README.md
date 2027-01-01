# Experimentos de Data Nomad Lab

Cada carpeta numerada es un experimento: una herramienta de datos o IA puesta a trabajar en un caso real, con su código, sus números y un veredicto. Se publican en [datanomadlab.substack.com](https://datanomadlab.substack.com) y se resumen en [datanomadlab.com](https://www.datanomadlab.com).

## Experimentos

| # | Experimento | Pregunta | Estado | Veredicto |
|---|---|---|---|---|
| 01 | [Lakehouse de bolsillo](01-lakehouse-de-bolsillo/) | ¿Cuánto se ahorra si saco la analítica de BigQuery y la llevo a Iceberg y DuckDB sobre un bucket? | Publicado | Depende |
| 02 | [Stream a pantallas en vivo](02-stream-a-pantallas-en-vivo/) | ¿Herramientas listas o consumidor propio para llevar 10.000 eventos por segundo a pantallas en vivo? | Publicado | Depende |
| 03 | [Pipeline de USD 5 al mes](03-pipeline-de-usd-5-al-mes/) | ¿Se puede operar un ELT serio para una pyme por menos de USD 5 al mes, sin herramientas de pago? | Publicado | No todavía |
| 04 | [Agente de datos con MCP](04-agente-de-datos-con-mcp/) | ¿Puede un agente responder preguntas de negocio sobre un warehouse sin inventar cifras? | En construcción | No todavía |
| 05 | [Iceberg ya ganó, ¿y DuckLake?](05-iceberg-ya-gano-y-ducklake/) | Si los datos llegan de a pocas filas, ¿DuckLake evita los archivos chicos que deja Iceberg, y cuánto mantenimiento ahorra? | En construcción | Depende |
| 06 | [Un data catalog para todos, versión 2027](06-un-data-catalog-para-todos-version-2027/) | ¿Puede un solo catálogo abierto darles las mismas tablas, los mismos permisos y las mismas definiciones a tres motores y a un agente de IA? | En construcción | Depende |

Los veredictos posibles son tres: **Lo usaría**, **Depende** y **No todavía**.

## Pruebas cortas

Una herramienta nueva, una pregunta y una cifra. Son primeras impresiones: no llevan número ni veredicto.

| Prueba | Pregunta | Cierre |
|---|---|---|
| [dux, con el Wi-Fi apagado](pruebas/dux-con-el-wifi-apagado/) | Con el mismo modelo del 04, ¿inventa menos que un agente propio? | La sigo mirando |
| [Cinco modelos, las mismas 12 preguntas](pruebas/cinco-modelos-doce-preguntas/) | ¿Inventa el agente o inventa el modelo chico? | Pasa a un caso |
| [NuExtract3, con la foto de 10 recibos](pruebas/nuextract3-diez-recibos/) | ¿Cuántos campos saca bien, sin que los recibos salgan del Mac? | La sigo mirando |

Si un experimento nombra una herramienta que no conoces, su explicación está en [datanomadlab.substack.com](https://datanomadlab.substack.com).

## Cómo correr uno

Cada carpeta trae su README con la pregunta, el diagrama, los resultados y cuándo sí y cuándo no. Desde la carpeta:

```bash
make setup     # instala lo necesario
make demo      # corre el experimento y escribe docs/resultados.md
make test      # pruebas
make destroy   # borra lo que creó
```

## Reglas

1. Una pregunta por experimento. Si no cabe en una frase, es demasiado grande.
2. Datos públicos y cuentas propias. El dataset se descarga con un script; no se sube al repo.
3. `make demo` corre en una máquina limpia y `make destroy` no deja nada cobrando en la nube.
4. Cada número dice de dónde viene: **medido** (salió de correr el código), **estimado** (calculado sobre los datos con reglas públicas), **simulado** (el código de un servicio corrido en local, sin la cuenta: comprueba que funciona y qué daría, no cuánto tarda ni cuánto cobra) o **modelo** (proyección con supuestos escritos).
5. El veredicto se escribe aunque sea "no todavía".

## Archivo

Experimentos anteriores a la numeración (2025). Se conservan como referencia; no siguen la estructura de arriba.

| Carpeta | Tema |
|---|---|
| [asist-poc](asist-poc/) | Preguntas en lenguaje natural a SQL con un modelo local y DuckDB |
| [dbtbetweenbbdds](dbtbetweenbbdds/) | Mover datos entre bases con dbt |
| [dbtpsql](dbtpsql/) | dbt sobre Postgres |
| [duckdbpoc](duckdbpoc/) | Metabase leyendo DuckDB |
| [etl1](etl1/) | ETL con PySpark de Postgres a MySQL |
| [kafkainfluxmetabase](kafkainfluxmetabase/) | Kafka, InfluxDB y Metabase |
| [psqlpower](psqlpower/) | Postgres con extensiones |
| [psqlvector](psqlvector/) | Búsqueda semántica con pgvector |
| [ragwith](ragwith/) | RAG con DuckDB |
| [rustpoc](rustpoc/) | ETL en Rust (Polars, Rayon) comparado con pandas y Spark |
| [session2](session2/) | Ventanas de sesión con Flink |
| [space](space/) | Análisis de lanzamientos espaciales |
