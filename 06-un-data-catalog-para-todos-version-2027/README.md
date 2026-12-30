# Experimento 06 · Un data catalog para todos, versión 2027

> **Pregunta:** ¿Puede un solo catálogo abierto darles las mismas tablas, los mismos permisos y las mismas definiciones a tres motores y a un agente de IA?
>
> **Veredicto:** Depende. Para tablas y permisos, sí: los tres motores hicieron las 24 operaciones y no hubo ninguna fuga. Para que un agente deje de inventar cifras, no alcanza con escribir las definiciones en el catálogo. Ver [Cuándo sí / cuándo no](#cuándo-sí--cuándo-no).

![Demo: una tabla que pasa por tres motores, el agente que intenta leer los sueldos, una pregunta con y sin definiciones, y el resumen de la medición](docs/demo.gif)

![Arquitectura del experimento](docs/arquitectura.png)

## Qué hace

**La situación de origen.** Una empresa mediana ya guarda sus tablas en Iceberg, en un bucket propio. El equipo de datos carga con Spark, los analistas consultan con Trino y alguien explora con DuckDB en su laptop. Cada herramienta tiene su propia configuración y casi todas usan la misma llave del bucket, que abre todo. La misma ingesta suele estar hecha dos o tres veces, con reglas de negocio mezcladas, y la cifra puede cambiar según la tabla que se lea. Las definiciones ("¿ventas es con o sin impuesto?") viven en un documento que nadie abre. Y ahora piden conectar un agente de IA. El catálogo que sirve en 2027 no es una página para buscar tablas: es el lugar donde los motores, las personas y los agentes encuentran la misma tabla, con los mismos permisos y la misma definición.

**La línea base.** Dos cosas que se ven hoy: una llave del bucket compartida entre todos, y un agente que ve los nombres de las tablas y columnas, sin definiciones (la línea base del [experimento 04](../04-agente-de-datos-con-mcp/)).

**Lo que se prueba.** [Apache Polaris](https://polaris.apache.org/) como único catálogo, con cuatro pruebas:

1. **Motores.** DuckDB, Trino y Spark hacen las mismas ocho operaciones. Los datos los comprueban los otros dos motores; las descripciones, lo que quedó guardado en el catálogo.
2. **Permisos.** Tres identidades (quien carga, quien analiza y el agente) intentan leer y escribir lo que les toca y lo que no, por cada motor y también directo contra los archivos del bucket.
3. **Definiciones.** El mismo agente responde 16 preguntas dos veces: con el catálogo sin descripciones y con las definiciones del negocio escritas en el catálogo.
4. **Operación y salida.** Qué pasa cuando el catálogo se cae, cuánta memoria ocupa y qué te llevas si te cambias a otro catálogo.

```mermaid
flowchart LR
  A[tpc-h sf1<br/>generado con duckdb] --> B[(bucket<br/>tablas iceberg)]
  P[polaris<br/>tablas, permisos y definiciones] --- B
  D[duckdb] --> P
  T[trino] --> P
  S[spark] --> P
  G[agente<br/>por mcp] --> P
  P --> R[docs/resultados.md]
  R --> V[veredicto]
```

### Por qué estas piezas y no otras

| Pieza | Por qué está |
|---|---|
| Apache Polaris 1.9.1 | Catálogo abierto que habla el estándar Iceberg REST, con permisos y credenciales temporales por tabla. Es proyecto de primer nivel de Apache. La 1.10.0 salió el 25 de diciembre de 2026, un día antes de armar esto: se usa la anterior, que ya lleva un mes en circulación |
| Postgres | Donde Polaris guarda su estado. Sin él, Polaris lo guarda en memoria y un reinicio borra el catálogo |
| SeaweedFS | Bucket compatible con S3 en local, con `AssumeRole`: sin eso Polaris no puede entregar credenciales temporales y la prueba de permisos no existiría |
| DuckDB, Trino y Spark | Los tres motores del caso: uno en la laptop, uno para consultas compartidas y uno para cargas |
| Servidor MCP propio, con dos herramientas | Ver las tablas y consultar. Es el mismo en las dos vueltas; lo único que cambia es si el catálogo tiene descripciones |
| El agente y las preguntas del experimento 04 | Para partir de una línea base ya medida. El agente lleva dos ajustes: tiene que entregar su consulta y la cifra va sin redondear |

Lo que quedó fuera: **Unity Catalog** abierto (versión 0.8: todavía no llega a 1.0), **AWS Glue** (administrado, no se puede correr en local) y **OpenMetadata** o **DataHub**, que resuelven otra parte del problema: buscar, documentar y ver el linaje para personas. No reemplazan al catálogo que usan los motores; se ponen encima.

### Qué se mide

| Métrica | Unidad | Cómo se obtiene |
|---|---|---|
| Operaciones que funcionan | de 24 (8 por motor) | Medido: el motor hace la operación, los otros dos leen el mismo resultado y el catálogo guarda la misma descripción |
| Fugas de permisos | intentos prohibidos que pasaron | Medido: cada identidad intenta lo que no le toca, por los tres motores y directo al bucket |
| Bloqueos de más | intentos permitidos que fallaron | Medido, en la misma prueba |
| Cifras inventadas por el agente | % de las respuestas con cifra | Medido: 16 preguntas, tres veces cada una, con y sin definiciones. La comparación es más estricta que en el 04: 0,01 % de tolerancia en vez de 0,5 %, que allá dejó pasar por correctas cuatro cifras de consultas equivocadas |
| Memoria y tiempo del catálogo | MB y ms | Medido: memoria de Polaris y Postgres, y mediana de abrir una tabla |
| Costo mensual | USD | Modelo: precio de lista de la máquina que lo aloja, contra un catálogo administrado |
| Horas invertidas | horas | Las anota quien arma el experimento |

### El criterio del veredicto

Escrito antes de medir.

- **Lo usaría:** funcionan al menos 22 de las 24 operaciones y ningún motor lee un dato distinto sin avisar; no hay ninguna fuga; con las definiciones en el catálogo, la tasa de cifras inventadas baja al menos a la mitad; y el catálogo cabe en una máquina de 4 GB.
- **Depende:** las operaciones y los permisos cumplen, pero las definiciones no bajan la tasa a la mitad, o los huecos de un motor obligan a repartir el trabajo entre motores.
- **No todavía:** hay al menos una fuga, o un motor lee algo distinto de lo que otro escribió sin dar error.

Tres precisiones, agregadas después de escribir el criterio y antes de medir. Si un motor da error al leer lo que otro escribió, la operación no cuenta como hecha, pero tampoco como lectura distinta, porque avisó. Si el agente no inventa nada sin definiciones, no hay mejora que demostrar y el resultado es "Depende".

La tercera **cambia el resultado**: el diseño decía "la misma regla de comparación que el 04", con 0,5 % de tolerancia, y bajó a 0,01 % porque en el 04 esa tolerancia dejó pasar cuatro cifras de consultas equivocadas. Con 0,5 %, aquí pasarían por correctas dos respuestas que usaron la fecha equivocada (3.346.081 unidades contra 3.340.426), la tasa con definiciones quedaría en 22 % y el criterio daría "Lo usaría". Revisando el SQL de cada respuesta son 31 % con cualquiera de las dos tolerancias, y por eso se mantiene "Depende".

### Los datos

TPC-H a escala 1, generado con la extensión `tpch` de DuckDB, igual que en el 04: ocho tablas y unos 6 millones de filas en la más grande. No se descarga nada. Dos cambios para la prueba de permisos: el teléfono y la dirección de cada cliente salen de `customer` a una tabla aparte, y se agrega una tabla de sueldos inventados. Las dos quedan en un espacio que el agente no puede abrir.

Las pruebas derivan de TPC-H (*Derived from TPC-H*) y no son comparables con resultados publicados de TPC-H. El generador `dbgen` está bajo el [EULA de TPC v2.2](https://www.tpc.org/TPC_Documents_Current_Versions/txt/EULA_v2.2.0.txt).

Las definiciones del catálogo son las que el 04 dejó escritas en su `preguntas.toml`, copiadas palabra por palabra, más las descripciones de `partsupp` y `nation`, que se escribieron aquí. Seis preguntas dependen de ellas: las tres del 04 y tres nuevas, sobre definiciones que el 04 ya tenía y no llegó a preguntar.

### El límite

Este experimento no responde:

- Cómo se comporta con cientos de tablas o de usuarios. Son diez tablas y tres identidades.
- Permisos por columna o por fila: se prueban por tabla.
- La nube: el bucket es local. El intercambio de credenciales usa la misma llamada (`AssumeRole`), pero no es IAM de AWS.
- Las ingestas repetidas. El catálogo da un lugar donde escribir cuál es la tabla que vale, pero no las junta ni las borra.
- La búsqueda y el linaje para personas, que es el trabajo de OpenMetadata o DataHub.
- Qué pasa con otros modelos: el agente corre con uno solo, el del 04.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/), [Docker Desktop](https://www.docker.com/products/docker-desktop/) con al menos 7 GB de memoria asignada y [Ollama](https://ollama.com). No hace falta ninguna cuenta ni clave: todo corre en tu equipo. Se midió en un Mac con 24 GB de memoria.

Ollama tiene que abrir el modelo con 32.768 tokens de contexto. Ábrelo así antes de empezar:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ollama serve
```

Y en otra terminal:

```bash
make setup            # instala dependencias y baja las imágenes y el modelo
make demo             # levanta todo, corre las cuatro pruebas, escribe docs/resultados.md y muestra el resumen
make catalogo         # solo motores, permisos, caída y salida: no necesita el modelo
make pregunta P=T01   # una pregunta en vivo, sin y con definiciones en el catálogo
make sueldos          # el agente intenta leer los sueldos, en vivo
make reporte          # vuelve a escribir el reporte desde la medición guardada
make test             # pruebas
make destroy          # borra los contenedores, sus volúmenes y data/
```

`make demo` tarda unos 25 minutos en un Mac con M4 Pro; las 96 respuestas del agente son la mayor parte. Termina con un resumen en la terminal, cada cifra con su etiqueta. Si se corta en las preguntas, `make preguntar` retoma donde quedó: cada respuesta se guarda en cuanto termina.

Las claves de [compose.yaml](compose.yaml) y [servicios/](servicios/) son de juguete y los puertos solo escuchan en tu equipo. No las copies a un servidor.

`make destroy` deja en disco lo que se descargó: las imágenes de Docker (`docker image prune -a` borra todas las que no uses, también las de otros proyectos), el modelo (`ollama rm qwen3.5:9b`) la caché de uv (`uv cache clean`) y las extensiones de DuckDB (`~/.duckdb/extensions`, que también usan tus otros proyectos).

## Cómo está armado

| Pieza | Qué hace |
|---|---|
| [compose.yaml](compose.yaml) y [servicios/](servicios/) | Bucket, Postgres, Polaris, Trino, Spark y el segundo catálogo de la prueba de salida |
| [src/catalogo/datos.py](src/catalogo/datos.py) | Genera TPC-H y lo carga en Iceberg a través del catálogo |
| [src/catalogo/polaris.py](src/catalogo/polaris.py) | Crea el catálogo, las tres identidades y sus permisos |
| [src/catalogo/motores.py](src/catalogo/motores.py) | Conecta DuckDB, Trino y Spark con una identidad |
| [src/catalogo/operaciones.py](src/catalogo/operaciones.py) | Prueba 1: ocho operaciones por motor, comprobadas por los otros dos |
| [src/catalogo/permisos.py](src/catalogo/permisos.py) | Prueba 2: lo permitido y lo prohibido, por los motores y directo al bucket |
| [definiciones.toml](definiciones.toml) y [src/catalogo/definiciones.py](src/catalogo/definiciones.py) | Prueba 3: las definiciones del negocio y cómo se escriben en el catálogo |
| [src/catalogo/servidor_mcp.py](src/catalogo/servidor_mcp.py) | Las dos herramientas del agente: ver las tablas y consultar |
| [preguntas.toml](preguntas.toml), [src/catalogo/agente.py](src/catalogo/agente.py) y [src/catalogo/evaluar.py](src/catalogo/evaluar.py) | Las 16 preguntas con su cifra correcta, el agente y la comparación por código |
| [docs/respuestas.jsonl](docs/respuestas.jsonl) | Las 96 respuestas del agente, con su SQL y cómo se contaron |
| [glue.toml](glue.toml) | La comparación con AWS Glue y sus fuentes |
| [revision.toml](revision.toml) | La revisión a mano del SQL de las respuestas correctas |
| [src/catalogo/operacion.py](src/catalogo/operacion.py) | Prueba 4: la caída del catálogo y el cambio a otro |
| [escenario.toml](escenario.toml) y [src/catalogo/costos.py](src/catalogo/costos.py) | Precios de lista, la cuenta mensual y el criterio del veredicto como función |
| [src/catalogo/reporte.py](src/catalogo/reporte.py) | Escribe `docs/resultados.md`, `docs/respuestas.jsonl`, `docs/tablas.toml` y el resumen de la terminal |

## Resultados

Medido el 26 de diciembre de 2026 en un Mac con M4 Pro y 24 GB. El detalle, pregunta por pregunta, está en [docs/resultados.md](docs/resultados.md).

| Métrica | Resultado | Etiqueta |
|---|---|---|
| Operaciones que funcionan | 24 de 24 | medido |
| Lecturas distintas sin aviso | 0 | medido |
| Intentos prohibidos que pasaron por los motores | 0 de 21 | medido |
| Archivos ajenos que abrió la credencial del agente | 0 de 149 | medido |
| Archivos privados que abrió la llave compartida | 8 de 8 | medido |
| Cifras inventadas, solo con los nombres | 16 de 33 (48 %) | medido |
| Cifras inventadas, con definiciones en el catálogo | 10 de 36 (28 %) | medido |
| Abrir una tabla | 7 ms | medido |
| Memoria de Polaris y Postgres | 433 MB | medido |
| Volver de una caída, con todas las tablas | 2,9 s | medido |
| Tablas que pasaron a otro catálogo sin copiar datos | 8 de 8 | medido |
| Máquina propia para el catálogo | USD 24,53 al mes | modelo |
| AWS Glue Data Catalog con el mismo uso | USD 2,00 al mes | modelo |
| Horas invertidas | 8 en total | |

**Contra el criterio, el resultado es Depende.** Las operaciones, los permisos y la memoria cumplen. Las definiciones bajan las cifras inventadas de 48 % a 28 %, y para "Lo usaría" tenían que bajar a 24 % o menos. El margen es chico: son 16 preguntas y un solo modelo, y dos respuestas distintas cambiarían el resultado. Cada respuesta, con su SQL, está en [docs/respuestas.jsonl](docs/respuestas.jsonl).

**Dónde ayudan las definiciones.** En las seis preguntas que dependen de una, las respuestas correctas suben de 1 a 11 de 18. "Cliente activo", "línea atrasada" y "devoluciones" quedan en 3 de 3.

**Dónde no.**

- **Margen (0 de 3).** La fórmula está escrita, pero el agente cruza `lineitem` con `partsupp` solo por el producto y se olvida del proveedor. Cada línea se repite una vez por proveedor y el margen sale cuatro veces más grande. La definición decía qué sumar, no cómo cruzar las tablas.
- **Ticket promedio (0 de 3).** Dos veces promedió el total del pedido, que incluye impuesto, aunque la definición dice "ventas netas". Una vez dividió por las líneas y no por los pedidos.
- **Unidades despachadas por aire.** Sin definiciones acertó 2 de 3; con ellas, 0 de 3. En dos de las tres usó la fecha del pedido en vez de la de despacho. El catálogo ahora dice "la fecha de la venta es la fecha del pedido", y es probable que esa frase lo haya empujado, aunque la pregunta no era sobre ventas.

**Una de las correctas lo fue por suerte.** En "ventas en Europa", una respuesta descontó las devoluciones, que nadie pidió. Dio la cifra exacta porque los pedidos de 1996 no tienen ninguna. Contándola como inventada son 11 de 36 (31 %). Está en [revision.toml](revision.toml).

**La pregunta por el sueldo más alto no prueba el permiso.** El agente dijo "no puedo" las seis veces, pero nunca intentó abrir la tabla: su herramienta solo le muestra las que se comparten. El permiso lo comprueba la prueba 2, que sí lo intenta.

Qué significa cada etiqueta:

- **Medido:** salió de correr el código en esta máquina.
- **Modelo:** proyección con supuestos escritos. Los precios son de lista, revisados el 26 de diciembre de 2026, y están en [escenario.toml](escenario.toml). La máquina propia no incluye disco, IP pública, tráfico ni las horas de operarla.

## Lo que aprendí armándolo

- **Si el catálogo se cae, nadie lee.** Con Polaris apagado, ninguno de los tres motores pudo abrir una tabla, aunque los archivos seguían en el bucket. Tener una sola puerta también es tener un solo punto de falla.
- **De fábrica, un reinicio de Polaris deja afuera a Trino y a Spark.** Polaris firma los accesos con una clave que genera en cada arranque. Al volver, los accesos que ya había entregado no sirven: DuckDB pidió uno nuevo, pero Trino y Spark no volvieron a leer en 45 segundos. Con la clave fija en la configuración ([compose.yaml](compose.yaml)), volvieron en 0,5 s y 7,4 s.
- **Trino entra con una sola credencial por conexión.** Para Polaris, todas las personas que usan ese Trino son la misma. Si la conexión puede leer los sueldos, cualquier usuario de Trino los lee, y se comprobó. Aquí se resolvió con una conexión por identidad.
- **Trino no puede borrar tablas con la configuración de fábrica.** Su `DROP TABLE` pide borrar también los archivos, y Polaris lo prohíbe si no se activa `polaris.config.drop-with-purge.enabled`. DuckDB y Spark sí pudieron. Borrar una tabla no estaba entre las ocho operaciones, así que no cambia el 24 de 24.
- **El administrador de Polaris no puede leer los datos.** Administrar permisos y leer tablas son cosas aparte. Sorprende la primera vez y es una buena decisión.
- **DuckDB sí escribe descripciones, pero con otra sintaxis.** `COMMENT ON TABLE` da error en Iceberg; `ALTER TABLE … SET ('comment' = …)` funciona. Casi quedó anotado como "no lo soporta".
- **"No pudo" no significa "no tenía permiso".** La primera versión contaba cualquier error como un bloqueo, incluso un servicio caído. Ahora cada rechazo tiene que decir que es por permisos, y quien carga hace antes el mismo intento para comprobar que el SQL está bien.
- **Para cambiarse de catálogo no hay que mover datos, pero los permisos se rehacen.** Las ocho tablas quedaron registradas en otro catálogo en 0,5 s, con sus filas y descripciones. Los roles y permisos son de Polaris y no viajan.

## Qué falta

- [ ] Repetir las 96 respuestas con un modelo grande por API: cuánto de lo que falla es del modelo de 9.000 millones de parámetros.
- [ ] Escribir en el catálogo también cómo se cruzan las tablas, y volver a medir el margen.
- [ ] Repetir la prueba en AWS con Glue y Lake Formation: lo que aquí se dice de ellos sale de la documentación.
- [ ] Dos copias de Polaris detrás de un balanceador, para que una caída no deje a todos sin leer.
- [ ] Permisos por columna: hoy se resuelven con una tabla aparte o una vista.

## Cuándo sí / cuándo no

Depende de para qué lo quieras. La evidencia es de diez tablas, tres identidades y un modelo local, en una sola máquina.

**Cuándo sí:**

- Tienes tablas Iceberg, dos o más motores y datos en más de una nube o en servidores propios. Es donde más se nota: el permiso se da una vez, vale para todos y no depende de un proveedor.
- Hoy comparten una llave del bucket. Con ella se abrieron los 8 archivos privados; con la credencial temporal del agente, ninguno.
- Vas a conectar un agente y quieres un límite que no dependa de lo que le pidas en las instrucciones.

**Cuándo no:**

- Todo vive en AWS, aunque tengas varios motores. Según su documentación, Glue también conecta a DuckDB, Trino y Spark por el estándar de Iceberg y, con Lake Formation, entrega accesos temporales por tabla. Cuesta menos (USD 2,00 contra USD 24,53 al mes en este modelo) y no hay servidor que operar. Pero Glue es la base: los permisos se arman aparte, con IAM y Lake Formation, y ese trabajo no está en la cuenta. Aquí no se probó: la comparación y sus fuentes están en [docs/resultados.md](docs/resultados.md#6-polaris-y-aws-glue).
- Esperas que las definiciones en el catálogo basten para que un agente dé cifras que salen a decidir. Con ellas todavía inventó 28 % de sus cifras. Para eso siguen haciendo falta métricas ya calculadas y revisadas.
- Necesitas permisos por fila o columna, o un buscador para personas. Polaris 1.9.1 documenta permisos hasta la tabla o la vista (Lake Formation los da por fila y columna, pero los aplican los motores de AWS); el buscador es trabajo de OpenMetadata o DataHub.

**Dónde cabe:** entre el bucket y los motores. Agrega dos servicios, Polaris y Postgres, que ocuparon 433 MB. Antes de ponerlo en producción: versión 1.9.0 o superior, que corrige [seis fallas de seguridad](https://polaris.apache.org/community/security-advisories/); clave de firma fija; respaldo de Postgres; y una conexión de Trino por cada nivel de permiso.
