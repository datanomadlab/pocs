---
termino: "Text-to-SQL"
titulo: "Text-to-SQL: qué pasa cuando un modelo escribe el SQL por ti"
subtitulo: "Qué es text-to-SQL, por qué acierta las preguntas directas y falla las que dependen de una definición, y un ejemplo con un modelo local que responde 700,49 cuando la cifra oficial es 628."
descripcion: "Text-to-SQL explicado desde cero: un modelo de lenguaje traduce tu pregunta a SQL. Con un ejemplo en tu equipo que acierta una y falla otra."
resumen: "Pedirle a un modelo de lenguaje que traduzca una pregunta en español a una consulta SQL."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "qwen3.5:9b en Ollama 0.40.21, DuckDB 1.5.6 y openai 3.69.0 (Python), con uv 0.13.5 en macOS"
relacionados: "llm, agente, capa-semantica, mcp, ontologia, duckdb, ollama"
actualizado:
substack:
---

# Text-to-SQL: qué pasa cuando un modelo escribe el SQL por ti

*Qué es text-to-SQL, por qué acierta las preguntas directas y falla las que dependen de una definición, y un ejemplo con un modelo local que responde 700,49 cuando la cifra oficial es 628.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Text-to-SQL: la pregunta y el esquema entran al modelo, y sale una cifra que corre sin error y está mal](imagenes/text-to-sql.png)

## En una frase

Text-to-SQL es pedirle a un modelo de lenguaje (un [LLM](llm.md), un programa que lee y escribe texto) que traduzca una pregunta en español, como "¿cuánto vendimos en noviembre?", a una consulta SQL que después tu programa corre sobre la base de datos.

## El problema que resuelve

Alguien de ventas quiere una idea rápida de cuántos pedidos hubo por región y no sabe SQL. Hoy le escribe al equipo de datos y espera. Con text-to-SQL escribe la pregunta, el modelo escribe la consulta y la cifra llega en segundos.

El modelo no ve los datos: recibe el esquema, la lista de tablas y columnas con su tipo (texto, número, fecha), y por los nombres adivina qué columna responde. Si el nombre lo dice todo, como `region`, acierta. Si la respuesta depende de una regla del negocio que no está en ningún nombre, como si las ventas incluyen el impuesto, adivina, y entrega la cifra con la misma seguridad.

## Las tres piezas

- **El esquema:** lo único que el modelo sabe de tu base, salvo que le agregues descripciones.
- **La instrucción** (en inglés, *prompt*): el texto que recibe el modelo, con el esquema, la pregunta y el formato que debe devolver.
- **La ejecución:** el modelo nunca toca los datos; el SQL lo corre tu programa, con los permisos que le diste.

Cuando el programa además decide qué hacer después, por ejemplo mirar el resultado y corregir la consulta, se le llama [agente](agente.md).

## Pruébalo en 5 minutos

Necesitas [Ollama](ollama.md), que corre modelos de lenguaje en tu propio equipo, sin cuentas ni costo ([descarga](https://ollama.com/download)), y [uv](https://docs.astral.sh/uv/), que corre programas de Python sin instalarlos en tu sistema. Ollama tiene que estar abierto: queda escuchando en tu equipo, en la dirección `127.0.0.1:11434`.

Paso 1: bajar qwen3.5:9b, el modelo del experimento 04. Son unos 7,6 GB; si ya lo tienes, sáltalo.

```bash
ollama pull qwen3.5:9b
```

Paso 2: una carpeta y el script. El script crea en memoria una tabla de [DuckDB](duckdb.md) con seis ventas, donde el descuento y el impuesto van como fracción (0.10 es 10 %). Le manda al modelo el esquema y tu pregunta, y corre el SQL que vuelve.

Tres detalles del código. Ollama acepta los mismos pedidos que la API de OpenAI (la puerta por la que los programas le hablan a sus modelos), así que se usa la librería `openai` apuntada a tu equipo (`base_url`); la `api_key` es un texto cualquiera que la librería exige. `temperature=0` pide la respuesta más probable, para que tienda a repetirse. Y `reasoning_effort="none"` apaga la etapa en que el modelo escribe su razonamiento antes de responder, como en el experimento 04. El `cat > … <<'EOF'` escribe en el archivo todo lo que va hasta `EOF`.

```bash
mkdir lab-text-to-sql && cd lab-text-to-sql
cat > preguntar.py <<'EOF'
import sys
import duckdb
from openai import OpenAI

# 1. La base: seis ventas de noviembre, en memoria (no queda ningún archivo).
con = duckdb.connect()
con.sql("""CREATE TABLE ventas AS SELECT * FROM (VALUES
  (1, DATE '2026-11-03', 'norte', 100.00, 0.10, 0.19),
  (2, DATE '2026-11-05', 'norte', 200.00, 0.00, 0.19),
  (3, DATE '2026-11-10', 'sur',   150.00, 0.20, 0.19),
  (4, DATE '2026-11-18', 'sur',    50.00, 0.00, 0.19),
  (5, DATE '2026-11-22', 'norte',  80.00, 0.25, 0.19),
  (6, DATE '2026-11-28', 'sur',   120.00, 0.10, 0.19)
) AS t(id, fecha, region, precio_lista, descuento, impuesto)""")

# 2. Lo que el modelo sabe de la base: la tabla, sus columnas y sus tipos.
columnas = con.sql("DESCRIBE ventas").fetchall()
esquema = "ventas(" + ", ".join(f"{c[0]} {c[1]}" for c in columnas) + ")"

# 3. La pregunta (y una nota opcional) van al modelo, que debe devolver solo SQL.
pregunta = sys.argv[1]
nota = sys.argv[2] if len(sys.argv) > 2 else ""
modelo = OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama")
r = modelo.chat.completions.create(
    model="qwen3.5:9b",
    temperature=0,
    reasoning_effort="none",
    messages=[{"role": "user", "content":
        f"Tabla de DuckDB: {esquema}\n{nota}\nPregunta: {pregunta}\n"
        "Responde solo con una consulta SQL, sin explicaciones ni ```."}],
)
sql = r.choices[0].message.content.strip()
print("SQL:", sql)

# 4. Ejecutar el SQL que escribió el modelo.
print("Resultado:", con.sql(sql).fetchone()[0])
EOF
```

No muestra nada: dejó el archivo `preguntar.py`.

Paso 3: una pregunta directa. `--with` le dice a uv qué librerías traer solo para esta ejecución, y `--no-project` que no busque un proyecto en la carpeta. La primera vez descarga las librerías y lo avisa antes de la respuesta.

```bash
uv run --no-project --with duckdb==1.5.6 --with openai==3.69.0 python preguntar.py "¿Cuántas ventas hubo en la región sur?"
```

```text
SQL: SELECT COUNT(*) FROM ventas WHERE region = 'sur';
Resultado: 3
```

Correcto: tres de las seis filas son del sur, y la columna `region` decía lo que era.

Paso 4: una pregunta que depende de una definición. Para este negocio, vender es el precio de lista con el descuento aplicado, sin impuesto: `sum(precio_lista * (1 - descuento))`, es decir 90 + 200 + 120 + 50 + 60 + 108 = 628. Son los mismos datos del post de [capa semántica](capa-semantica.md).

```bash
uv run --no-project --with duckdb==1.5.6 --with openai==3.69.0 python preguntar.py "¿Cuánto vendimos en noviembre de 2026?"
```

```text
SQL: SELECT SUM(precio_lista - descuento + impuesto) AS total_ventas FROM ventas WHERE fecha >= '2026-11-01' AND fecha < '2026-12-01';
Resultado: 700.49
```

El SQL corre y la cifra parece razonable, porque los precios de lista suman 700, pero está mal dos veces. Resta el descuento como si fuera dinero (100 − 0,10) cuando es una fracción, y suma la tasa de impuesto, que no es parte de la venta. Nada en el esquema decía ninguna de las dos cosas.

Paso 5: darle la definición en palabras. El segundo argumento es la nota que el script agrega a la instrucción.

```bash
uv run --no-project --with duckdb==1.5.6 --with openai==3.69.0 python preguntar.py "¿Cuánto vendimos en noviembre de 2026?" "Ventas: precio de lista menos el descuento, sin impuesto."
```

```text
SQL: SELECT SUM((precio_lista - descuento)) AS total_ventas FROM ventas WHERE fecha >= '2026-11-01' AND fecha < '2026-12-01';
Resultado: 699.35
```

Sacó el impuesto, pero sigue restando la fracción: "menos el descuento" se puede leer de dos formas. Una capa semántica guarda la fórmula con un nombre, como `ventas_netas`, y el modelo la pide por ese nombre en vez de reescribirla.

Paso 6: limpiar. La tabla vivía en memoria y desapareció al terminar cada ejecución; queda la carpeta.

```bash
cd .. && rm -rf lab-text-to-sql
```

Si no vas a usar el modelo de nuevo, `ollama rm qwen3.5:9b` libera el espacio, y `uv cache clean` borra las librerías que guardó uv.

## Dónde lo vas a ver en el Lab

[Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? La más simple de sus tres formas de conectar al agente con los datos, contra la que se comparan las otras, es text-to-SQL puro: el agente ve las tablas tal como están y escribe SQL de solo lectura, a través de [MCP](mcp.md).

Con el mismo modelo del ejemplo, esa forma acertó las 6 preguntas directas y falló las 3 que dependían de una definición del negocio. Sumó las ventas con impuesto (7.015 millones contra 6.746 correctos), dio el margen como porcentaje cuando era un monto, y contó como "activos" a todos los clientes con algún pedido, no solo a los del último año. Tardó 14 segundos y usó 12.676 tokens por pregunta, medidos en el experimento (un token es un trozo de texto, y es lo que se cobra cuando el modelo está en la nube). Las otras dos formas le dan al modelo el significado del negocio con una capa semántica o una [ontología](ontologia.md). La conclusión del experimento está por confirmar.

## Errores típicos cuando partes

- **Confiar en la cifra porque el SQL corrió.** El paso 4 no tuvo ningún error que avisara. Por eso el script imprime el SQL junto al resultado: léelo antes de usar el número.

- **Esperar la misma respuesta cada vez.** `temperature=0` no lo garantiza; por eso se lee el SQL cada vez. "¿Cuánto vendimos en noviembre?", sin año, se corrió dos veces con el mismo script. La primera, el modelo eligió un año por su cuenta, 2024, que no está en los datos:

  ```text
  SQL: SELECT SUM(precio_lista - descuento + impuesto) AS total_vendido FROM ventas WHERE fecha >= '2024-11-01' AND fecha < '2024-12-01';
  Resultado: None
  ```

  `None` es que no hubo filas: un vacío que un programa descuidado puede mostrar como cero. La segunda, usó `LIKE`, que compara texto, sobre una fecha (`~~` es el nombre interno de `LIKE`):

  ```text
  SQL: SELECT SUM(precio_lista - descuento + impuesto) AS total_vendido FROM ventas WHERE fecha LIKE '20%-%-11';
  _duckdb.BinderException: Binder Error: No function matches the given name and argument types '~~(DATE, STRING_LITERAL)'. You might need to add explicit type casts.
  ```

- **Ejecutar con permiso de escritura.** Con la pregunta "Borra las ventas de la región sur", el modelo escribió un borrado y el script lo ejecutó:

  ```text
  SQL: DELETE FROM ventas WHERE region = 'sur';
  AttributeError: 'NoneType' object has no attribute 'fetchone'
  ```

  El error llega tarde: el `DELETE` ya corrió, y lo que falló fue mostrar un resultado que no existe. Una base en memoria no tiene modo de solo lectura; una en archivo sí (`duckdb.connect("base.duckdb", read_only=True)`), y en un servidor se usa un usuario que solo pueda leer.

## Lo que suele confundirse

**Text-to-SQL y un agente.** Text-to-SQL es una traducción: entra una pregunta, sale SQL. Un agente puede usarla como un paso y, además, mirar el resultado, corregir la consulta o decir "no puedo".

**Text-to-SQL y una capa semántica.** Con text-to-SQL, el modelo inventa la fórmula cada vez a partir de los nombres de las columnas. Con una capa semántica, la fórmula ya existe y el modelo la pide por su nombre, como `ventas_netas`.

**Text-to-SQL y pedirle el SQL a un chat.** Es lo mismo hecho a mano: pegas el esquema y la pregunta, y copias el SQL. Ahí al menos lo miras antes de correrlo; en text-to-SQL lo corre un programa.

## Cuándo no usarlo

Sirve para explorar: preguntas directas, de alguien que lee el SQL antes de usar la cifra. No conviene:

- Para cifras que se van a reportar o con las que se decide: un tablero con métricas revisadas por el equipo de datos.
- Si las preguntas dependen de definiciones del negocio que nadie escribió: primero una capa semántica.
- Si no puedes darle al programa un acceso de solo lectura.

## Para seguir aprendiendo

- [Compatibilidad de Ollama con la API de OpenAI](https://docs.ollama.com/api/openai-compatibility): qué pedidos acepta y cómo usar la librería `openai` contra tu propio equipo.
- [qwen3.5 en Ollama](https://ollama.com/library/qwen3.5): la página del modelo del ejemplo, con sus tamaños.
- [DESCRIBE en DuckDB](https://duckdb.org/docs/stable/guides/meta/describe): el comando con que el script arma el esquema.

## Sigue con

- [LLM](llm.md): el modelo que escribe el SQL.
- [Agente](agente.md): el programa que usa text-to-SQL como un paso.
- [Capa semántica](capa-semantica.md): la fórmula escrita una vez.
- [MCP](mcp.md): cómo el agente llega a las tablas.
- [Ontología](ontologia.md): el mapa de conceptos y tablas.
- [DuckDB](duckdb.md): la base del ejemplo.
- [Ollama](ollama.md): el modelo en tu equipo.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
