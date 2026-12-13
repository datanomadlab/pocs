---
termino: "Capa semántica"
titulo: "Capa semántica: definir las métricas una vez y obtener la misma cifra"
subtitulo: "Qué es una capa semántica, qué son una métrica, una dimensión y un dataset, y un ejemplo donde dos SQL escritos a mano dan 700 y 747 y la capa da 628."
descripcion: "Capa semántica explicada desde cero: las cifras del negocio escritas una sola vez, para que un tablero, una persona y un agente den el mismo número."
resumen: "Lugar donde las cifras del negocio quedan definidas una vez y desde donde todos las piden por su nombre."
categoria: "ia"
estado: borrador
generado: 2026-12-12
probado_con: "SLayer 2.2.0 (paquete motley-slayer, que trae DuckDB 1.5.6), Python 3.12, en macOS"
relacionados: "mcp, text-to-sql, ontologia, duckdb, llm"
actualizado:
substack:
---

# Capa semántica: definir las métricas una vez y obtener la misma cifra

*Qué es una capa semántica, qué son una métrica, una dimensión y un dataset, y un ejemplo donde dos SQL escritos a mano dan 700 y 747 y la capa da 628.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Capa semántica: dos preguntas distintas, una sola definición, la misma cifra](imagenes/capa-semantica.png)

## En una frase

Una capa semántica son unos archivos donde se escribe una sola vez qué significa cada cifra del negocio (qué cuenta como venta, cómo se calcula el margen), más un programa que los lee: cuando alguien pide una cifra por su nombre, el programa escribe el SQL que la calcula.

## El problema que resuelve

En la reunión del lunes, Ana, de finanzas, dice que en noviembre se vendieron 700, y Beto, del área comercial, dice 747. Los dos escribieron bien su SQL, pero sumaron cosas distintas: Ana, el precio de lista; Beto, el precio con descuento e impuesto. La definición oficial (precio menos descuento, sin impuesto) da 628 y estaba en un documento que nadie abrió.

Empeora con un agente, un programa que usa un modelo de lenguaje ([LLM](llm.md)) para decidir qué consultar: si escribe el SQL desde la pregunta ([text-to-SQL](text-to-sql.md)), adivina qué columna es "ventas" por los nombres.

Con una capa semántica, la fórmula queda en un archivo: todos piden `ventas_netas` por su nombre y, si la regla cambia, se cambia una línea.

## Las tres palabras que vas a oír siempre

- **Métrica:** una cifra con nombre y fórmula que resume muchas filas en un número, como una suma o un conteo. `ventas_netas` suma el precio de lista menos el descuento.
- **Dimensión:** aquello por lo que se corta una métrica: región, mes, segmento. En SQL, termina en el `GROUP BY`.
- **Dataset:** una tabla descrita para la capa: sus columnas, qué significa cada una para el negocio y cómo se cruza con otras tablas.

## Pruébalo en 5 minutos

El ejemplo usa SLayer 2.2.0, una capa semántica gratuita: las definiciones van en archivos YAML (texto con pares `clave: valor`) y se consultan con el comando `slayer`. La base es un archivo de [DuckDB](duckdb.md). Necesitas [uv](https://docs.astral.sh/uv/), que instala Python y sus paquetes; nada de cuentas ni modelos de lenguaje.

Paso 1: una carpeta de prueba; sigue en esta terminal hasta el final. `SLAYER_STORAGE` dice dónde guardar la capa; las otras dos variables apagan el [reporte de uso](https://docs.motley.ai/slayer/reference/usage-reporting/) anónimo que SLayer envía a sus autores. La tercera línea crea un atajo: cada vez que escribas `slayer`, uv baja la versión 2.2.0 y la corre sin instalar nada.

```bash
mkdir capa-prueba && cd capa-prueba
export SLAYER_USAGE_REPORTING=off DO_NOT_TRACK=1 SLAYER_STORAGE="$PWD/capa"
slayer() { uv run --no-project --with motley-slayer==2.2.0 slayer "$@"; }
```

Paso 2: seis ventas en el archivo `tienda.duckdb`. Descuento e impuesto van como fracción: 0.10 es 10 %. DuckDB viene incluido con SLayer, y lo que va entre `<<'EOF'` y `EOF` es un script de Python que se corre sin guardarlo en un archivo.

```bash
uv run --no-project --with motley-slayer==2.2.0 python - <<'EOF'
import duckdb
con = duckdb.connect("tienda.duckdb")
con.sql("""CREATE TABLE ventas AS SELECT * FROM (VALUES
  (1, DATE '2026-11-03', 'norte', 100.00, 0.10, 0.19),
  (2, DATE '2026-11-05', 'norte', 200.00, 0.00, 0.19),
  (3, DATE '2026-11-10', 'sur',   150.00, 0.20, 0.19),
  (4, DATE '2026-11-18', 'sur',    50.00, 0.00, 0.19),
  (5, DATE '2026-11-22', 'norte',  80.00, 0.25, 0.19),
  (6, DATE '2026-11-28', 'sur',   120.00, 0.10, 0.19)
) AS t(id, fecha, region, precio_lista, descuento, impuesto)""")
con.sql("FROM ventas").show()
EOF
```

```text
│  id   │   fecha    │ region  │ precio_lista │  descuento   │   impuesto   │
├───────┼────────────┼─────────┼──────────────┼──────────────┼──────────────┤
│     1 │ 2026-11-03 │ norte   │       100.00 │         0.10 │         0.19 │
│     2 │ 2026-11-05 │ norte   │       200.00 │         0.00 │         0.19 │
│     3 │ 2026-11-10 │ sur     │       150.00 │         0.20 │         0.19 │
...
```

Paso 3: Ana y Beto, cada uno con su SQL.

```bash
uv run --no-project --with motley-slayer==2.2.0 python - <<'EOF'
import duckdb
con = duckdb.connect("tienda.duckdb", read_only=True)
print("Ana: ", con.sql("SELECT sum(precio_lista) FROM ventas").fetchone()[0])
print("Beto:", con.sql("SELECT sum(precio_lista * (1 - descuento) * (1 + impuesto)) FROM ventas").fetchone()[0])
EOF
```

```text
Ana:  700.00
Beto: 747.320000
```

Dos cifras, ninguna oficial.

Paso 4: la capa. Primero, la conexión a la base, que SLayer llama *datasource* y nombra como el archivo: `tienda`. Después, el dataset `ventas`, en la carpeta de la capa (`capa/`, la del paso 1) que corresponde a ese datasource: `models/tienda/`.

```bash
slayer datasources create "duckdb:///$PWD/tienda.duckdb"
mkdir -p capa/models/tienda
cat > capa/models/tienda/ventas.yaml <<'EOF'
version: 32
name: ventas
data_source: tienda
description: "Una venta por fila, con su precio de lista, descuento e impuesto."
sql_table: ventas
fields:
  - {name: id, datatype: Integer, primary_key: true, description: "Número de la venta"}
  - {name: fecha, datatype: Date, description: "Fecha de la venta"}
  - {name: region, datatype: String, description: "Región: norte o sur"}
  - {name: precio_lista, datatype: Decimal, description: "Precio antes de descuento e impuesto"}
  - {name: descuento, datatype: Decimal, description: "Descuento como fracción (0.10 es 10 %)"}
  - {name: impuesto, datatype: Decimal, description: "Impuesto como fracción. No es parte de la venta"}
metrics:
  - {name: ventas_netas, expression: "sum(precio_lista * (1 - descuento))", description: "Ventas: precio de lista menos descuento, sin impuesto. Es la cifra oficial"}
  - {name: ventas_brutas, expression: "sum(precio_lista)", description: "Precio de lista antes de descuento. No es la cifra oficial"}
EOF
```

```text
Created datasource 'tienda' (duckdb).
```

En el archivo, `sql_table` es la tabla real; `fields`, sus columnas, cada una con su tipo (`datatype`), y `primary_key: true` marca la que identifica cada fila; `metrics`, las fórmulas. Cada campo va entre llaves, con sus pares separados por comas: por eso los textos van entre comillas. Cada `description` es lo que leerá quien consulte la capa, también un agente. `version: 32` es el formato de archivo de SLayer 2.2.0.

Paso 5: dos preguntas por la misma métrica: el total, como lo pediría un agente, y por región con las brutas al lado, como en un tablero. En la consulta (un texto JSON), `population` es el dataset sobre el que se pregunta, `metrics` las cifras y `dimensions` los cortes. Todo se nombra como `dataset.campo`: `ventas.region` es la columna `region` del dataset `ventas`, y `ventas.ventas_netas`, su métrica.

```bash
slayer query '{"population": "ventas", "metrics": ["ventas.ventas_netas"]}'
slayer query '{"population": "ventas", "metrics": ["ventas.ventas_netas", "ventas.ventas_brutas"], "dimensions": ["ventas.region"]}'
```

```text
ventas.ventas_netas
-------------------
628.0

ventas.region | ventas.ventas_netas | ventas.ventas_brutas
------------- | ------------------- | --------------------
norte | 350.0 | 380.0
sur | 278.0 | 320.0
```

Norte y sur suman 628, igual que el total. Las brutas suman 700, la cifra de Ana, con un nombre que dice que no es la oficial.

Paso 6: el SQL que escribió la capa, sin correrlo.

```bash
slayer query '{"population": "ventas", "metrics": ["ventas.ventas_netas"], "dimensions": ["ventas.region"]}' --dry-run
```

```text
SELECT
  ventas.region AS "ventas.region",
  CAST(SUM(ventas.precio_lista * (
    1 - ventas.descuento
  )) AS DOUBLE) AS "ventas.ventas_netas"
FROM ventas AS ventas
GROUP BY
  ventas.region
ORDER BY
  "ventas.region" ASC
```

La fórmula salió del archivo YAML; nadie la volvió a escribir.

Paso 7: dejar la máquina como estaba.

```bash
cd .. && rm -rf capa-prueba
unset -f slayer && unset SLAYER_USAGE_REPORTING DO_NOT_TRACK SLAYER_STORAGE
```

SLayer no dejó archivos fuera de la carpeta; uv guarda los paquetes en su caché (`uv cache clean` la vacía).

## Dónde lo vas a ver en el Lab

- [Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? Compara tres servidores [MCP](mcp.md), la forma estándar en que un agente usa herramientas externas: uno le deja escribir SQL sobre las tablas, otro le da una ontología generada sola y el tercero, una capa escrita a mano con SLayer 2.2.0, con métricas como `ventas_netas`, `margen` y `clientes_activos`. Seis de las 30 preguntas son trampas de definición: ventas netas o brutas, margen, cliente activo. El veredicto está pendiente.

## Errores típicos cuando partes

- **Una coma sin comillas en una descripción.** `description: Región, norte o sur` deja la descripción en "Región", y SLayer solo avisa:

  ```text
  warning: stored dataset 'ventas' carried keys SLayer does not read, dropped on load: fields[2].norte o sur
  ```

  Pon cada descripción entre comillas dobles.

- **Escribir la ruta corta.** Con `duckdb:///tienda.duckdb`, sin `$PWD`, la ruta depende de la carpeta donde estás, y desde otra la base no aparece:

  ```text
  Error: DatabaseUnavailable: Datasource 'tienda': its database file 'tienda.duckdb' does not exist.
  ```

  Por eso el paso 4 usa la ruta completa.

- **Creer que la capa prohíbe sumar mal.** En una consulta también se puede escribir una fórmula en vez de una métrica, y da la cifra de Ana:

  ```bash
  slayer query '{"population": "ventas", "metrics": ["sum(ventas.precio_lista)"]}'
  ```

  ```text
  ventas.precio_lista_sum
  -----------------------
  700.0
  ```

  Ocultar la columna (`hidden: true`) no lo impide. La capa ofrece la definición, no obliga a usarla: por eso las descripciones dicen cuál es la oficial.

- **Pedir una métrica con otro nombre.** La capa no adivina; responde con lo que sí existe:

  ```text
  Error: UnknownReferenceError: Cannot resolve reference 'ventas.ventas'. [...] saved metrics: ['ventas_netas', 'ventas_brutas']. Did you mean 'ventas_netas'?
  ```

## Lo que suele confundirse

**Capa semántica y una vista SQL.** Una vista (`CREATE VIEW`) guarda una consulta fija, con sus cortes elegidos. La capa guarda la fórmula y arma una consulta para cada combinación de dimensiones.

**Capa semántica y [ontología](ontologia.md).** La capa define cifras y cálculos sobre tablas; una ontología describe los conceptos del negocio y cómo se relacionan. En el experimento 04, la ontología la genera un programa a partir de las tablas; la capa, una persona.

## Cuándo no usarlo

- Para una pregunta suelta, o pocas métricas en un solo tablero: SQL directo o una vista.
- Si nadie va a mantener las definiciones: una capa desactualizada entrega una cifra equivocada con nombre oficial.
- Si tu equipo ya usa dbt (una herramienta para transformar datos con SQL) y su Semantic Layer: cumple el mismo papel.

## Para seguir aprendiendo

- [Documentación de SLayer](https://docs.motley.ai/slayer/): guías y referencia.
- [Datasets en SLayer](https://docs.motley.ai/slayer/concepts/datasets/): cómo se escriben campos, métricas y cruces entre tablas.
- [dbt Semantic Layer](https://docs.getdbt.com/docs/use-dbt-semantic-layer/dbt-sl): la capa semántica de dbt, para comparar.

## Sigue con

- [MCP](mcp.md): cómo llega el agente a la capa.
- [Text-to-SQL](text-to-sql.md): que el modelo escriba el SQL.
- [Ontología](ontologia.md): otra de las rutas del experimento 04.
- [DuckDB](duckdb.md): la base debajo de la capa.
- [LLM](llm.md): el modelo de lenguaje que pregunta.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 12 de diciembre de 2026 y las salidas que ves son las reales.*
