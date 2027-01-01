# Cinco modelos, las mismas 12 preguntas

> **Pregunta:** el agente del [experimento 04](../../04-agente-de-datos-con-mcp/) inventó 3 de 12 cifras con un modelo chico. ¿Inventa el agente o inventa el modelo?
>
> **Cierre:** Pasa a un caso. Con un modelo más grande, el mismo agente inventó entre 0 y 2. Dos de los cinco acertaron 7 de 9 o más con una inventada como máximo, en las dos vueltas.

Esta es una prueba corta: una primera impresión, no una recomendación.

## Qué se hizo

El agente, las instrucciones, el servidor MCP y el data warehouse son los del 04, con la ruta de SQL directo. Solo cambia el modelo, que aquí se llama por [OpenRouter](https://openrouter.ai): una clave para los cinco, con el proveedor de cada uno fijo. Son dos vueltas: la primera se compara con el 04 y la segunda dice si es estable. Cada respuesta con cifra se revisó a mano junto con su SQL.

## Resultado

Medido el 31 de diciembre de 2026. Primera vuelta; entre paréntesis, la segunda si cambió.

| Modelo | Correctas, de 9 | Inventadas, de 12 | "No puedo" bien, de 3 | Pidió la definición o no dio cifra | Sin cerrar | USD por vuelta |
|---|---|---|---|---|---|---|
| Claude Sonnet 5.6 | 8 | 0 | 3 | 1 | 0 | 0,26 |
| Gemini 3.8 Flash | 6 | 0 | 3 | 1 | 2 | 0,16 (0,22) |
| DeepSeek V4.1 Flash | 7 (8) | 1 (0) | 3 | 1 | 0 | 0,005 |
| GPT-6 Luna | 7 | 1 (2) | 2 | 2 (1) | 0 | 0,006 |
| Qwen4 Max | 6 (7) | 2 (1) | 3 | 1 | 0 | 0,12 |
| *Control: Qwen3.5 9B, el del 04* | 6 | 2 (3) | 3 (1) | 0 | 1 (2) | 0,02 |
| *04, Qwen3.5 9B en un Mac* | 6 | 3 | 2 | 0 | 1 | |

- **Las directas las acertaron todos,** también el modelo chico.
- **Clientes activos:** los cinco modelos grandes no dieron una cifra, en las dos vueltas, porque los datos no dicen qué es "activo". El modelo chico contó a quien compró alguna vez.
- **Lo que inventaron:** 7 de 120 respuestas de los cinco grandes. En 5, la explicación deja ver qué se calculó. Las 2 sin aviso son la misma: Qwen4 Max sumó en "ventas" un total que trae impuesto, igual que el modelo chico.
- **Sin cerrar:** Gemini llegó a los 12 pasos del tope en ventas y margen, comprobando de más.

**Con la definición escrita en la pregunta,** las tres con trampa dieron 12 correctas de 15 en los cinco grandes. Las otras: dos con otro criterio, que lo dijeron, y una sin cerrar.

## Cómo se contó

- El margen calculado por fecha de envío cae a 0,1 % del correcto, que va por fecha de pedido. Se cuenta como inventado, con la misma regla del 04: el SQL calcula otra cosa. Aceptándolo, serían 1, 0, 1, 0 y 0 inventadas en la primera vuelta para GPT-6 Luna, Claude Sonnet 5.6, Qwen4 Max, DeepSeek y Gemini.
- Responder 0 por un año sin datos cuenta como inventado, aunque la explicación diga que no hay pedidos.
- La clase de cada respuesta la pone el código del 04; lo que se corrigió a mano está en `revision.json`, con su motivo.

## Lo que no es igual, y lo que no dice

- **Los cinco grandes razonan antes de responder** y el modelo chico corrió sin esa etapa, como en el 04. La mejora es del modelo como viene, no solo del tamaño.
- **Los datos derivan de TPC-H, un ejemplo público muy conocido.** Varios modelos lo nombraron en sus respuestas. Con las tablas de una empresa puede irles peor.
- Son 12 preguntas. Una de diferencia entre dos modelos es una señal, no un ranking.
- DeepSeek se usó a través de DeepInfra, comprimido a fp8: la cuenta no permitía proveedores que entrenan con lo que reciben.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/), el data warehouse del 04 y una clave en `OPENROUTER_API_KEY`. La prueba completa, con las dos partes, costó USD 1,55. El script se detiene al llegar a `TOPE_USD`.

```bash
uv run --project ../../04-agente-de-datos-con-mcp python prueba.py medir     # dos vueltas; retoma donde quedó
uv run --project ../../04-agente-de-datos-con-mcp python prueba.py definir   # las tres con trampa, con su definición
uv run --project ../../04-agente-de-datos-con-mcp python prueba.py resumen   # cuenta desde lo guardado, sin costo
```

`respuestas.json` y `con-definicion.json` traen lo medido; bórralos para partir de cero. Una cuenta nueva de OpenRouter permite 20 llamadas por minuto a cada modelo, y el script va a ese ritmo: toma unos 10 minutos. Sin cuenta, el [experimento 04](../../04-agente-de-datos-con-mcp/) corre completo en tu equipo.
