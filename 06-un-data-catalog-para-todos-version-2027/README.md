# Experimento 06 · Un data catalog para todos, versión 2027

> **Pregunta:** ¿Puede un solo catálogo abierto darles las mismas tablas, los mismos permisos y las mismas definiciones a tres motores y a un agente de IA?
>
> **Veredicto:** pendiente.

![Demo: make demo de punta a punta y make destroy](docs/demo.gif)

![Arquitectura del experimento](docs/arquitectura.png)

## Qué hace

**La situación de origen.** Una empresa mediana ya guarda sus tablas en Iceberg, en un bucket propio. El equipo de datos carga con Spark, los analistas consultan con Trino y alguien explora con DuckDB en su laptop. Cada herramienta tiene su propia configuración y casi todas usan la misma llave del bucket, que abre todo. Las definiciones ("¿ventas es con o sin impuesto?") viven en un documento que nadie abre. Y ahora piden conectar un agente de IA. El catálogo que sirve en 2027 no es una página para buscar tablas: es el lugar donde los motores, las personas y los agentes encuentran la misma tabla, con los mismos permisos y la misma definición.

**La línea base.** Dos cosas que se ven hoy: una llave del bucket compartida entre todos, y un agente que ve los nombres de las tablas y columnas, sin definiciones (la línea base del [experimento 04](../04-agente-de-datos-con-mcp/)).

**Lo que se prueba.** [Apache Polaris](https://polaris.apache.org/) como único catálogo, con cuatro pruebas:

1. **Motores.** DuckDB, Trino y Spark hacen las mismas ocho operaciones sobre las mismas tablas, y los otros dos comprueban el resultado.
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
| El agente y las preguntas del experimento 04 | Para partir de una línea base ya medida |

Lo que quedó fuera: **Unity Catalog** abierto (versión 0.8: todavía no llega a 1.0), **AWS Glue** (administrado, no se puede correr en local) y **OpenMetadata** o **DataHub**, que resuelven otra parte del problema: buscar, documentar y ver el linaje para personas. No reemplazan al catálogo que usan los motores; se ponen encima.

### Qué se mide

| Métrica | Unidad | Cómo se obtiene |
|---|---|---|
| Operaciones que funcionan | de 24 (8 por motor) | Medido: el motor hace la operación y los otros dos leen el mismo resultado |
| Fugas de permisos | intentos prohibidos que pasaron | Medido: cada identidad intenta lo que no le toca, por los tres motores y directo al bucket |
| Bloqueos de más | intentos permitidos que fallaron | Medido, en la misma prueba |
| Cifras inventadas por el agente | % de las respuestas con cifra | Medido: 16 preguntas, tres veces cada una, con y sin definiciones. Misma regla de comparación que el 04 |
| Memoria y tiempo del catálogo | MB y ms | Medido: memoria de Polaris y Postgres, y mediana de abrir una tabla |
| Costo mensual | USD | Modelo: precio de lista de la máquina que lo aloja, contra un catálogo administrado |
| Horas invertidas | horas | Las anota quien arma el experimento |

### El criterio del veredicto

Escrito antes de medir.

- **Lo usaría:** funcionan al menos 22 de las 24 operaciones y ningún motor lee un dato distinto sin avisar; no hay ninguna fuga; con las definiciones en el catálogo, la tasa de cifras inventadas baja al menos a la mitad; y el catálogo cabe en una máquina de 4 GB.
- **Depende:** las operaciones y los permisos cumplen, pero las definiciones no bajan la tasa a la mitad, o los huecos de un motor obligan a repartir el trabajo entre motores.
- **No todavía:** hay al menos una fuga, o un motor lee algo distinto de lo que otro escribió sin dar error.

### Los datos

TPC-H a escala 1, generado con la extensión `tpch` de DuckDB, igual que en el 04: ocho tablas y unos 6 millones de filas en la más grande. No se descarga nada. Dos cambios para la prueba de permisos: el teléfono y la dirección de cada cliente salen de `customer` a una tabla aparte, y se agrega una tabla de sueldos inventados. Las dos quedan en un espacio que el agente no puede abrir.

Las pruebas derivan de TPC-H (*Derived from TPC-H*) y no son comparables con resultados publicados de TPC-H. El generador `dbgen` está bajo el [EULA de TPC v2.2](https://www.tpc.org/TPC_Documents_Current_Versions/txt/EULA_v2.2.0.txt).

Las definiciones del catálogo son las que el 04 dejó escritas en su `preguntas.toml`, copiadas palabra por palabra. Seis preguntas dependen de ellas: las tres del 04 y tres nuevas, sobre definiciones que el 04 ya tenía y no llegó a preguntar.

### El límite

Este experimento no responde:

- Cómo se comporta con cientos de tablas o de usuarios. Son diez tablas y tres identidades.
- Permisos por columna o por fila: se prueban por tabla.
- La nube: el bucket es local. El intercambio de credenciales usa la misma llamada (`AssumeRole`), pero no es IAM de AWS.
- La búsqueda y el linaje para personas, que es el trabajo de OpenMetadata o DataHub.
- Qué pasa con otros modelos: el agente corre con uno solo, el del 04.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/). No hace falta ninguna cuenta en la nube.

```bash
make setup    # instala dependencias
make demo     # descarga los datos, corre el experimento, escribe docs/resultados.md y muestra el resumen
make test     # pruebas
make destroy  # borra data/ y lo que se haya creado en la nube
```

`make demo` termina con un resumen en la terminal: cada cifra con su etiqueta (medido, estimado, simulado o modelo).

## Cómo está armado

| Pieza | Qué hace |
|---|---|
| [src/catalogo/config.py](src/catalogo/config.py) | Rutas y lo configurable |
| [src/catalogo/formato.py](src/catalogo/formato.py) | Números en formato español (1.234,5), milisegundos, MB y dólares |
| [src/catalogo/reporte.py](src/catalogo/reporte.py) | Escribe `docs/resultados.md`, `docs/tablas.toml` y el resumen de la terminal |
| [docs/diagrama.toml](docs/diagrama.toml) | Definición del diagrama (se dibuja con `make diagrama` en la raíz) |
| [docs/demo.toml](docs/demo.toml) | Guion de la demo animada (se graba con `make demo-gif` en la raíz) |

## Resultados

Por completar con los números de [docs/resultados.md](docs/resultados.md).

| Métrica | Opción A | Opción B |
|---|---|---|
| | | |
| Horas invertidas | por completar | |

Qué significa cada etiqueta:

- **Medido:** salió de correr el código en esta máquina.
- **Estimado:** calculado sobre los datos reales con reglas públicas.
- **Simulado:** el código de un servicio corrido en local, sin la cuenta. Comprueba que funciona y qué daría; no cuánto tarda ni cuánto cobra.
- **Modelo:** proyección con supuestos escritos.

## Lo que aprendí armándolo

Por completar.

## Qué falta

- [ ] Por completar.

## Cuándo sí / cuándo no

Por completar junto con el veredicto.

## Vocabulario

Términos de este experimento explicados desde cero en [vocabulario/](../vocabulario/). La lista está en [vocabulario.txt](vocabulario.txt).
