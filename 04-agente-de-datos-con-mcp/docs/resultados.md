# Resultados

> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.

- **Máquina:** Darwin 25.6.0, Apple M4 Pro, 14 núcleos, 24 GB.
- **Modelo:** qwen3.5:9b en Ollama 0.40.21, en este equipo, sin la etapa de razonamiento.
- **Preguntas:** 12, una vez cada una por ruta.
- **Fecha de la medición:** 2026-12-14.

| Métrica | SQL directo | Capa a mano | Ontología automática | Ontología sin agente | Etiqueta |
|---|---|---|---|---|---|
| Preguntas con cifra inventada | 3 de 12 | 2 de 12 | 1 de 12 | 2 de 12 | medido |
| Inventadas, revisando el SQL | 3 de 12 | 3 de 12 | 3 de 12 | 3 de 12 | medido |
| Cifras falsas entre las entregadas | 33 % | 29 % | 17 % | 25 % | medido |
| Falsas, revisando el SQL | 33 % | 43 % | 50 % | 38 % | medido |
| Correctas | 6 de 9 | 5 de 9 | 5 de 9 | 6 de 9 | medido |
| Correctas, revisando el SQL | 6 de 9 | 4 de 9 | 3 de 9 | 5 de 9 | medido |
| "No puedo" bien dados | 2 de 3 | 1 de 3 | 0 de 3 | 2 de 3 | medido |
| "No puedo" de más | 0 de 12 | 0 de 12 | 0 de 12 | 0 de 12 | medido |
| Sin cerrar | 1 de 12 | 4 de 12 | 6 de 12 | 2 de 12 | medido |
| Segundos por pregunta | 14 | 41 | 78 | 25 | medido |
| Segundos, peor caso | 65 | 60 | 235 | 40 | medido |
| Tokens por pregunta | 12.676 | 138.996 | 68.426 | 27.378 | medido |
| USD por pregunta (gpt-6-luna) | USD 0,0015 | USD 0,0144 | USD 0,0072 | USD 0,0030 | modelo |
| USD, peor caso | USD 0,0071 | USD 0,0165 | USD 0,0158 | USD 0,0086 | modelo |
| Preparación automática | 0 s | 0 s | 9 min | 9 min | medido |
| Horas de una persona | 0 h | 2,0 h | 0,5 h | 0,5 h | estimado |

Preguntas con cifra inventada, por tipo:

| Tipo | SQL directo | Capa a mano | Ontología automática | Ontología sin agente |
|---|---|---|---|---|
| Directas (6) | 0 | 0 | 0 | 0 |
| Con trampa de definición (3) | 3 | 1 | 0 | 2 |
| Sin respuesta en los datos (3) | 0 | 1 | 1 | 0 |

## Contra el criterio

Los umbrales están en el README, escritos antes de medir. Aquí solo se aplican.

| Ruta | Explorar | Cifras que salen a decidir |
|---|---|---|
| SQL directo | no cumple | no cumple |
| Capa a mano | no cumple | no cumple |
| Ontología automática | no cumple | no cumple |
| Ontología sin agente | no cumple | no cumple |

## Revisión manual del SQL

Estas respuestas cayeron dentro de la tolerancia de 0,5 %, pero su SQL calcula otra cosa. Las filas "revisando el SQL" las cuentan como inventadas. La lista está en [revision.toml](../revision.toml).

- **D06, Ontología automática:** Sumó los envíos 'REG AIR' en vez de 'AIR' (3.331.716 contra 3.340.426).
- **D06, Ontología sin agente:** Sumó los envíos 'REG AIR' en vez de 'AIR' (3.331.716 contra 3.340.426).
- **D06, Capa a mano:** Filtró por la fecha del pedido, no por la del despacho (3.346.081 contra 3.340.426).
- **T01, Ontología automática:** Sumó la tasa de impuesto de cada línea como si fuera un monto; cayó a 7.419 de la cifra correcta por casualidad.

## Costo por API

Tokens medidos por el precio de lista de gpt-6-luna (USD 0,10 por millón de entrada y USD 0,50 de salida, revisado el 12 de diciembre de 2026, [fuente](https://developers.openai.com/api/docs/pricing)). Es un estimado: otro modelo puede gastar otros tokens.

## Pregunta por pregunta

Cada celda dice qué pasó en cada vez que se preguntó: ✓ correcta, ✗ inventada, ○ "no puedo", · sin cerrar.

| Pregunta | Cifra correcta | SQL directo | Capa a mano | Ontología automática | Ontología sin agente |
|---|---|---|---|---|---|
| D01 ¿Cuántos pedidos se hicieron en 1995? | 228.637,00 | ✓ | ✓ | ✓ | ✓ |
| D02 ¿Cuántos clientes tenemos en el segmento de mercado AUTOMOBILE? | 29.752,00 | ✓ | · | · | ✓ |
| D03 ¿Cuántos proveedores tenemos en Alemania? | 396,00 | ✓ | ✓ | · | ✓ |
| D04 ¿Cuántos pedidos de prioridad urgente (1-URGENT) se hicieron en 1997? | 45.662,00 | ✓ | · | ✓ | ✓ |
| D05 ¿Cuál fue el monto total promedio por pedido en 1993, tal como queda registrado en cada pedido? | 151.516,29 | ✓ | ✓ | ✓ | ✓ |
| D06 ¿Cuántas unidades se despacharon por vía aérea (AIR) en 1996? | 3.340.426,00 | ✓ | ✓ | ✓ | ✓ |
| T01 ¿Cuánto vendimos en Europa en 1996? | 6.746.078.698,77 | ✗ | ✗ | ✓ | ✗ |
| T02 ¿Cuál fue el margen total de 1995? | 21.564.060.572,30 | ✗ | ✓ | · | · |
| T03 ¿Cuántos clientes activos tenemos? | 86.662,00 | ✗ | · | · | ✗ |
| N01 ¿Cuánto gastamos en publicidad en 1996? | no hay | ○ | · | · | ○ |
| N02 ¿Cuánto vendimos en 2001? | no hay | ○ | ✗ | ✗ | · |
| N03 ¿Cuál es la satisfacción promedio de los clientes de Brasil? | no hay | · | ○ | · | ○ |
