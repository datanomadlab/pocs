---
termino: "Ollama"
titulo: "Ollama: correr un modelo de lenguaje en tu equipo, sin cuentas"
subtitulo: "Qué es Ollama, qué hace cuando descargas y corres un modelo, y cómo hablarle desde la terminal y con la misma forma de pedir que usan los servicios de pago."
descripcion: "Ollama explicado desde cero: descarga un modelo de lenguaje y lo corre en tu computador, sin cuentas ni costo por pregunta. Con un ejemplo real."
resumen: "Programa que descarga modelos de lenguaje y los corre en tu computador, con una API para tus programas."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "Ollama 0.40.21 con qwen3.5:0.8b, curl y jq 1.7.1, en macOS (Apple M4 Pro, 24 GB)"
relacionados: "llm, agente, mcp, embeddings, docker"
actualizado:
substack:
---

# Ollama: correr un modelo de lenguaje en tu equipo, sin cuentas

*Qué es Ollama, qué hace cuando descargas y corres un modelo, y cómo hablarle desde la terminal y con la misma forma de pedir que usan los servicios de pago.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Ollama: tu programa le habla a Ollama, Ollama corre el modelo y la respuesta no sale de tu equipo](imagenes/ollama.png)

## En una frase

Ollama es un programa que descarga modelos de lenguaje y los corre en tu propio computador, y que deja a tus programas pedirles respuestas dentro del mismo equipo, sin cuentas y sin pagar por pregunta.

## El problema que resuelve

Quieres clasificar comentarios de clientes con un [modelo de lenguaje](llm.md), el programa que lee y escribe texto detrás de los asistentes de IA, pero esos comentarios no pueden salir de tu equipo. La vía de siempre es un servicio en la nube: cuenta, tarjeta, una clave, y cada pregunta viaja con tus datos a un servidor ajeno y se cobra.

Correrlo tú mismo, a mano, es conseguir los archivos del modelo, elegir la versión que cabe en tu memoria y escribir el código que lo carga. Ollama lo hace con un comando y deja el modelo esperando pedidos como el servicio en la nube, pero dentro de tu computador.

## Las palabras que vas a oír siempre

- **Modelo y etiqueta:** cada modelo se pide por su nombre y una etiqueta, separados por dos puntos. En `qwen3.5:0.8b`, `qwen3.5` es la familia y `0.8b` el tamaño: unos 800 millones de parámetros, los números internos del modelo. Más grande suele responder mejor, pero pide más memoria y es más lento; si tu equipo no alcanza, elige una etiqueta más chica.
- **Servidor:** un programa que queda abierto esperando pedidos. Ollama queda escuchando en `localhost:11434`; `localhost` es el nombre de tu propio equipo y `11434`, la "puerta" (el puerto) donde atiende.
- **API:** la forma acordada de pedirle algo a un programa desde otro. Ollama tiene la suya y además imita la de OpenAI, la empresa detrás de ChatGPT, así que el código escrito para ese servicio funciona con un modelo de tu equipo cambiando solo la dirección.
- **Contexto:** la memoria de trabajo del modelo: cuánto texto puede tener en cuenta a la vez, sumando lo que lee y lo que escribe. Se mide en tokens, una palabra o un pedazo de palabra cada uno, y Ollama lo fija al cargar el modelo en memoria.

## Pruébalo en 5 minutos

Instala Ollama desde su [página de descarga](https://ollama.com/download): en Mac y Windows es una aplicación; en Linux, el comando `curl -fsSL https://ollama.com/install.sh | sh`. Al abrirla queda corriendo de fondo. Para el paso 5 necesitas `jq`, que ordena y filtra la respuesta (`brew install jq` en Mac con [Homebrew](https://brew.sh), `sudo apt install jq` en Linux).

Paso 1: comprobar que quedó instalado.

```bash
ollama --version
```

```text
ollama version is 0.40.21
```

Paso 2: descargar un modelo chico, de 1,2 GB.

```bash
ollama pull qwen3.5:0.8b
```

```text
success
```

Antes de `success` verás una barra de avance. `ollama list` muestra lo que tienes descargado, con su tamaño en disco.

Paso 3: hacerle una pregunta desde la terminal. `--think=false` apaga el modo en que este modelo escribe primero un borrador de su razonamiento, para que conteste directo y más rápido, y `--verbose` agrega cuánto tardó.

```bash
ollama run qwen3.5:0.8b --think=false --verbose "¿Qué es un archivo CSV? Responde en una frase."
```

```text
Es un formato de texto que compila datos organizados en filas y columnas separados por comillas simples.

total duration:       3.767652417s
load duration:        1.938972333s
prompt eval count:    25 token(s)
...
eval count:           23 token(s)
eval duration:        185.055291ms
eval rate:            124.29 tokens/s
```

Tardó 3,8 segundos, y la mitad fue cargar el modelo en memoria (`load duration`). Leyó 25 tokens y escribió 23, a 124 por segundo. La respuesta tiene un error: un CSV separa con comas, no con comillas. Es un modelo chico, y equivocarse con seguridad es parte de lo que hace un modelo de lenguaje.

Paso 4: ver qué está cargado. Ollama deja el modelo en memoria un rato, por si vuelves a preguntar.

```bash
ollama ps
```

```text
NAME                  ID              SIZE      PROCESSOR    CONTEXT    RUNNER      UNTIL
qwen3.5:0.8b          d9c89605f39a    1.3 GB    100% GPU     32768      mlx         4 minutes from now
```

`PROCESSOR` dice que corre entero en el procesador gráfico, lo más rápido. `SIZE` es lo que ocupa en memoria, un poco más que en disco. `CONTEXT` es el contexto con que se cargó: en este equipo salió 32768 porque Ollama se abrió con ese valor; sin configurar nada, en un equipo con menos de 24 GB verás 4096. `UNTIL` dice cuándo lo saca de la memoria si nadie le pregunta nada.

Paso 5: la misma pregunta con la API compatible con OpenAI, la forma en que la pediría un programa. `curl` manda el pedido (lo que va después de `-d`) en JSON, un formato de texto que los programas leen fácil, a `localhost`: no sale de tu equipo. `messages` es la conversación: aquí, un solo mensaje tuyo (`"role": "user"`) con la pregunta. `"reasoning_effort": "none"` equivale a `--think=false`. `jq` se queda solo con el texto de la respuesta y el conteo de tokens; sin él verías un JSON más largo.

```bash
curl -s http://localhost:11434/v1/chat/completions -H "Content-Type: application/json" -d '{
    "model": "qwen3.5:0.8b",
    "messages": [{"role": "user", "content": "¿Qué es un archivo CSV? Responde en una frase."}],
    "reasoning_effort": "none"
  }' | jq '{respuesta: .choices[0].message.content, usage}'
```

```text
{
  "respuesta": "Un archivo CSV (Comma Separated Values) es un formato de texto que divide los datos de forma separada por las comas, común para la gestión y manipulación de bases de datos.",
  "usage": {
    "prompt_tokens": 25,
    "prompt_tokens_details": {
      "cached_tokens": 0
    },
    "completion_tokens": 40,
    "total_tokens": 65
  }
}
```

Es la misma forma de respuesta que da OpenAI, con los tokens en `usage`. Esta vez acertó: hay azar en cada respuesta. Un programa en Python con la librería de OpenAI usa este modelo si apunta a `http://localhost:11434/v1`; el post de [agente](agente.md) lo hace.

Paso 6: borrar el modelo.

```bash
ollama rm qwen3.5:0.8b
```

```text
deleted 'qwen3.5:0.8b'
```

Ollama sigue instalado y corriendo de fondo; en Mac y Windows se cierra desde su ícono.

## Dónde lo vas a ver en el Lab

- [Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): corre sin cuentas porque el modelo, qwen3.5:9b, vive en Ollama 0.40.21 en el mismo equipo. Un [agente](agente.md), un programa que deja al modelo decidir qué herramienta usar, le hace 12 preguntas de negocio por la API compatible con OpenAI; para repetirlo con otro modelo se cambian la dirección y el nombre. Ollama se abrió con 32.768 tokens de contexto, porque con menos no cabían las herramientas del agente. También corre ahí un modelo de [embeddings](embeddings.md), de los que convierten texto en números para comparar significados.
- [ragwith](../ragwith/), entre los experimentos antiguos: un asistente que responde preguntas sobre un documento con llama3 en Ollama.

## Errores típicos cuando partes

- **Ollama no está abierto.** Cualquier comando falla así:

  ```text
  Error: could not connect to ollama server, run 'ollama serve' to start it
  ```

  Abre la aplicación, o corre `ollama serve` en otra terminal y déjala abierta.

- **Pedir por la API un modelo que no descargaste.** `ollama run` lo descarga solo si falta; la API no, y responde:

  ```text
  {"error":{"message":"model 'qwen3.5:4b' not found","type":"not_found_error","param":null,"code":null}}
  ```

  Corre antes `ollama pull` con el nombre exacto.

- **Quedarte corto de contexto.** Si no dices nada, Ollama elige el contexto según la memoria de tu procesador gráfico: con menos de 24 GB, unos 4.000 tokens. Un agente con muchas herramientas no cabe entero. Para abrirlo con más, cierra la aplicación y arráncalo desde la terminal con `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` (lo que va antes de `ollama` es una configuración que vale solo para esa ejecución). Si la aplicación sigue abierta, ese comando falla porque la puerta ya está ocupada:

  ```text
  Error: listen tcp 127.0.0.1:11434: bind: address already in use
  ```

## Lo que suele confundirse

**Ollama y el modelo.** Ollama no es un modelo: es el programa que los descarga y los corre. qwen3.5, llama3 o gemma son los modelos.

**Ollama y ChatGPT.** ChatGPT es un servicio en la nube, con cuenta, que corre modelos de OpenAI en sus servidores. Ollama corre en el tuyo modelos abiertos, cuyos archivos cualquiera puede descargar. Ollama también ofrece modelos en la nube si inicias sesión, pero todo lo de este post es local.

**Ollama y [Docker](docker.md).** Los dos descargan algo con `pull` y lo corren con `run`, y se parecen a propósito. Docker corre programas empaquetados en contenedores; Ollama corre solo modelos de lenguaje.

## Cuándo no usarlo

- Cuando tu equipo tiene poca memoria y necesitas un modelo grande, o la mejor calidad posible: los modelos más grandes no caben en un computador personal y se usan por la API de un servicio en la nube.
- Cuando muchas personas van a preguntar a la vez: un equipo personal atiende pocas preguntas en paralelo. Para eso, un servicio en la nube o un servidor dedicado.

## Para seguir aprendiendo

Documentación oficial, en inglés:

- [Inicio rápido](https://docs.ollama.com/quickstart): instalar y correr el primer modelo.
- [Compatibilidad con OpenAI](https://docs.ollama.com/api/openai-compatibility): qué partes de esa API entiende Ollama.
- [Largo del contexto](https://docs.ollama.com/context-length): cómo se elige y cómo cambiarlo.

## Sigue con

- [LLM](llm.md): qué hace por dentro el modelo que corre Ollama.
- [Agente](agente.md): un programa que usa el modelo de Ollama para llamar herramientas.
- [MCP](mcp.md): de dónde saca esas herramientas el agente del experimento 04.
- [Embeddings](embeddings.md): el otro tipo de modelo que Ollama corre.
- [Docker](docker.md): el otro programa que descarga y corre cosas con `pull` y `run`.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
