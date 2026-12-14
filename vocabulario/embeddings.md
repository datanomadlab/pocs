---
termino: "Embeddings"
titulo: "Embeddings: buscar textos por su tema, aunque no compartan palabras"
subtitulo: "Qué es un embedding, cómo se mide el parecido entre dos textos y un ejemplo con un modelo local donde «ventas de Europa» queda cerca de «ingresos europeos» sin compartir una sola palabra."
descripcion: "Embeddings explicados desde cero: un texto convertido en una lista de números para buscar por parecido de significado. Con un ejemplo en tu equipo."
resumen: "Un texto convertido en una lista de números, para buscar por parecido de significado y no por palabras."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "qwen3-embedding:4b en Ollama 0.40.21, Python 3.12 (solo librería estándar) con uv 0.13.5, y pgvector/pgvector:pg17 en Docker, en macOS"
relacionados: "ontologia, llm, ollama, postgres, text-to-sql"
actualizado:
substack:
---

# Embeddings: buscar textos por su tema, aunque no compartan palabras

*Qué es un embedding, cómo se mide el parecido entre dos textos y un ejemplo con un modelo local donde «ventas de Europa» queda cerca de «ingresos europeos» sin compartir una sola palabra.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Embeddings: cada frase pasa por un modelo, sale como una lista de números y se compara con las demás](imagenes/embeddings.png)

## En una frase

Un embedding es un texto convertido en una lista larga de números por un modelo entrenado para eso, de forma que dos textos que significan algo parecido quedan con listas parecidas, aunque no compartan palabras. "Parecido" aquí es "del mismo tema": también quedan cerca textos que hablan de lo mismo sin decir lo mismo, como verás en el ejemplo.

## El problema que resuelve

Tienes una lista de tus tablas con la descripción de cada una, y alguien busca "ventas de Europa". La tabla que sirve se describe como "ingresos europeos por pedido". Un `WHERE descripcion LIKE '%ventas%'` no la encuentra: ninguna palabra coincide. Una lista de sinónimos escrita a mano nunca tendrá todas las formas de preguntar.

Con embeddings conviertes en números cada descripción y también la búsqueda, y comparas números en vez de palabras: lo más parecido aparece primero.

## Las tres palabras que vas a oír siempre

- **Vector:** la lista de números que representa al texto. "Embedding" y "vector" se usan casi como sinónimos.
- **Dimensiones:** cuántos números tiene cada vector. Las fija el modelo: el del ejemplo entrega 2.560, y algunos modelos permiten pedir menos.
- **Similitud coseno:** la forma más común de comparar dos vectores. Piensa en cada vector como una flecha: el coseno mide si apuntan al mismo lado. Más cerca de 1, más parecidos. Su contrario es la **distancia**: más chica, más parecidos.

El modelo que produce los vectores lee texto como un [LLM](llm.md), pero no escribe: solo devuelve números.

## Pruébalo en 5 minutos

Necesitas [Ollama](ollama.md), que corre modelos en tu propio equipo, sin cuentas ni costo ([descarga](https://ollama.com/download)). Tiene que estar abierto: el script le habla en `127.0.0.1:11434`, su dirección en tu equipo, y si está cerrado termina con un error de conexión. También [uv](https://docs.astral.sh/uv/), que trae Python sin instalarlo en tu sistema; el script no usa librerías externas.

Paso 1: bajar el modelo de embeddings del experimento 04, qwen3-embedding:4b. Son unos 2,5 GB; si ya lo tienes, sáltalo.

```bash
ollama pull qwen3-embedding:4b
```

Paso 2: una carpeta y el script. Le pide a Ollama un vector por cada una de cinco frases, muestra cuántos números tiene cada uno y compara la primera frase con las otras cuatro. El pedido va en JSON, un formato de texto que los programas leen fácil. El `cat > … <<'EOF'` escribe en el archivo todo lo que va hasta `EOF`.

```bash
mkdir lab-embeddings && cd lab-embeddings
cat > parecido.py <<'EOF'
import json
import math
import sys
import urllib.request

FRASES = [
    "ventas de Europa",
    "ingresos europeos",
    "facturación en Alemania y Francia",
    "ventas de Asia",
    "satisfacción de clientes",
]


# 1. Pedirle a Ollama un vector por frase (y, si se indica, de qué largo).
def vectores(textos):
    pedido = {"model": "qwen3-embedding:4b", "input": textos}
    if len(sys.argv) > 1:
        pedido["dimensions"] = int(sys.argv[1])
    datos = json.dumps(pedido).encode()
    respuesta = urllib.request.urlopen("http://127.0.0.1:11434/api/embed", datos)
    return json.load(respuesta)["embeddings"]


# 2. Similitud coseno: 1 es "apuntan al mismo lado"; cuanto más baja, menos se parecen.
def coseno(a, b):
    producto = sum(x * y for x, y in zip(a, b))
    return producto / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


vs = vectores(FRASES)
print(f"Cada frase es una lista de {len(vs[0])} números. Los primeros 4 de la primera:")
print([round(x, 4) for x in vs[0][:4]])

# 3. Comparar la primera frase con las demás, de la más parecida a la menos.
print(f'\nParecido con "{FRASES[0]}":')
for frase, v in sorted(zip(FRASES[1:], vs[1:]), key=lambda p: -coseno(vs[0], p[1])):
    print(f"  {coseno(vs[0], v):.3f}  {frase}")
EOF
```

No muestra nada: dejó el archivo `parecido.py`.

Paso 3: correrlo. `--no-project` le dice a uv que no busque un proyecto en la carpeta.

```bash
uv run --no-project python parecido.py
```

```text
Cada frase es una lista de 2560 números. Los primeros 4 de la primera:
[0.0001, 0.0383, 0.0235, 0.008]

Parecido con "ventas de Europa":
  0.809  ingresos europeos
  0.805  ventas de Asia
  0.675  facturación en Alemania y Francia
  0.521  satisfacción de clientes
```

Uno por uno, los 2.560 números no le dicen nada a una persona; juntos sí. "Ingresos europeos" quedó arriba sin compartir palabras con "ventas de Europa", y "satisfacción de clientes", que habla de otra cosa, quedó última. Pero "ventas de Asia" quedó casi empatada, porque también habla de ventas por región: parecido de tema, no que digan lo mismo.

Paso 4: pedir vectores más cortos. Menos números ocupan menos espacio y se comparan más rápido, y a veces la base donde se guardan exige un largo fijo: el experimento 04 los necesitaba de 2.048. El argumento le pide eso al modelo.

```bash
uv run --no-project python parecido.py 2048
```

```text
Cada frase es una lista de 2048 números. Los primeros 4 de la primera:
[0.0001, 0.0424, 0.0261, 0.0088]

Parecido con "ventas de Europa":
  0.814  ventas de Asia
  0.809  ingresos europeos
  0.688  facturación en Alemania y Francia
  0.540  satisfacción de clientes
```

Con 2.048 números el vector guarda menos detalle, y el primer lugar cambió: "ventas de Asia" pasó a "ingresos europeos".

Paso 5: limpiar.

```bash
cd .. && rm -rf lab-embeddings
```

Si no vas a usar el modelo de nuevo, `ollama rm qwen3-embedding:4b` libera el espacio.

## Dónde lo vas a ver en el Lab

- [Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? Una de sus rutas usa Auto-Ontology, una herramienta de NVIDIA que arma sola un mapa de los conceptos del negocio, una [ontología](ontologia.md). Guarda sus embeddings en [Postgres](postgres.md) con pgvector, una extensión que le agrega vectores y búsqueda por parecido, en una columna de 2.048 dimensiones fijas. Por eso se usó qwen3-embedding:4b pidiendo 2.048, como en el paso 4. Antes de responder, su herramienta `check_answerable` compara por distancia entre vectores la pregunta con el mapa, para decir si está cubierta.
- [psqlvector](../psqlvector/) y [ragwith](../ragwith/), entre los experimentos antiguos: búsqueda de productos por parecido con pgvector, y un asistente que busca los trozos de documento más parecidos a la pregunta antes de pasárselos a un modelo de lenguaje.

## Errores típicos cuando partes

- **Tomar "parecido" por "igual".** En el paso 3, "ventas de Asia" quedó a 0,004 de "ingresos europeos". Si tu programa toma el primer resultado sin mirar, puede responder sobre Asia cuando te preguntaron por Europa.

- **Guardar vectores de un largo que la base no acepta.** En pgvector, cada columna de vectores se crea con un largo fijo. Si a una de 2.048 le llega un vector de 1.024, lo rechaza:

  ```text
  ERROR:  expected 2048 dimensions, not 1024
  ```

  En el experimento 04, el primer modelo probado daba 1.024 y la compilación de la ontología fallaba sin explicar por qué. Antes de guardar, revisa cuántos números entrega tu modelo (el script lo imprime en la primera línea) y crea la columna de ese largo.

- **Llevarte un umbral de un modelo a otro.** Es común decidir "sobre 0,6 es relevante". Cambiando en el script `qwen3-embedding:4b` por otro modelo de la misma familia, `qwen3-embedding:0.6b`, todo sube:

  ```text
  Parecido con "ventas de Europa":
    0.863  ingresos europeos
    0.851  ventas de Asia
    0.794  facturación en Alemania y Francia
    0.593  satisfacción de clientes
  ```

  "Satisfacción de clientes" pasó de 0,521 a 0,593. Los puntajes solo se comparan dentro de un mismo modelo: si lo cambias, vuelve a probar el umbral y vuelve a convertir todo lo que tenías guardado.

## Lo que suele confundirse

**Embeddings y búsqueda por palabras.** `LIKE` o una búsqueda de texto completo encuentran palabras. Los embeddings encuentran temas, aunque cambien las palabras, y a veces traen algo del mismo tema que no es lo que buscabas.

**El modelo de embeddings y un [LLM](llm.md).** Muchas aplicaciones usan los dos: el de embeddings encuentra lo relevante y el LLM lo lee y escribe la respuesta.

**Embeddings y base vectorial.** El embedding es el vector; la base vectorial, como pgvector, es dónde se guardan millones de ellos y cómo se busca rápido el más cercano. Con cinco frases, como en el ejemplo, alcanza con una lista dentro del propio script.

## Cuándo no usarlo

- Para buscar un dato exacto, como un número de pedido o un código de producto: un `WHERE` lo encuentra siempre y sin dudas.
- Para cifras: los embeddings ayudan a encontrar la tabla, no a sumar. Eso sigue siendo SQL.
- Con un vocabulario chico y conocido: una lista de sinónimos escrita a mano, como en el post de [ontología](ontologia.md), es más predecible.

## Para seguir aprendiendo

- [Referencia de /api/embed](https://docs.ollama.com/api/embed): los campos del pedido que usa el script, incluido `dimensions`.
- [qwen3-embedding en Ollama](https://ollama.com/library/qwen3-embedding): el modelo del ejemplo y sus tamaños.
- [pgvector](https://github.com/pgvector/pgvector): cómo guardar y buscar vectores en Postgres.

## Sigue con

- [Ontología](ontologia.md): el mapa donde Auto-Ontology busca por parecido.
- [LLM](llm.md): el modelo de lenguaje que sí escribe.
- [Ollama](ollama.md): cómo correr estos modelos en tu equipo.
- [Postgres](postgres.md): la base donde vive pgvector.
- [Text-to-SQL](text-to-sql.md): cuando un modelo convierte una pregunta en una consulta SQL.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
