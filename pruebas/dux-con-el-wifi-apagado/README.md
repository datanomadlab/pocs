# dux, con el Wi-Fi apagado

> **Pregunta:** con el mismo modelo del [experimento 04](../../04-agente-de-datos-con-mcp/), ¿inventa menos que un agente propio?
>
> **Cierre:** La sigo mirando. Inventó en las mismas tres preguntas. Reconoció mejor lo que los datos no responden.

[dux](https://github.com/duckdb/dux) es la aplicación de escritorio de DuckDB: le preguntas en lenguaje natural y un modelo que corre en tu equipo escribe y ejecuta el SQL. Es una versión preliminar. Esta es una prueba corta: una primera impresión, no una recomendación.

## Qué se hizo

Las 12 preguntas del experimento 04, sobre el mismo data warehouse (derivado de TPC-H), una conversación nueva por pregunta y sin acceso a internet. Dos vueltas: la primera se compara con el 04 y la segunda dice si la respuesta es estable. Cada respuesta se revisó a mano junto con su SQL.

## Resultado

Medido el 31 de diciembre de 2026 en un Mac con M4 Pro y 24 GB, con dux 0.4.1 y Qwen3.5 9B.

| | Agente del 04, SQL directo | dux | dux, con la definición en la pregunta |
|---|---|---|---|
| Correctas | 6 de 9 | 6 de 9 | |
| Cifras inventadas | 3 de 12 | 3 de 12 | |
| De ellas, con trampa de definición | 3 de 3 | 3 de 3 | 1 de 3 |
| "No puedo" bien dados | 2 de 3 | 3 de 3 | |
| Sin cerrar | 1 de 12 | 0 de 12 | |

Las dos vueltas dieron las mismas cifras. En 11 de 12 preguntas, el texto y el SQL también fueron iguales.

**Qué inventó:**

- **Ventas en Europa:** restó el impuesto como si fuera otro descuento. Da 4 % menos.
- **Margen de 1995:** sumó ventas y las llamó margen; la consulta no usa ningún costo. Da 48 % más.
- **Clientes activos:** contó todos los clientes, hayan comprado o no. Da 73 % más.

**Con la definición escrita en la pregunta** acertó ventas y clientes activos. En el margen agregó un filtro que nadie pidió (solo líneas con estado `O`) y dio 46 % menos. También contó por fecha de despacho y no de pedido, pero eso casi no pesa: sin el filtro quedaba a 0,1 % de la cifra correcta. Esta parte se agregó después de ver los resultados.

## Lo que no es igual entre los dos

- El modelo es el mismo, pero el archivo no: dux usa la compresión Q4_K_M y el 04 usó la de Ollama. Los dos corren sin la etapa de razonamiento.
- dux tiene un máximo de 8 pasos por pregunta; el agente del 04, 12.
- El agente del 04 recibía la instrucción de decir "no puedo". dux trae las suyas.
- Los tiempos no se comparan: aquí el modelo se carga de nuevo en cada pregunta (mediana de 22 s con la carga incluida).
- Son 12 preguntas. Una de diferencia en "no puedo" es una señal, no una tasa.

## Correrlo

Necesitas un Mac con 16 GB o más, [dux](https://github.com/duckdb/dux/releases) con su modelo Qwen3.5 9B ya descargado, y el data warehouse del experimento 04.

```bash
python3 prueba.py medir     # las 12 preguntas, dos vueltas; retoma donde quedó
python3 prueba.py definir   # las tres con trampa, con su definición
python3 prueba.py resumen
```

`respuestas.json` y `con-definicion.json` traen lo medido; bórralos para partir de cero. Las respuestas son texto libre, así que la clase de cada una se anota a mano en `revision.json`. [sin_red.sb](sin_red.sb) corta la red de dux durante la prueba y deja abierta solo la del propio equipo, donde corre el modelo.
