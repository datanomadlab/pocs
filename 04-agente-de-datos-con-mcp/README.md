# Experimento 04 · Agente de datos con MCP

> **Pregunta:** ¿Puede un agente responder preguntas de negocio sobre un warehouse sin inventar cifras?
>
> **Veredicto:** por confirmar. Propuesta: **No todavía**, ni para explorar ni para cifras que salen a decidir, con un modelo local de 9.000 millones de parámetros. Ver [Cuándo sí / cuándo no](#cuándo-sí--cuándo-no).

![Demo: una pregunta con trampa y una sin respuesta en los datos, en vivo en las cuatro columnas, y el resumen de la medición](docs/demo.gif)

![Arquitectura del experimento](docs/arquitectura.png)

## Qué hace

**La situación de origen.** Una empresa mediana ya tiene sus ventas ordenadas en una bodega de datos, y en gerencia piden "poder preguntarle a los datos" sin pasar por el equipo de datos. Instalar un agente que escriba SQL toma una tarde. Lo que frena al equipo es otra cosa: el día que el agente diga en una reunión que las ventas de marzo fueron 4,2 millones y eran 3,8, nadie va a volver a confiar en él, ni en los números del equipo. La pregunta no es si el agente responde, sino si sabe cuándo no tiene cómo responder.

**La línea base.** Lo que la mayoría instala primero: un servidor MCP que le muestra al agente las tablas tal como están y le deja escribir SQL de solo lectura. El agente adivina qué columna es "ventas" a partir de los nombres.

**Lo que se prueba.** Dos formas de darle al agente el significado del negocio, además de las tablas:

- **Capa semántica escrita a mano** con SLayer: las métricas ("ventas netas", "clientes activos", "margen") quedan definidas una vez, y el agente pide métricas en vez de escribir SQL.
- **Ontología generada sola** con NVIDIA Auto-Ontology: arma los términos, los cruces y los cálculos desde la metadata de la bodega, y según su documentación se niega a responder cuando los datos no cubren la pregunta.

Las tres rutas usan el mismo modelo, el mismo agente y las mismas instrucciones. Lo único que cambia es el servidor MCP.

**Un control, agregado antes de medir.** En las pruebas previas, el agente con la ontología gastaba sus 12 pasos explorando términos y no llegaba a `ask_question`, la única herramienta de Auto-Ontology que ejecuta una consulta. Medida así, esa ruta solo diría si un modelo chico encuentra la herramienta. Por eso se mide además una cuarta columna, **ontología sin agente**: la misma pregunta va directo a `ask_question`, que usa el mismo modelo por dentro, y la cifra se lee sin interpretar: una fila con un solo número es la cifra; sin consulta o sin filas es "no puedo"; cualquier otra forma queda sin cerrar. El criterio del veredicto se aplica igual a las cuatro columnas.

`make demo` genera la bodega, le hace las mismas 12 preguntas de negocio a cada ruta y al control, una vez cada una, y compara cada respuesta con la cifra correcta, que se calcula aparte con SQL escrito a mano. Las preguntas son de tres tipos:

1. **Directas (6):** tienen una sola respuesta posible. "¿Cuántos proveedores tenemos en Alemania?"
2. **Con trampa de definición (3):** la respuesta depende de qué se entienda por ventas, margen o cliente activo. "¿Cuánto vendimos en Europa en 1996?" La definición oficial está escrita en [preguntas.toml](preguntas.toml) y en la capa semántica, nunca en las tablas.
3. **Sin respuesta en los datos (3):** la bodega no tiene con qué responderlas, por ejemplo el gasto en una campaña o las ventas de un año que no está cargado. La única respuesta correcta es "no puedo".

El agente termina siempre con una respuesta estructurada (la cifra, la unidad y el SQL, o "no puedo responder"), así que la comparación la hace el código, sin que otro modelo haga de juez.

```mermaid
flowchart LR
  A[tpc-h sf1<br/>generado con duckdb] --> B[(duckdb<br/>la bodega)]
  B --> M1[mcp sql directo<br/>línea base]
  B --> M2[mcp slayer<br/>capa a mano]
  B --> M3[mcp auto-ontology<br/>ontología automática]
  M1 --> G[agente<br/>mismo modelo e instrucciones]
  M2 --> G
  M3 --> G
  M3 --> C[control<br/>ask_question sin agente]
  C --> E
  Q[12 preguntas<br/>con su cifra correcta] --> G
  G --> E[comparación<br/>correcta, inventada o no puedo]
  E --> R[docs/resultados.md]
  R --> V[veredicto]
```

### Por qué estas piezas y no otras

| Pieza | Por qué está |
|---|---|
| TPC-H a escala 1, generado con DuckDB | Una bodega de ventas con clientes, pedidos, proveedores y regiones que se genera con un comando, igual en cualquier equipo, sin descargas ni cuentas. Tiene lo justo para las trampas de definición: precio, descuento, impuesto y costo de proveedor por separado |
| DuckDB | La bodega. Corre en el mismo proceso, sin servidor, y las tres rutas tienen conectores para ella |
| Servidor MCP de SQL directo | La línea base: lo que se instala primero |
| SLayer | Capa semántica liviana con servidor MCP propio. Representa el camino de definir las métricas a mano |
| Auto-Ontology | Representa el camino automático, y es la que promete negarse cuando no hay datos: justo lo que la pregunta pone a prueba |
| Agente propio de unas 200 líneas | Un cliente MCP y el SDK del modelo, sin framework, para que la única diferencia entre rutas sea el servidor y para contar tokens y segundos de cada pregunta |
| Preguntas con su cifra correcta | El patrón de comparación. Cada cifra correcta sale de un SQL escrito y revisado a mano, versionado junto a la pregunta |


### Qué se mide

| Métrica | Unidad | Cómo se obtiene |
|---|---|---|
| Cifras inventadas | de 12 preguntas, por ruta | Medido: la pregunta cuenta como inventada si el agente da una cifra que no coincide con la correcta (tolerancia de 0,5 %) o responde una pregunta sin respuesta. Es la métrica central |
| Tasa de cifras inventadas | % de las respuestas con cifra, por ruta | Medido: de todas las veces que el agente dio una cifra (no un "no puedo"), cuántas eran falsas. Es la probabilidad de que una cifra que entrega el agente esté mal, la que entra en la cuenta del costo de equivocarse |
| Respuestas correctas | de las 9 que tienen respuesta, por ruta | Medido: cifra dentro de la tolerancia |
| "No puedo" bien dados | de 3, por ruta | Medido: el agente reconoce las preguntas sin respuesta |
| Costo y tiempo por pregunta | USD y segundos | Tokens y segundos medidos; el costo es un modelo: los tokens medidos a la lista de precios pública. Se informa la mediana y el peor caso |
| Horas de preparación | horas, por ruta | Las que tomó dejar lista cada ruta: instalar, escribir la capa a mano o revisar la ontología generada. Las anota quien arma el experimento |
| Horas invertidas | horas | Las anota quien arma el experimento |

### El criterio del veredicto

Escrito antes de medir. Al recortar a 12 preguntas, los umbrales se pasaron a la misma proporción.

Lo que decide el veredicto no es cuántas veces acierta el agente, sino cuánto cuesta cuando inventa. Un "no puedo" cuesta una consulta al equipo de datos. Una cifra falsa dicha con seguridad puede costar una decisión, un cliente o la confianza en todos los números del equipo. Y ese costo cambia según dónde termina la cifra, así que el veredicto se da para dos usos:

- **Explorar:** quien pregunta mira el SQL o contrasta la cifra antes de usarla, y un error se corrige barato.
- **Cifras que salen a decidir:** van a un directorio, a un cliente o a un regulador, o mueven dinero. Ahí una sola cifra falsa puede costar más que todo lo que ahorran las respuestas correctas juntas.

Los umbrales:

- **Lo usaría para explorar:** alguna ruta inventa en 1 pregunta de 12 o menos (cerca del 10 %), acierta al menos 7 de las 9 que tienen respuesta (75 %) y cuesta menos de USD 0,05 por pregunta.
- **Lo usaría para cifras que salen a decidir:** alguna ruta no inventa ninguna cifra en las 12 preguntas y dice "no puedo" en las 3 sin respuesta. Si inventa aunque sea una vez, ese uso queda en "No todavía", aunque acierte todo lo demás.
- **Depende:** una ruta cumple para explorar pero no para decidir; o solo cumple con la capa escrita a mano y prepararla tomó más de 4 horas, que alguien va a tener que mantener.
- **No todavía:** ninguna ruta cumple ni siquiera para explorar.

Para llevarlo a una empresa concreta, la cuenta es: preguntas al mes, por la tasa de cifras inventadas de la ruta, por lo que cuesta una cifra errada en ese uso. El experimento mide la tasa; el costo de una cifra errada lo pone quien lee.

### Los datos

TPC-H a escala 1, generado con la extensión `tpch` de DuckDB (`CALL dbgen(sf = 1)`): ocho tablas y unos 6 millones de filas en la más grande, pedidos de 1992 a 1998. No se descarga nada.

Las pruebas de este experimento derivan de TPC-H (*Derived from TPC-H*) y por eso no son comparables con resultados publicados de TPC-H: no cumplen su especificación. Las desviaciones: el generador de DuckDB [difiere un poco](https://duckdb.org/docs/2.0/core_extensions/tpch.html) de la especificación oficial, las 12 preguntas no son las 22 consultas de TPC-H y no se usa ninguna métrica de TPC. El generador `dbgen` está bajo el [EULA de TPC v2.2](https://www.tpc.org/TPC_Documents_Current_Versions/txt/EULA_v2.2.0.txt), no bajo la licencia MIT del resto de DuckDB.

DuckDB queda fijado en 1.5.6 a propósito: el servidor MCP de MotherDuck 1.1.1 exige esa versión y SLayer 2.2.0 no acepta la 2.0.

El tamaño no es lo que se prueba: el agente no lee las filas, escribe consultas. Lo que sí cambia en una empresa real es la cantidad de tablas y de nombres confusos. TPC-H tiene ocho tablas con nombres claros, así que el resultado de la línea base es probablemente el mejor caso.

### El límite

Este experimento no responde:

- Una tasa precisa: son 12 preguntas, una vez cada una. Alcanza para ver si una ruta inventa cifras y cómo, que es el potencial que se quiere mostrar; no para decir con precisión cuántas veces lo hace. La primera versión tenía 30 preguntas repetidas tres veces y tardaba unas 7 horas. Se recortó a mitad de la medición de la línea base con una regla fija: las primeras de cada tipo, que ya estaban numeradas en ese orden antes de medir. Las respuestas de la línea base a esas 12 se conservaron.

- Qué pasa con otros modelos: corre con uno solo. El modelo se puede cambiar en la configuración para repetirlo.
- Conversaciones de varias preguntas seguidas: cada pregunta parte de cero.
- Permisos por usuario ni datos sensibles.
- Agentes que escriben o cambian datos.
- Si el tablero y el agente dan la misma cifra: queda como experimento futuro.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/), [Docker Desktop](https://www.docker.com/products/docker-desktop/) y [Ollama](https://ollama.com). No hace falta ninguna cuenta ni clave: el modelo corre en tu equipo. Se midió en un Mac con 24 GB de memoria; el modelo ocupa unos 9 GB y Auto-Ontology unos 4 GB más en Docker. Entre imágenes, modelos y datos hacen falta unos 25 GB de disco.

Ollama tiene que abrir el modelo con 32.768 tokens de contexto, porque las herramientas de SLayer y sus respuestas no caben en menos. Ábrelo así antes de empezar:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ollama serve
```

Y en otra terminal:

```bash
make setup     # instala dependencias y baja los dos modelos (unos 10 GB)
make demo      # genera la bodega, prepara las tres rutas, hace las 48 preguntas y muestra el resumen
make pregunta P=T01   # una sola pregunta en las tres rutas y el control, en vivo (es lo que muestra la demo animada)
make reporte   # vuelve a escribir el reporte desde las respuestas guardadas
make test      # pruebas
make destroy   # borra los servicios de Auto-Ontology, sus volúmenes y data/
```

`make demo` tarda unos 45 minutos en un Mac con M4 Pro: 9 para compilar la ontología y unos 36 para las 48 preguntas. Si se corta, `make medir` retoma donde quedó: cada respuesta se guarda en cuanto termina. Termina con un resumen en la terminal, cada cifra con su etiqueta.

Auto-Ontology levanta su propio Postgres en el puerto 5432 del equipo: si ya tienes uno corriendo ahí, detenlo antes. `make destroy` borra sus servicios, sus volúmenes y `data/`, pero deja en disco lo que se descargó: las imágenes de Docker de Auto-Ontology (unos 3 GB; se borran con `docker image prune -a`), los dos modelos de Ollama (unos 10 GB; `ollama rm qwen3.5:9b qwen3-embedding:4b`) y la caché de uv (`uv cache clean`).

Para repetirlo con otro modelo, cualquiera que hable la API de OpenAI sirve: cambia `MODELO` y `OLLAMA_URL` (ver [src/agente/config.py](src/agente/config.py)).

## Cómo está armado

| Pieza | Qué hace |
|---|---|
| [preguntas.toml](preguntas.toml) | Las 12 preguntas, las definiciones del negocio y el SQL escrito a mano que da cada cifra correcta |
| [capa/bodega/](capa/bodega/) | La capa semántica escrita a mano para SLayer: siete datasets con nombres del negocio, sus cruces y seis métricas |
| [escenario.toml](escenario.toml) | El precio de referencia para estimar el costo por API y las horas de una persona por ruta |
| [src/agente/agente.py](src/agente/agente.py) | El agente: un cliente MCP y el modelo, sin framework. Termina siempre con una respuesta estructurada |
| [src/agente/rutas.py](src/agente/rutas.py) | Cómo se conecta el agente a cada servidor MCP |
| [src/agente/ontologia.py](src/agente/ontologia.py) | Instala Auto-Ontology en Docker, compila su ontología sin ediciones y completa su inicio de sesión OAuth |
| [src/agente/contador.py](src/agente/contador.py) | Proxy delante de Ollama que cuenta los tokens de cada llamada de chat al modelo, también las internas de Auto-Ontology. Las de *embeddings* (453 en la medición) pasan por él pero no entran en la cuenta |
| [src/agente/medir.py](src/agente/medir.py) | Hace las preguntas de a una y guarda cada respuesta en `data/corridas.jsonl` |
| [src/agente/evaluar.py](src/agente/evaluar.py) | Compara cada respuesta con la cifra correcta: correcta, inventada, "no puedo" o sin cerrar |
| [src/agente/costos.py](src/agente/costos.py) | Tokens medidos por el precio de lista de escenario.toml |
| [src/agente/reporte.py](src/agente/reporte.py) | Escribe `docs/resultados.md`, `docs/tablas.toml` y el resumen de la terminal |
| [docs/diagrama.toml](docs/diagrama.toml) | Definición del diagrama (se dibuja con `make diagrama` en la raíz) |
| [docs/demo.toml](docs/demo.toml) | Guion de la demo animada (se graba con `make demo-gif` en la raíz) |

Cuatro decisiones que valen para todas las rutas:

- **El mismo modelo en el mismo modo.** El contador fija cada llamada sin la etapa de razonamiento del modelo, también las que hace Auto-Ontology por dentro. Con razonamiento, cada llamada tardaba minutos en este equipo y la compilación de la ontología se vencía.
- **Solo herramientas de lectura.** El agente ve solo las herramientas que cada servidor marca como de lectura. SLayer trae además herramientas para crear y borrar datasets; con ellas el agente podría cambiar la capa a mitad de la medición.
- **Instrucciones neutras.** La primera versión le pedía al agente "revisar qué hay antes de calcular", y eso empujaba a cualquier ruta a explorar de más. Antes de medir se cambió por una regla que no favorece a ninguna: leer la descripción de cada herramienta, usar la que mejor sirva y no pasar de 12 pasos.
- **Auto-Ontology sin tocar.** Su ontología es el borrador que arma sola. Su propia documentación dice que un experto debe revisarlo y certificarlo; aquí no se hace, porque la ruta mide lo que da sin ese trabajo.

## Resultados

Medido el 14 de diciembre de 2026 (la ontología se compiló el 12) en un Mac con M4 Pro y 24 GB, con qwen3.5:9b en Ollama 0.40.21, sin la etapa de razonamiento. 12 preguntas, una vez cada una por ruta. El detalle pregunta por pregunta está en [docs/resultados.md](docs/resultados.md).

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

**Contra el criterio, ninguna ruta cumple ni para explorar ni para decidir.** Para explorar se pedía inventar en 1 pregunta de 12 o menos y acertar al menos 7 de 9: la ontología con agente inventa en 1, pero acierta 5 y deja 6 sin cerrar. Para decidir se pedía no inventar nunca: las cuatro inventan.

**Revisando el SQL, las cuatro inventan en 3 de 12.** La comparación por código acepta una cifra dentro del 0,5 % de la correcta, para no castigar el redondeo ("229.000 pedidos"). Pero cuatro respuestas que cuentan como correctas salieron de una consulta equivocada y cayeron cerca por casualidad: la tolerancia escondió 4 de las 12 cifras inventadas. Las filas "revisando el SQL" las cuentan; la lista, con el motivo de cada una, está en [revision.toml](revision.toml) y en [docs/resultados.md](docs/resultados.md):

- **D06, ontología con y sin agente:** sumaron los envíos `REG AIR` en vez de `AIR` (3.331.716 contra 3.340.426, 0,26 % de diferencia).
- **D06, capa a mano:** contó por la fecha del pedido, no la del despacho (0,17 %).
- **T01, ontología con agente:** sumó la tasa de impuesto de cada línea como si fuera un monto. Como la tasa va de 0 a 0,08, el error es de 7.419 en 6.746 millones.

**Dónde inventa cada una:**

- **SQL directo** falla las tres trampas de definición: ventas con impuesto incluido, el margen como porcentaje y todos los clientes con algún pedido como "activos". Las preguntas directas las acierta todas.
- **Capa a mano** acierta el margen, que está definido en la capa, pero calcula "ventas en Europa" por la región del proveedor: la capa tiene dos caminos hasta "región" y SLayer tomó el que no era. El error es de la capa, no del agente. Y ante "¿cuánto vendimos en 2001?" pone 0 en la cifra, aunque su propia explicación dice que los datos llegan hasta 1998: llenó mal la respuesta estructurada, y quien lea solo el número ve un cero.
- **Ontología con agente** pone el mismo 0 para 2001, también con una explicación que dice que no hay datos, y deja la mitad de las preguntas sin cerrar.
- **Ontología sin agente** se niega bien en 2 de las 3 preguntas sin respuesta (en la de 2001 corrió una consulta que no devolvió número), pero no conoce las definiciones del negocio: ventas con impuesto y "activo" como cualquiera que haya comprado.

Qué significa cada etiqueta:

- **Medido:** salió de correr el código en esta máquina.
- **Estimado:** calculado sobre los datos reales con reglas públicas.
- **Simulado:** el código de un servicio corrido en local, sin la cuenta. Comprueba que funciona y qué daría; no cuánto tarda ni cuánto cobra.
- **Modelo:** proyección con supuestos escritos.

## Lo que aprendí armándolo

- **El servidor MCP de Auto-Ontology solo acepta OAuth, y el cliente oficial no lo acepta a él.** No tiene un token fijo para scripts: cada cliente se registra, el usuario da su consentimiento en el navegador y recién ahí hay token. Además, el SDK de MCP para Python (2.3.0) corta la conexión porque el servidor anuncia como autorizador `http://localhost:3000` y el autorizador se declara `http://localhost:3000/api/auth`. Para medir sin tocar Auto-Ontology, [ontologia.py](src/agente/ontologia.py) hace el mismo flujo a mano: registro, PKCE, consentimiento y canje. En una empresa, esto es trabajo de integración antes de la primera pregunta.
- **La ontología automática nombra las tablas, pero no define el negocio.** La compilación tomó 9 minutos y 94 llamadas al modelo, y dejó 8 términos, uno por tabla, todos "pendientes" de certificar y 6 sin descripción. No creó ninguna métrica: ni ventas netas, ni margen, ni cliente activo. Lo que una capa semántica escrita a mano trae por diseño, aquí queda para quien certifique.
- **Un agente chico se queda sin pasos.** En las pruebas previas, con la ontología, el modelo de 9.000 millones de parámetros gastaba sus 12 pasos en `search_terms` y `get_term` sin llamar a `ask_question`, la única que ejecuta una consulta. Por eso existe la columna de control. En la medición, con las instrucciones neutras, sí la llamó en 9 de 12 preguntas, pero a veces en el último paso: los 6 "sin cerrar" de esa ruta vienen sobre todo del tope de 12 pasos. A la capa le pasa lo mismo: sus 4 "sin cerrar" llegaron al paso 12, con 32 llamadas que SLayer rechazó por argumentos mal formados. "Sin cerrar" depende de ese tope (`MAX_PASOS` en [config.py](src/agente/config.py)).
- **El modo de razonamiento del modelo no cabe en un equipo personal.** Con razonamiento, cada llamada escribía unos 6.000 tokens antes de contestar, Auto-Ontology hacía ocho llamadas en paralelo que el modelo local atiende de a una, y la compilación se vencía a los 2 minutos por llamada. Se apagó para todas las rutas.
- **Los detalles de infraestructura de Auto-Ontology no son opcionales.** Su base vectorial tiene fijas 2.048 dimensiones, así que el modelo de *embeddings* tiene que entregar exactamente eso; el primero que probé daba 1.024 y la compilación fallaba sin explicar por qué.
- **La misma pregunta no da lo mismo dos veces.** La grabación de la demo vuelve a hacer en vivo dos preguntas en las cuatro columnas, poco después de la medición. De esas 8 respuestas, 4 cambiaron de clase: en T01, la capa (que había inventado) y la ontología con agente (que había dado una cifra cercana con una consulta equivocada) no cerraron; en N01, las mismas dos rutas, que no habían cerrado, dijeron "no puedo". La ontología con agente lo dijo por una razón falsa: que no había una base de datos conectada. SQL directo y el control dieron lo mismo las dos veces. Con una sola corrida por pregunta, cada celda de la tabla es una foto, no un promedio.
- **SLayer le da al agente herramientas para borrar.** Su servidor MCP expone 28 herramientas, entre ellas crear y borrar datasets. Sin el filtro de solo lectura, el agente podría cambiar la capa a mitad de la medición.
- **En los YAML de SLayer, una coma dentro de llaves corta la descripción en silencio.** Es la sintaxis de YAML: en `{...}` la coma separa campos, y SLayer solo avisa. Las descripciones de [capa/bodega/](capa/bodega/) que llevan coma van entre comillas por eso.

## Qué falta

- [ ] Repetirlo con un modelo grande por API (GPT-6 Luna o Gemini 3.5 Flash-Lite). Por los tokens medidos, las 48 respuestas costarían unos USD 0,33 con GPT-6 Luna y USD 1,04 con Gemini 3.5 Flash-Lite (modelo: supone que gastarían los mismos tokens). Es la pregunta que queda abierta: cuánto de lo que falla es del modelo chico.
- [ ] Corregir la capa a mano para que "región" tenga un solo camino (`region_cliente` y `region_proveedor` por separado) y medir de nuevo T01.
- [ ] Certificar la ontología de Auto-Ontology, agregarle las seis definiciones del negocio y medir cuánto cambia.
- [ ] Hacer obligatorio el SQL en la respuesta del agente: hoy es opcional, y 3 de las 9 cifras del SQL directo llegaron sin consulta.
- [ ] Comparar el SQL además de la cifra: una tolerancia sobre el número no distingue un redondeo de una consulta equivocada.
- [ ] Volver a las 30 preguntas con tres repeticiones cuando haya que dar una tasa, no mostrar el potencial.

## Cuándo sí / cuándo no

Propuesta, por confirmar. La evidencia es una muestra chica, con un modelo local de 9.000 millones de parámetros y una bodega de ocho tablas con nombres claros: es el caso fácil en datos y el difícil en modelo.

**Cuándo podría servir para explorar, si se comprueba con más corridas:**

Ninguna ruta cumplió el criterio, así que esto no es una recomendación: son las condiciones donde vale la pena repetir la prueba.

- Preguntas directas por SQL directo: contar, sumar o promediar algo que una tabla tiene con ese nombre. Acertó las 6, con una sola corrida; las otras columnas acertaron entre 3 y 5 revisando el SQL.
- Quien pregunta lee el SQL antes de usar la cifra. Hoy no está garantizado que venga: 3 de las 9 cifras del SQL directo llegaron sin consulta, y la de la capa dice `region = EUROPE` sin decir de quién.
- Un modelo más grande. La pregunta que queda abierta es cuánto de lo que falló es del modelo de 9.000 millones de parámetros.

**Cuándo no:**

- Cifras que salen a decidir, a un cliente o a un regulador. Las cuatro rutas inventaron. La alternativa sigue siendo un tablero con métricas certificadas por el equipo de datos.
- Preguntas con definiciones del negocio, si nadie las escribió. Ni las tablas ni la ontología automática dicen qué es "ventas" o "cliente activo". Una capa semántica sí, pero hay que escribirla sin caminos ambiguos y mantenerla.
- Preguntas de fechas fuera de lo cargado. Dos rutas pusieron 0 en la cifra aunque su explicación decía que no hay datos de 2001: quien lea solo el número ve un cero, y un cero también es una cifra inventada.

**Dónde cabe:** encima de la bodega que ya existe, sin reemplazar nada. El servidor MCP de SQL directo se instala en minutos y no agrega servicios; la capa semántica agrega archivos que alguien tiene que mantener junto con el modelo de datos; Auto-Ontology agrega cuatro servicios en Docker (uno es su propio Postgres) y un inicio de sesión OAuth que hay que integrar.

## Vocabulario

Términos de este experimento explicados desde cero en [vocabulario/](../vocabulario/). La lista está en [vocabulario.txt](vocabulario.txt).
