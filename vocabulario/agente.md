---
termino: "Agente de IA"
titulo: "Agente de IA: un modelo que pide herramientas hasta responder"
subtitulo: "Qué es un agente, qué son una herramienta y el ciclo, y un agente de unas 50 líneas en Python que lee un archivo, suma y responde, con el ida y vuelta real a la vista."
descripcion: "Agente de IA explicado desde cero: el programa que ejecuta lo que un modelo de lenguaje pide. Con un agente mínimo que corre en tu equipo, sin cuentas."
resumen: "Programa que ejecuta las herramientas que pide un modelo de lenguaje, en un ciclo, hasta que este responde."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "Ollama 0.40.21 con qwen3.5:9b, librería openai 3.69.0 y uv, en macOS"
relacionados: "llm, mcp, ollama, text-to-sql, capa-semantica"
actualizado:
substack:
---

# Agente de IA: un modelo que pide herramientas hasta responder

*Qué es un agente, qué son una herramienta y el ciclo, y un agente de unas 50 líneas en Python que lee un archivo, suma y responde, con el ida y vuelta real a la vista.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Agente: el modelo pide, el agente ejecuta y devuelve, hasta la respuesta](imagenes/agente.png)

## En una frase

Un agente de IA es un programa que le da a un modelo de lenguaje una lista de herramientas y, en un ciclo, ejecuta las que el modelo pide y le devuelve el resultado, hasta que el modelo da su respuesta.

## El problema que resuelve

Un [modelo de lenguaje](llm.md) solo escribe texto. No abre archivos, no consulta tu base de datos y no sabe sumar: si le preguntas cuánto vendiste, escribe una cifra probable, que puede ser inventada.

Lo que sí puede escribir es un pedido: "quiero leer `ventas.csv`". Alguien tiene que abrir el archivo de verdad y pasarle el contenido; luego el modelo pide otra cosa, o responde. Ese alguien es el agente. Así los datos salen de un programa que no inventa, siempre que el modelo pida la herramienta y use bien lo que recibe: si se la salta o lee mal el resultado, vuelve a inventar.

## Las palabras que vas a oír siempre

- **Herramienta:** una función que el agente ofrece al modelo, descrita con un nombre, una frase de para qué sirve y los datos que necesita (sus parámetros). El modelo solo ve esa descripción; el código lo corre el agente.
- **Llamada a herramienta:** la respuesta del modelo cuando no contesta sino que pide algo: el nombre de la herramienta y los datos, en JSON, un formato de texto que los programas leen fácil.
- **Ciclo:** pedir al modelo, ejecutar lo que pidió, devolverle el resultado y volver a pedir. Cada vuelta es un paso.
- **Tope de pasos:** el máximo de vueltas antes de cortar, para que un modelo confundido no gire para siempre.

## Pruébalo en 5 minutos

Vas a correr un agente completo en tu equipo y ver cada vuelta del ciclo. Necesitas [Ollama](ollama.md), el programa que corre el modelo en tu equipo, abierto (`ollama list` responde si lo está) y con el modelo `qwen3.5:9b` descargado: `ollama pull qwen3.5:9b`. Son unos 7,6 GB, así que descárgalo antes. "9b" es su tamaño, 9.000 millones de parámetros: más grande suele decidir mejor y pesa más. También [uv](https://docs.astral.sh/uv/getting-started/installation/), que corre Python con sus librerías sin instalarlas en tu sistema. Nada de cuentas.

Paso 1: una carpeta nueva con un archivo de ventas. Todo lo que va entre `<<'EOF'` y `EOF` se escribe en el archivo.

```bash
mkdir lab-agente && cd lab-agente
cat > ventas.csv <<'EOF'
region,anio,monto
Europa,1996,120.5
Europa,1997,98.0
Asia,1996,140.0
Europa,1996,35.25
EOF
```

No muestra nada. La respuesta correcta a "¿cuánto vendimos en Europa en 1996?" es 120.5 + 35.25 = 155.75.

Paso 2: el agente. Usa la librería `openai` solo como forma de escribir el pedido: aquí apunta a Ollama en tu propio equipo (`localhost:11434`), no a OpenAI, y nada sale de tu computador. Antes del código, dos cosas:

- La conversación es una lista de mensajes, y cada uno dice quién habla: `system` (instrucciones que van antes de la pregunta y dicen cómo comportarse), `user` (la pregunta), `assistant` (el modelo) o `tool` (el resultado de una herramienta, con el `tool_call_id` del pedido al que responde).
- `parameters` describe, en un formato fijo, qué datos pide cada herramienta y de qué tipo: `nombre` es texto y es obligatorio.

`reasoning_effort="none"` apaga el borrador que el modelo escribe antes de responder, para que conteste más rápido. Si le pasas otro modelo al correrlo (`python agente.py qwen3.5:0.8b`), usa ese.

```bash
cat > agente.py <<'EOF'
import json
import sys
from openai import OpenAI

# Ollama habla la misma API que OpenAI; la clave no se usa, pero la librería pide una.
modelo = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODELO = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5:9b"

# Lo que el modelo sabe de cada herramienta: nombre, para qué sirve y qué datos pide.
HERRAMIENTAS = [
    {"type": "function", "function": {
        "name": "leer_archivo",
        "description": "Devuelve el contenido de un archivo de texto de la carpeta actual.",
        "parameters": {"type": "object",
                       "properties": {"nombre": {"type": "string"}},
                       "required": ["nombre"]}}},
    {"type": "function", "function": {
        "name": "sumar",
        "description": "Suma una lista de números y devuelve el total exacto.",
        "parameters": {"type": "object",
                       "properties": {"numeros": {"type": "array", "items": {"type": "number"}}},
                       "required": ["numeros"]}}},
]

# El código que de verdad ejecuta cada herramienta. El modelo nunca lo corre: solo lo pide.
def ejecutar(nombre, args):
    if nombre == "leer_archivo":
        with open(args["nombre"], encoding="utf-8") as f:
            return f.read()
    if nombre == "sumar":
        return str(sum(args["numeros"]))
    return f"no existe la herramienta {nombre}"

mensajes = [
    {"role": "system", "content": "Responde con los datos de las herramientas. Para cualquier cuenta, usa sumar."},
    {"role": "user", "content": "¿Cuánto vendimos en Europa en 1996? Los datos están en ventas.csv."},
]

for paso in range(1, 7):  # como máximo 6 vueltas, para que no gire para siempre
    salida = modelo.chat.completions.create(
        model=MODELO, messages=mensajes, tools=HERRAMIENTAS, reasoning_effort="none")
    msj = salida.choices[0].message
    print(f"[{paso}] el modelo leyó {salida.usage.prompt_tokens} tokens")
    if not msj.tool_calls:  # no pidió herramientas: es la respuesta final
        print(f"    y respondió: {msj.content}")
        break
    mensajes.append(msj)
    for llamada in msj.tool_calls:
        args = json.loads(llamada.function.arguments)
        resultado = ejecutar(llamada.function.name, args)
        print(f"    y pidió {llamada.function.name}({args})")
        print(f"    el agente la corrió y le devuelve {resultado!r}")
        mensajes.append({"role": "tool", "tool_call_id": llamada.id, "content": resultado})
EOF
```

Lo central está en el `for`: si el modelo pidió herramientas, el agente las ejecuta y agrega cada resultado a `mensajes`, la conversación completa que se le vuelve a enviar en la vuelta siguiente. Si no pidió nada, eso es la respuesta.

Paso 3: correrlo. `--with` trae la librería solo para esta ejecución.

```bash
uv run --no-project --with openai==3.69.0 python agente.py
```

```text
[1] el modelo leyó 392 tokens
    y pidió leer_archivo({'nombre': 'ventas.csv'})
    el agente la corrió y le devuelve 'region,anio,monto\nEuropa,1996,120.5\nEuropa,1997,98.0\nAsia,1996,140.0\nEuropa,1996,35.25\n'
[2] el modelo leyó 491 tokens
    y pidió sumar({'numeros': [120.5, 35.25]})
    el agente la corrió y le devuelve '155.75'
[3] el modelo leyó 548 tokens
    y respondió: Vendieron **155.75** en Europa en 1996.
```

Tres vueltas. En la primera, el modelo no respondió: pidió el archivo. En la segunda eligió las dos filas que correspondían y pidió sumarlas. En la tercera, con el total exacto a la vista, respondió. Fíjate en los tokens, los trozos de texto que el modelo lee: suben en cada vuelta (392, 491, 548) porque se le reenvía la conversación entera. Importa porque más tokens es más tiempo, más costo en un servicio de pago, y cada modelo tiene un máximo que puede leer. Si lo corres de nuevo, puede que el modelo sume por su cuenta y se salte `sumar`: decide él.

Paso 4: limpiar.

```bash
cd .. && rm -rf lab-agente
```

Si descargaste el modelo solo para esto, `ollama rm qwen3.5:9b` libera el espacio.

## Dónde lo vas a ver en el Lab

[Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? Su agente, de unas 200 líneas, tiene el mismo ciclo de este ejemplo, con qwen3.5:9b en Ollama 0.40.21. La diferencia es que no escribe sus herramientas: se las pide a otro programa por [MCP](mcp.md), y el experimento cambia ese programa para comparar distintas formas de entregarle los datos, como escribir SQL directo ([text-to-SQL](text-to-sql.md)) o pedir métricas ya definidas ([capa semántica](capa-semantica.md)). Lo que viste en los tokens del paso 3, a mayor escala: cada pregunta gastó entre 12.676 y 138.996 tokens, según la forma (medido en el experimento).

## Errores típicos cuando partes

- **Un modelo demasiado chico.** El mismo agente con `qwen3.5:0.8b`, de 1,2 GB (`ollama pull qwen3.5:0.8b` y luego `uv run --no-project --with openai==3.69.0 python agente.py qwen3.5:0.8b`), leyó el archivo y respondió mal, sin sumar:

  ```text
  [2] el modelo leyó 491 tokens
      y respondió: En Europa en 1996 vendió 120.5 millones de euros.
  ```

  Es la misma pregunta y el mismo código: lo único que cambió es el modelo que decide.

- **Que una herramienta que falla tumbe al agente.** Si el archivo no existe, este agente se cae:

  ```text
  FileNotFoundError: [Errno 2] No such file or directory: 'ventas.csv'
  ```

  Lo habitual es devolverle el error al modelo como texto, para que pruebe otra cosa o diga que no puede. El agente del experimento 04 lo hace así.

- **Quedarse sin pasos.** Con tope, un modelo que se pierde explorando termina sin responder, y hay que reportarlo como tal. En el experimento 04, el agente con uno de los servidores gastaba sus 12 pasos explorando sin llamar a la herramienta principal, y la pregunta quedaba anotada así:

  ```text
  no cerró: se acabaron los pasos o el tiempo
  ```

## Lo que suele confundirse

**Agente y modelo.** El modelo decide y escribe; el agente ejecuta. Cambiar el modelo cambia las decisiones, como en el primer error, sin tocar una línea del agente.

**Agente y MCP.** En el ejemplo, las herramientas están escritas dentro del agente. [MCP](mcp.md) es una forma común de que el agente se las pida a otro programa, sin escribirlas él. Un agente puede existir sin MCP; MCP sin un agente que lo use no hace nada.

**Agente y script.** Un script sigue pasos fijos que tú escribiste. En un agente, el orden lo decide el modelo en cada vuelta: resuelve preguntas que no anticipaste, y también toma caminos que no esperabas.

## Cuándo no usarlo

- Si los pasos son siempre los mismos, escribe un script: es más rápido, más barato y siempre hace lo mismo.
- Si la cifra va a una decisión importante, el experimento 04 todavía no lo recomienda: ninguna de las formas que probó evitó las cifras inventadas. Ahí sigue mandando un tablero con métricas revisadas por el equipo de datos.

## Para seguir aprendiendo

Documentación oficial, en inglés:

- [Herramientas en Ollama](https://docs.ollama.com/capabilities/tool-calling): cómo se describen las herramientas y cómo armar el ciclo.
- [Compatibilidad de Ollama con la API de OpenAI](https://docs.ollama.com/api/openai-compatibility): por qué la librería `openai` funciona con un modelo en tu equipo.
- [Llamadas a funciones de OpenAI](https://developers.openai.com/api/docs/guides/function-calling): la forma de pedir que Ollama imita, explicada por OpenAI.

## Sigue con

- [LLM](llm.md): el modelo que decide en cada vuelta, y por qué inventa si no tiene herramientas.
- [MCP](mcp.md): de dónde saca el agente del experimento 04 sus herramientas.
- [Ollama](ollama.md): cómo correr el modelo en tu equipo.
- [Text-to-SQL](text-to-sql.md): cuando la herramienta es una consulta que escribe el modelo.
- [Capa semántica](capa-semantica.md): cuando el agente pide métricas ya definidas en vez de escribir SQL.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
