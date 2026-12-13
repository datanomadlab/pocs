---
termino: "MCP (Model Context Protocol)"
titulo: "MCP: qué ve un agente de IA cuando se conecta a tus datos"
subtitulo: "Qué es el Model Context Protocol, qué recibe un agente al conectarse a un servidor MCP y cómo verlo tú mismo sobre una base DuckDB, sin modelo ni cuentas."
descripcion: "MCP explicado desde cero: cómo un agente de IA descubre y usa las herramientas de otro programa. Con un ejemplo real sobre DuckDB, sin modelo ni cuentas."
resumen: "Acuerdo común para que un agente de IA descubra y use las herramientas que ofrece otro programa."
categoria: "protocolo"
estado: borrador
generado: 2026-12-12
probado_con: "SDK de Python mcp 2.3.0, mcp-server-motherduck 1.1.1 y DuckDB 1.5.6, con uv 0.13.5 en macOS"
relacionados: "llm, agente, text-to-sql, capa-semantica, duckdb"
actualizado:
substack:
---

# MCP: qué ve un agente de IA cuando se conecta a tus datos

*Qué es el Model Context Protocol, qué recibe un agente al conectarse a un servidor MCP y cómo verlo tú mismo sobre una base DuckDB, sin modelo ni cuentas.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![MCP: el agente pide la lista de herramientas al servidor y recibe cuatro, todas de solo lectura](imagenes/mcp.png)

## En una frase

MCP (Model Context Protocol) es un protocolo, es decir, un conjunto de reglas para que dos programas conversen: define cómo un programa con IA le pregunta a otro qué puede hacer por él, por ejemplo consultar una base de datos, y cómo le pide que lo haga.

## El problema que resuelve

Quieres que un asistente de IA responda "¿cuánto vendimos en Europa?" mirando tu base de datos. Por dentro hay un [modelo de lenguaje](llm.md), un programa que lee y escribe texto pero no puede abrir tu base. El código del medio, que le dice al modelo qué puede pedir y ejecuta lo que pide, se llama [agente](agente.md).

Sin reglas comunes, el conector que escribes para una aplicación de IA no sirve para otra. Con MCP, quien tiene los datos escribe un servidor MCP una vez y cualquier aplicación que hable MCP lo usa, como un enchufe estándar.

## Las palabras que vas a oír siempre

- **Servidor MCP:** el programa que ofrece las capacidades. Puede correr en tu propio computador, como el del ejemplo.
- **Cliente MCP:** la parte del agente que se conecta a un servidor, uno por servidor.
- **Herramienta:** una acción que ofrece el servidor: un nombre, una descripción para que el modelo sepa cuándo usarla y sus parámetros, los datos que necesita.
- **Anotaciones:** etiquetas que el servidor pega a cada herramienta. La más útil es `readOnlyHint` (en Python, `read_only_hint`): el servidor declara que esa herramienta solo lee.
- **Transporte:** por dónde viajan los mensajes. Con **stdio**, el cliente arranca el servidor en tu computador y le habla por la entrada y salida de texto del programa. Con **Streamable HTTP**, el servidor está en otra parte y se le habla por la red.

## Pruébalo en 5 minutos

Vas a hacer a mano lo que hace un agente: conectarte a un servidor MCP, ver sus herramientas y usar una. Solo necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/), que corre programas de Python sin instalarlos en tu sistema.

Paso 1: crear una base [DuckDB](duckdb.md) con tres ventas, en una carpeta nueva.

```bash
mkdir lab-mcp && cd lab-mcp
uv run --no-project --with duckdb==1.5.6 python -c "
import duckdb
duckdb.connect('ventas.duckdb').execute('''
  CREATE TABLE ventas AS SELECT * FROM (VALUES
    ('Europa', 1996, 120.5), ('Europa', 1997, 98.0), ('Asia', 1996, 140.0)
  ) AS t(region, anio, monto)''')"
```

No muestra nada: dejó el archivo `ventas.duckdb`.

Paso 2: crear el cliente. El servidor es `mcp-server-motherduck`, el servidor MCP para DuckDB de la empresa MotherDuck; `uvx` lo descarga y lo arranca, y abre el archivo en solo lectura. El script pide las herramientas, hace una consulta e intenta borrar la tabla. No necesitas entender `async` y `await`: es como la librería espera las respuestas del servidor. El `cat … <<'EOF'` solo escribe el archivo con todo lo que va hasta `EOF`.

```bash
cat > ver_herramientas.py <<'EOF'
import asyncio
from mcp import Client
from mcp.client.stdio import StdioServerParameters

# El servidor MCP: el cliente lo arranca y conversa con él por stdio (no lo ves en pantalla).
servidor = StdioServerParameters(
    command="uvx",
    args=["-q", "mcp-server-motherduck==1.1.1", "--db-path", "ventas.duckdb"],
)

async def main():
    async with Client(servidor) as cliente:
        # 1. Lo que el servidor ofrece: nombre, descripción, parámetros y anotaciones.
        for h in (await cliente.list_tools()).tools:
            print(f"{h.name}  solo_lectura={h.annotations.read_only_hint}")
            print(f"   {h.description[:70]}...")
            print(f"   parámetros: {list(h.input_schema['properties'])}")

        # 2. Llamar una herramienta, como lo haría un agente.
        sql = "SELECT region, sum(monto) AS total FROM ventas GROUP BY region ORDER BY region"
        r = await cliente.call_tool("execute_query", {"sql": sql})
        print(r.content[0].text)

        # 3. Intentar borrar.
        r = await cliente.call_tool("execute_query", {"sql": "DELETE FROM ventas"})
        print("error:", r.is_error, r.content[0].text)

asyncio.run(main())
EOF
```

Paso 3: correrlo con `mcp`, la librería oficial de MCP para Python.

```bash
uv run --no-project --with mcp==2.3.0 python ver_herramientas.py
```

También aparecen líneas del servidor, con un pato y un recuadro: es su registro, y puedes ignorarlo. Esto es lo que imprime el script, recortado:

```text
execute_query  solo_lectura=True
   Execute a SQL query on the DuckDB or MotherDuck database. Unqualified ...
   parámetros: ['sql']
list_databases  solo_lectura=True
…
list_tables  solo_lectura=True
   List all tables and views in a database with their comments. If databa...
   parámetros: ['database', 'schema']
list_columns  solo_lectura=True
…
{
  "success": true,
…
  "rows": [
    [
      "Asia",
      "140.0"
    ],
    [
      "Europa",
      "218.5"
    ]
  ],
  "rowCount": 2
}
error: True Error calling tool 'execute_query': {
  "success": false,
  "error": "Invalid Input Error: Cannot execute statement of type \"DELETE\" on database \"ventas\" which is attached in read-only mode!",
…
```

El servidor ofreció cuatro herramientas, todas de solo lectura: esa lista es lo que lee un modelo para decidir. `execute_query` devolvió la suma por región en JSON, un formato de texto que los programas leen fácil. Y el `DELETE` falló porque DuckDB abrió el archivo en solo lectura.

Un agente hace lo mismo, salvo que no eres tú quien elige la herramienta y escribe el SQL: le pasa la lista al modelo, el modelo elige, y el agente hace la llamada y le devuelve el resultado.

Paso 4: limpiar. El servidor se cerró al terminar el script; basta con borrar la carpeta.

```bash
cd .. && rm -rf lab-mcp
```

uv guarda los paquetes descargados; `uv cache clean` los borra.

## Dónde lo vas a ver en el Lab

[Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? Deja fijos el modelo y el agente, que usa la librería `mcp` 2.3.0, y prueba tres servidores MCP:

- `mcp-server-motherduck` 1.1.1, el del ejemplo: el modelo escribe el SQL. Es la opción simple contra la que se comparan las otras.
- SLayer 2.2.0 (`slayer mcp`): el modelo pide métricas definidas a mano, como "ventas netas", en vez de escribir SQL.
- NVIDIA Auto-Ontology: arma esas definiciones sola, a partir de las tablas. Habla por Streamable HTTP y pide iniciar sesión en el navegador; el experimento hace ese paso desde el código.

El agente solo usa herramientas marcadas con `readOnlyHint`, porque SLayer también trae algunas para borrar definiciones. Si el servidor de DuckDB se abriera con `--read-write`, marcaría `execute_query` como `solo_lectura=False` y el filtro la escondería. Los resultados están pendientes.

## Errores típicos cuando partes

- **"Lo corrí y se quedó pegado."** Si arrancas el servidor solo (`uvx mcp-server-motherduck==1.1.1 --db-path ventas.duckdb`), espera a que un cliente le hable. No está roto; sal con Ctrl+C.

  ```text
  [motherduck] INFO - Waiting for client connection
  ```

- **El cliente solo dice "Connection closed".** El servidor murió al partir, y la razón está más arriba, en su registro. Aquí faltó `--db-path`: sin archivo, el servidor intenta usar una base temporal en memoria, y esa exige permiso de escritura.

  ```text
  Error: In-memory databases require the --read-write flag.
  …
  mcp.shared.exceptions.MCPError: Connection closed
  ```

- **Creer que la anotación protege.** `readOnlyHint` es lo que el servidor dice de sí mismo, y la especificación (el documento oficial de MCP) pide no confiar en ella si el servidor no es de confianza. Filtrar por la etiqueta evita que el agente intente borrar; lo que frenó el `DELETE` del ejemplo fue DuckDB.

## Lo que suele confundirse

Una API es la puerta por la que un programa le pide cosas a otro, por ejemplo enviarle texto a un modelo.

**MCP y las herramientas del modelo.** Junto con tu pregunta, a un modelo le puedes pasar una lista de funciones, y te responde "llama a esta con estos parámetros". Esa es la conversación con el modelo; MCP es la conversación con quien tiene las herramientas. El agente del experimento 04 traduce de una a otra.

**MCP y una API.** Cada API tiene su propia forma, documentada para personas. Un servidor MCP se describe solo, para que un modelo lo entienda. Muchos son una capa encima de una API existente.

**MCP y el agente.** MCP no decide nada: es el cable. Decide el modelo.

## Cuándo no usarlo

- Si no hay un modelo decidiendo: un reporte que corre siempre la misma consulta se conecta directo a la base.
- Si tienes una sola aplicación y dos o tres funciones propias: pásaselas directo a la API del modelo.

## Para seguir aprendiendo

Documentación oficial, en inglés:

- [Introducción oficial](https://modelcontextprotocol.io/docs/getting-started/intro), qué resuelve el protocolo.
- [Arquitectura](https://modelcontextprotocol.io/docs/learn/architecture), cliente, servidor y transportes.
- [Especificación de herramientas](https://modelcontextprotocol.io/specification/latest/server/tools), los campos de una herramienta y la advertencia sobre las anotaciones.
- [Servidor MCP de MotherDuck](https://github.com/motherduckdb/mcp-server-motherduck), todos sus parámetros.

## Sigue con

- [LLM](llm.md): el modelo que lee las herramientas y elige.
- [Agente](agente.md): el programa que une modelo y servidores.
- [Text-to-SQL](text-to-sql.md): de pregunta a SQL.
- [Capa semántica](capa-semantica.md): las métricas que ofrece SLayer.
- [DuckDB](duckdb.md): la base del ejemplo.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 12 de diciembre de 2026 y las salidas que ves son las reales.*
