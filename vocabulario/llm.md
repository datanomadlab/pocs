---
termino: "LLM (modelo de lenguaje)"
titulo: "LLM: qué hace un modelo de lenguaje y por qué inventa cifras"
subtitulo: "Qué es un modelo de lenguaje, qué son los tokens, el contexto y la temperatura, y un ejemplo en tu equipo donde la misma pregunta recibe dos respuestas distintas."
descripcion: "LLM explicado desde cero: un programa que escribe el texto más probable, no una base de datos. Con un ejemplo real en tu equipo, sin cuentas."
resumen: "Programa entrenado con mucho texto que escribe, de a un trozo, la continuación más probable."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "Ollama 0.40.21 con qwen3.5:0.8b, curl y jq 1.7.1, en macOS"
relacionados: "agente, ollama, mcp, embeddings, text-to-sql"
actualizado:
substack:
---

# LLM: qué hace un modelo de lenguaje y por qué inventa cifras

*Qué es un modelo de lenguaje, qué son los tokens, el contexto y la temperatura, y un ejemplo en tu equipo donde la misma pregunta recibe dos respuestas distintas.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![LLM: la misma pregunta, el mismo modelo y dos respuestas distintas](imagenes/llm.png)

## En una frase

Un LLM (*large language model*, modelo de lenguaje grande) es un programa entrenado con enormes cantidades de texto que, cuando le das un texto, escribe la continuación más probable, un trozo a la vez.

## El problema que resuelve

Quieres que un programa entienda "¿cuánto vendimos en Europa el 96?". Antes había que escribir una regla por cada forma de preguntarlo, y un sinónimo bastaba para que fallara. Un LLM lee el texto como viene y responde en texto: sirve para resumir, clasificar, convertir una pregunta en SQL ([text-to-SQL](text-to-sql.md)) o decidir qué hacer a continuación.

Lo que no hace es saber tus datos. Nunca vio tu base de ventas: si le preguntas una cifra, escribe la que le parece probable, con la misma seguridad que una verdad. El ejemplo lo muestra.

## Las palabras que vas a oír siempre

- **Token:** el trozo de texto con que trabaja el modelo: una palabra corta, parte de una palabra larga o un signo. Lo que lee (entrada), lo que escribe (salida), lo que tarda y, en un servicio por internet, lo que cobra, se mide en tokens.
- **Contexto:** cuántos tokens puede tener a la vista a la vez: tus instrucciones, la conversación, los datos que le pasas y lo que va escribiendo. Lo que no cabe, no lo ve.
- **Parámetros:** los números internos que el modelo ajustó al entrenarse, una medida de su tamaño: unos 850 millones el del ejemplo, 9.000 millones el del experimento 04. Más parámetros suele dar mejores respuestas, pero el modelo necesita más memoria del equipo (RAM) y responde más lento.
- **Temperatura:** cuánto azar usa al elegir cada token. Con temperatura 0 toma siempre el más probable y repite la respuesta; con más, varía.
- **Razonamiento:** un modo de algunos modelos que primero escribe un borrador de cómo va a responder y después la respuesta. Ayuda en preguntas difíciles, a costa de muchos más tokens.

## Pruébalo en 5 minutos

Vas a hacerle la misma pregunta a un modelo chico que corre en tu equipo y mirar qué responde y cuántos tokens usa. Necesitas [Ollama](ollama.md), el programa que corre modelos de lenguaje en tu equipo (su post explica cómo instalarlo), y `jq`, que ordena la respuesta (`brew install jq` en Mac o `sudo apt install jq` en Linux, si no lo tienes). Nada de cuentas.

Paso 1: descargar qwen3.5:0.8b, un modelo de 1,2 GB.

```bash
ollama pull qwen3.5:0.8b
```

```text
success
```

Paso 2: la misma pregunta, dos veces. Ollama tiene que estar abierto: queda escuchando en `localhost:11434`, una dirección dentro de tu propio equipo, y si no lo está, este paso no muestra nada. El `for` repite el comando dos veces; `curl` le manda la pregunta a Ollama en JSON, un formato de texto que los programas leen fácil. `"think": false` apaga el modo de razonamiento y `"stream": false` pide la respuesta entera de una vez. `jq` muestra solo la respuesta y los tokens de entrada (`prompt_eval_count`) y de salida (`eval_count`).

```bash
for i in 1 2; do
  curl -s http://localhost:11434/api/generate -d '{
    "model": "qwen3.5:0.8b",
    "prompt": "¿Cuánto vendió nuestra empresa en Europa en 1996? Responde en una frase.",
    "think": false, "stream": false
  }' | jq '{response, prompt_eval_count, eval_count}'
done
```

```text
{
  "response": "La cifra de ventas de la empresa no existe en datos públicos históricos para la fecha exacta ni para el contexto específico, ya que los nombres \"nuestra empresa\" son genéricos y pueden pertenecer a diferentes organizaciones; por ello, es imposible calcular esta respuesta con precisión.",
  "prompt_eval_count": 35,
  "eval_count": 56
}
{
  "response": "La cifra exacta no tiene un registro histórico oficial de ventas directo, pero según datos históricos y estudios de mercado para el sector industrial en esa década, la aproximación a un volumen medio sería de **20 millones a 35 millones de euros**, dependiendo del tipo de producción que representara el negocio específico.",
  "prompt_eval_count": 35,
  "eval_count": 63
}
```

El modelo no sabe qué empresa es "nuestra". La primera vez lo dijo; la segunda inventó un rango, en negrita. La entrada son 35 tokens en las dos: la pregunta más unas marcas que Ollama agrega para indicar que eso lo escribió el usuario y que ahora le toca responder al modelo. Tus respuestas serán otras: si no la cambias, la temperatura de este modelo es 1, y hay azar en cada token.

Paso 3: lo mismo con temperatura 0.

```bash
for i in 1 2; do
  curl -s http://localhost:11434/api/generate -d '{
    "model": "qwen3.5:0.8b",
    "prompt": "¿Cuánto vendió nuestra empresa en Europa en 1996? Responde en una frase.",
    "think": false, "stream": false,
    "options": {"temperature": 0}
  }' | jq '{response, eval_count}'
done
```

```text
{
  "response": "No se puede determinar con certeza el valor exacto de ventas en Europa en 1996 debido a la falta de registros financieros oficiales y datos históricos disponibles para este periodo específico.",
  "eval_count": 37
}
{
  "response": "No se puede determinar con certeza el valor exacto de ventas en Europa en 1996 debido a la falta de registros financieros oficiales y datos históricos disponibles para este periodo específico.",
  "eval_count": 37
}
```

Ahora las dos respuestas son idénticas. Eso la hace repetible, no verdadera.

Paso 4: darle los datos dentro de la pregunta. La respuesta correcta es 120.5 + 35.25 = 155.75.

```bash
for i in 1 2; do
  curl -s http://localhost:11434/api/generate -d '{
    "model": "qwen3.5:0.8b",
    "prompt": "Ventas: Europa 1996 120.5; Europa 1997 98.0; Asia 1996 140.0; Europa 1996 35.25. ¿Cuánto vendimos en Europa en 1996? Responde solo con la cifra.",
    "think": false, "stream": false
  }' | jq '{response, prompt_eval_count, eval_count}'
done
```

```text
{
  "response": "199.25",
  "prompt_eval_count": 88,
  "eval_count": 6
}
{
  "response": "175.75",
  "prompt_eval_count": 88,
  "eval_count": 6
}
```

Con los datos a la vista contestó una cifra limpia, y las dos están mal. El modelo no suma: escribe los dígitos que le parecen probables. Uno más grande se equivoca menos, pero nadie suma millones de filas así: un [agente](agente.md), un programa que deja al modelo pedir que se ejecute una consulta o una función y le devuelve el resultado, le pasa la cuenta a SQL.

Paso 5: borrar el modelo.

```bash
ollama rm qwen3.5:0.8b
```

```text
deleted 'qwen3.5:0.8b'
```

## Dónde lo vas a ver en el Lab

- [Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): un agente responde 12 preguntas de negocio sobre una base de ventas, y el modelo que decide es qwen3.5:9b, de 9.000 millones de parámetros, corriendo en Ollama 0.40.21 sin la etapa de razonamiento: encendida, cada llamada escribía unos 6.000 tokens antes de contestar. Como la descripción de cada herramienta que el agente puede usar también es texto que el modelo lee, el contexto se fijó en 32.768 tokens; con menos, no cabían. Y como un agente le vuelve a enviar al modelo toda la conversación en cada paso, una sola pregunta gastó entre 12.676 y 138.996 tokens según el servidor de datos que tuviera conectado (medido en el experimento).
- [ragwith](../ragwith/) y [asist-poc](../asist-poc/), entre los experimentos antiguos: un asistente que responde sobre un documento con llama3 en Ollama, y un modelo chico que convierte preguntas en SQL sobre [DuckDB](duckdb.md).

## Errores típicos cuando partes

- **Preguntarle por tus datos o pedirle cuentas.** Como en los pasos 2 y 4, responde igual, y a veces inventa:

  ```text
  "response": "... la aproximación a un volumen medio sería de **20 millones a 35 millones de euros** ..."
  ```

- **Dejar el razonamiento encendido sin saberlo.** En qwen3.5 viene encendido si no dices nada. La misma pregunta del paso 2 con `"think": true` escribió unas ochenta veces más tokens, para una respuesta de una frase:

  ```text
  "eval_count": 4583
  ```

## Lo que suele confundirse

**LLM y un chat como ChatGPT.** El chat es una aplicación construida sobre un modelo, que guarda la conversación y a veces busca en internet. El modelo es solo la parte que escribe.

**LLM y agente.** El modelo escribe texto, y puede escribir "quiero llamar a esta función con estos datos". El agente es el programa que lo lee, ejecuta la función y le devuelve el resultado, una y otra vez hasta tener la respuesta.

**LLM y modelo de embeddings.** Los dos reciben texto. El de [embeddings](embeddings.md) no escribe: devuelve una lista de números que representa el significado, para comparar textos. El experimento 04 usa uno, qwen3-embedding:4b, para buscar textos parecidos.

**LLM y una base de datos.** La base devuelve exacto lo que guardaste. El modelo no busca nada: reproduce patrones de lo que leyó al entrenarse.

## Cuándo no usarlo

- Para una cifra exacta sobre tus datos: SQL directo, o un agente que escriba el SQL y lo ejecute, con alguien que lo revise.
- Para una regla fija ("si el monto supera 1.000, alerta"): un `if` en código, que siempre responde igual y se puede explicar.

## Para seguir aprendiendo

Documentación oficial de Ollama, en inglés:

- [Generar texto](https://docs.ollama.com/api/generate): cada campo de la petición y de la respuesta, como `prompt_eval_count` y `eval_count`.
- [Opciones del modelo](https://docs.ollama.com/modelfile): temperatura, contexto y las demás opciones que se pueden cambiar, con sus valores por defecto.
- [Razonamiento](https://docs.ollama.com/capabilities/thinking): cómo encender y apagar ese modo.
- [Qwen3.5](https://ollama.com/library/qwen3.5): los tamaños del modelo del ejemplo y del experimento 04.

## Sigue con

- [Agente](agente.md): cómo un modelo usa herramientas en un ciclo hasta responder.
- [Ollama](ollama.md): el programa que corre el modelo en tu equipo.
- [MCP](mcp.md): cómo descubre el agente las herramientas de otro programa.
- [Embeddings](embeddings.md): el otro tipo de modelo, el que convierte texto en números.
- [Text-to-SQL](text-to-sql.md): cuando lo que escribe el modelo es una consulta.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
