# Experimento 05 · Iceberg ya ganó, ¿y DuckLake?

> **Pregunta:** Si los datos llegan de a pocas filas, ¿DuckLake evita los archivos chicos que deja Iceberg, y cuánto mantenimiento ahorra?
>
> **Veredicto:** Depende. Iceberg gana, y DuckLake sirve en un caso acotado. Con lotes de hasta 10 filas, DuckLake no dejó ningún archivo donde Iceberg dejó 5.775. Pero limpiar ese día de Iceberg tomó 3,4 segundos, en local y con una sola tabla: el problema existe y se resuelve con una tarea programada. Ver [Cuándo sí / cuándo no](#cuándo-sí--cuándo-no).

![Demo: una hora de inserts en los dos formatos contando archivos, y la medición de un día completo con su resumen](docs/demo.gif)

![Arquitectura del experimento](docs/arquitectura.png)

## Qué hace

**La situación de origen.** Una empresa mediana quiere sus datos al día en el lake, no una vez por noche. Un script guarda lo que llega cada minuto: a veces una fila, a veces cien. Cada guardado en Iceberg deja al menos un archivo de datos y varios de metadatos, así que al final del día hay miles de archivos con casi nada adentro, y alguien tiene que programar la compactación. La salida de siempre es poner Kafka o un proceso que junte filas antes de escribir. DuckLake propone otra: guardar los lotes chicos en la base de datos del catálogo y pasarlos a Parquet después.

**La línea base.** Iceberg con un catálogo REST. Es el formato que hoy leen y escriben las grandes nubes, y por eso es lo primero que una empresa elegiría.

**Lo que se prueba.** El mismo motor (DuckDB), el mismo almacenamiento y las mismas filas, en cuatro columnas:

- **Iceberg:** la línea base, con su configuración por defecto.
- **DuckLake por defecto:** guarda en el catálogo los inserts de hasta 10 filas.
- **DuckLake con umbral 1.000:** el mismo formato, con esa única opción cambiada. Dice si el límite de 10 filas es del formato o de la configuración.
- **DuckLake sin guardar en el catálogo (umbral 0):** el control. Separa cuánto se debe a guardar filas en el catálogo y cuánto a tener los metadatos en una base de datos en vez de en archivos.

`make demo` hace en cada columna 1.440 inserts seguidos, los de un día a uno por minuto, con lotes de 1, 10 y 100 filas. Después corre las mismas consultas, hace el mantenimiento y las repite.

```mermaid
flowchart LR
  W[vistas de wikipedia<br/>datos públicos] --> I[1.440 inserts<br/>de 1, 10 y 100 filas]
  I --> D[duckdb<br/>mismo motor]
  D --> A[iceberg<br/>catálogo rest]
  D --> B[ducklake<br/>catálogo en postgres]
  A --> S[(mismo almacenamiento<br/>s3 en docker)]
  B --> S
  S --> Q[consultas antes y después<br/>del mantenimiento]
  Q --> R[docs/resultados.md]
  R --> V[veredicto]
```

### Qué se mide

| Métrica | Unidad | Cómo se obtiene |
|---|---|---|
| Archivos creados | archivos, por columna y tamaño de lote | Medido: se listan los objetos del almacenamiento, separados en datos y metadatos. Es la métrica central |
| Inserts por segundo | inserts/s, un solo escritor | Medido: cada insert es una transacción confirmada; se informa también el p95 |
| Latencia de lectura | ms, p50 y p95 | Medido: las mismas consultas en las cuatro columnas, antes y después del mantenimiento |
| Mantenimiento de un día | segundos | Medido: pasar a Parquet lo guardado en el catálogo, compactar, expirar versiones y borrar archivos viejos. En Iceberg, el borrado lo hace código de este experimento (ver abajo) |
| Tamaño de los metadatos | MB | Medido: archivos de metadatos en el almacenamiento más lo que ocupa la base del catálogo |
| Horas invertidas | horas | Las anota quien arma el experimento |

Al terminar cada columna se comprueba que las cuatro tengan las mismas filas y respondan lo mismo, antes y después del mantenimiento. Si una pierde o repite filas, la medición se detiene con un error y sus tiempos no se informan.

### Por qué estas piezas y no otras

| Pieza | Por qué está |
|---|---|
| DuckDB 2.0.1 | El mismo motor escribe, lee y mantiene los dos formatos. No iguala todo: en Iceberg, cada insert lo confirma el servidor del catálogo; en DuckLake, la extensión de DuckDB y Postgres. Va fijo porque las cifras dependen de su versión y de la de sus dos extensiones |
| Catálogo REST de pruebas de Iceberg | Un contenedor sin nada que configurar, publicado por el proyecto Iceberg para sus propias pruebas. Es un proceso Java que guarda sus punteros en SQLite; un catálogo de producción puede confirmar a otra velocidad. Se descartaron Polaris y Lakekeeper: agregan permisos y otra base de datos, que la pregunta no necesita |
| Postgres 18.7 | El catálogo de DuckLake en su versión para equipos: DuckLake también acepta un archivo, pero ahí escribe un solo proceso |
| SeaweedFS | Almacenamiento compatible con S3 en local, el mismo para los dos formatos. MinIO, el que se usaba siempre para esto, dejó de mantenerse |

**El borrado en Iceberg no viene hecho.** DuckDB 2.0.1 compacta una tabla Iceberg y expira sus versiones, pero no borra del almacenamiento los archivos que ya nadie usa. Spark sí lo hace, y DuckDB lo tiene en desarrollo. Para comparar mantenimientos completos, el experimento lista los archivos, descarta los que alguna versión usa y borra el resto. Son unas 25 líneas en [formatos.py](src/lagos/formatos.py), y su tiempo cuenta.

### Los datos

Una hora de [vistas de Wikipedia](https://dumps.wikimedia.org/other/pageviews/readme.html), la de las 05:00 UTC del 1 de enero de 2024: 37 MB, dominio público (CC0). De ahí salen 144.000 filas de Wikipedia en español, escritorio y móvil: proyecto, página y número de vistas. El archivo se comprueba con su sha256.

Las filas son reales; la llegada, no. El archivo trae totales por hora, y el experimento los reparte como si hubieran llegado de a poco, un lote por minuto. Para la pregunta da lo mismo qué dice cada fila: importa cuántas llegan juntas.

### El criterio del veredicto

Escrito el 26 de diciembre de 2026, antes de medir.

- **Lo usaría:** con la configuración por defecto y lotes de 1 y de 10 filas, DuckLake deja como máximo una décima parte de los archivos de Iceberg, inserta al menos igual de rápido, su p95 de lectura sin mantenimiento no pasa del doble del que tiene después, y el mantenimiento de un día le toma menos de la mitad que a Iceberg.
- **Depende:** cumple solo con algunos tamaños de lote o solo cambiando el umbral; o cumple todo, pero el mantenimiento de un día de Iceberg toma menos de un minuto. En ese caso el problema existe, pero resolverlo cuesta una tarea programada, y eso no alcanza para cambiar de formato.
- **No todavía:** no reduce los archivos ni con el umbral en 1.000, ninguna combinación de umbral y lote cumple las cuatro condiciones, o alguna columna pierde filas o responde distinto.

En cualquier caso, el veredicto vale para equipos que pueden leer sus datos con DuckDB. Si otros motores tienen que leer la misma tabla, eso pesa más que cualquiera de estas cifras, y este experimento no lo mide.

### El límite

Este experimento no responde:

- Cuánto de la diferencia de velocidad es del formato. Se comparan dos implementaciones completas: Iceberg con su catálogo de pruebas y DuckLake con Postgres. El conteo de archivos sí es del formato.
- Cuánto mejora Iceberg si se ajusta. Va con su configuración de fábrica; DuckLake, además, con una opción cambiada. `write.metadata.delete-after-commit.enabled` borra los metadatos viejos en cada insert; solo se probó aparte, una vez (ver [Lo que aprendí](#lo-que-aprendí-armándolo)).
- Muchas tablas. El mantenimiento es de una sola, y cada tabla suma el suyo.
- Qué pasa si se corta la luz. Cada servicio va con su configuración de fábrica, y no se comprobó que los dos dejen los datos en disco antes de confirmar.
- Qué pasa con varios escritores a la vez. Es un solo proceso, que es justo el caso de quien quiere evitar Kafka.
- Qué hace un servicio administrado. Hay nubes que ya compactan las tablas Iceberg por su cuenta, y ahí este problema es de ellas.
- Cuánto tarda en la nube. El almacenamiento es local: la red de un bucket real suma tiempo a cada archivo, y pesa más en quien escribe más archivos.
- Actualizaciones y borrados. Solo se agregan filas.
- Qué otros motores leen DuckLake, y qué tan bien.
- Meses de datos. Es un día de inserts; no se extrapola a un año.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/) y [Docker Desktop](https://www.docker.com/products/docker-desktop/). No hace falta ninguna cuenta en la nube.

```bash
make setup    # instala dependencias
make demo     # descarga los datos, mide las cuatro columnas, escribe docs/resultados.md y muestra el resumen
make vivo     # una hora de inserts de una fila en los dos formatos, contando los archivos en vivo
make reporte  # vuelve a escribir el reporte desde la última medición, sin medir de nuevo
make test     # pruebas; las que usan Docker levantan sus propios servicios
make destroy  # baja los servicios y borra sus volúmenes y data/
```

`make demo` tarda unos 21 minutos en un Mac con M4 Pro, y termina con un resumen en la terminal. Para una prueba corta, copia `.env.example` a `.env` y baja `INSERTS` y `RONDAS`. `make destroy` deja en disco las imágenes de Docker, el entorno `.venv` y las extensiones que DuckDB guarda en `~/.duckdb`.

## Cómo está armado

| Pieza | Qué hace |
|---|---|
| [compose.yaml](compose.yaml) | Los tres servicios: S3, catálogo de Iceberg y Postgres |
| [src/lagos/config.py](src/lagos/config.py) | Rutas y lo configurable, con [.env.example](.env.example) |
| [src/lagos/datos.py](src/lagos/datos.py) | Descarga, comprueba y ordena las filas, y arma cada insert |
| [src/lagos/formatos.py](src/lagos/formatos.py) | Las cuatro columnas: cómo se crea, se conecta y se mantiene cada una |
| [src/lagos/almacen.py](src/lagos/almacen.py) | Lista, cuenta y borra archivos en el almacenamiento |
| [src/lagos/medir.py](src/lagos/medir.py) | Inserta, lee, mantiene y vuelve a leer, con el reloj |
| [src/lagos/analisis.py](src/lagos/analisis.py) | Percentiles, medianas entre rondas y el criterio del veredicto |
| [src/lagos/reporte.py](src/lagos/reporte.py) | Escribe `docs/resultados.md`, `docs/tablas.toml` y el resumen de la terminal |

## Resultados

Todo **medido** el 26 de diciembre de 2026 en un Mac con M4 Pro, con los servicios en Docker. Cada cifra es la mediana de tres rondas. La tabla completa, con los tres umbrales de DuckLake, está en [docs/resultados.md](docs/resultados.md).

| Métrica, después de 1.440 inserts | Iceberg | DuckLake, lotes de 1 y 10 filas | DuckLake, lotes de 100 filas |
|---|---|---|---|
| Archivos en el almacenamiento | 5.775 | 0 (las filas están en Postgres) | 1.440; con umbral 1.000, 0 |
| Inserts por segundo | 32 a 33 | 196 a 197 | 127; con umbral 1.000, 163 |
| Leer sin mantenimiento, p95 | 220 a 233 ms | 36 a 41 ms | 228 ms; con umbral 1.000, 94 ms |
| Leer después del mantenimiento, p95 | 12 a 34 ms | 38 a 39 ms | 54 ms; con umbral 1.000, 60 ms |
| Mantenimiento de un día | 3,3 a 3,4 s | 0,10 a 0,12 s | 0,75 s; con umbral 1.000, 0,24 s |
| Metadatos, antes del mantenimiento | 699 a 707 MB | 0,8 a 2,2 MB | 1,8 MB; con umbral 1.000, 15,8 MB |
| Horas invertidas | 8 en total, propuestas | | |

En las tres rondas, las cuatro columnas respondieron lo mismo que las filas de origen, antes y después del mantenimiento.

Costo en la nube: USD 0. Todo corrió en local.

## Lo que aprendí armándolo

- **El mantenimiento que DuckLake ahorra son menos de cuatro segundos al día, en local y por tabla.** Es la pregunta del experimento, y la respuesta le quita peso a la ventaja. Compactar los 1.440 archivos de Iceberg tomó 1,5 segundos y borrar los viejos, 1,8. Lo caro no es hacerlo, es no hacerlo. Ese tiempo crece con la cantidad de tablas y con la distancia al almacenamiento, y ninguna de las dos se midió.
- **Guardar 1.440 filas dejó 699 MB de metadatos en Iceberg.** Cada insert escribe de nuevo la lista de todas las versiones anteriores, unos 650 bytes por versión, y esa lista crece todo el día. El insert también se pone lento: de unos 15 ms en los primeros 100 a unos 40 ms en los últimos 100. Después del mantenimiento quedan 91 MB: Iceberg lleva anotados los últimos 100 archivos de metadatos, y el borrado del experimento no los toca. De fábrica, Iceberg no borra ninguno. En una prueba aparte, de una sola corrida, activar `write.metadata.delete-after-commit.enabled` los bajó de 694 a 102 MB sin limpieza, con 4.435 archivos en vez de 5.775 y la misma velocidad de insert.
- **Parte de la ventaja no viene de guardar filas en Postgres.** Con el umbral en 0, DuckLake escribe un archivo por insert y aun así deja la cuarta parte que Iceberg e inserta cuatro veces más rápido. Es lo que se espera de llevar los metadatos en una base de datos, aunque también cambia el programa que confirma cada insert. Lo que sí depende de guardar las filas ahí es leer rápido sin mantenimiento: con umbral 0, la lectura típica (p50) es tan lenta como en Iceberg.
- **DuckLake también depende de cómo esté Postgres.** Cuando escribe un archivo por insert, la consulta de la última hora tomaba en unas rondas 46 ms y en otras 350. Le pasó con umbral 0, y también de fábrica con lotes de 100 filas. La causa estaba en Postgres: todavía no calculaba sus estadísticas sobre las tablas de DuckLake y elegía un mal plan. En una prueba aparte, correr `ANALYZE` la bajó de 359 a 10 ms, con la caché llena. Postgres lo hace solo, pero no de inmediato.
- **Con todo ordenado, Iceberg lee más rápido.** Después del mantenimiento, 12 ms contra 38 ms en lotes de 1 fila. Son milisegundos, pero el orden se da vuelta.
- **Borrar lo que sobra es más delicado de lo que parece.** Después de compactar, DuckDB deja manifiestos que solo anotan lo que se reemplazó, y la versión vigente los sigue nombrando hasta el próximo insert. La primera versión de este código los borraba. DuckDB respondía bien igual, pero otro motor podría no encontrar un archivo que la tabla nombra. Se corrigió y se volvió a medir todo.
- **Expirar versiones con la hora local no hace nada, y no avisa.** Iceberg compara en UTC. Con la hora de Chile, tres horas atrás, la función respondió sin error y no expiró ninguna versión: la primera prueba compactaba y dejaba todos los archivos viejos. El código ahora comprueba que quede una sola versión.

## Qué falta

- [ ] Repetirlo contra un bucket en la nube, donde cada archivo viaja por la red. Ahí la diferencia puede ser mayor.
- [ ] Varios procesos escribiendo a la vez, y muchas tablas.
- [ ] Un catálogo de Iceberg de producción, en vez del de pruebas.
- [ ] Un mes de inserts sin mantenimiento.
- [ ] Repetir el borrado de Iceberg cuando DuckDB lo traiga incluido.

## Cuándo sí / cuándo no

**Depende.** Iceberg gana como formato para partir, y DuckLake queda para un caso acotado. El criterio pedía cuatro condiciones, y DuckLake cumple las cuatro con su configuración de fábrica en lotes de 1 y de 10 filas. Pero también pedía que el problema pesara: al menos un minuto de mantenimiento al día en Iceberg. Fueron 3,4 segundos, medidos en local, con una tabla y un solo día de datos. Es la condición que decide el veredicto y la que más depende de esas tres cosas: con muchas tablas o con un bucket en la nube, hay que volver a medirla.

**Cuándo sí:**

- Un proceso guarda pocas filas a la vez, muchas veces al día, y quieres que se lean rápido aunque el mantenimiento se atrase.
- Los datos los consulta DuckDB, o algo que lo use por dentro.
- Ya operas un Postgres con respaldos. El catálogo pasa a ser tan importante como los datos: mientras no se pasen a Parquet, las filas recientes solo están ahí.
- Los lotes traen más de 10 filas y puedes subir el umbral. Es una opción, y sin ella la lectura sin mantenimiento es igual de lenta que en Iceberg. Con ella mejora, pero no llega a lo de los lotes chicos: 94 ms contra 41.

**Cuándo no:**

- Otros motores tienen que leer la misma tabla: Snowflake, BigQuery, Spark. Ahí, Iceberg con una tarea programada que compacte, expire y borre.
- Ya tienes Iceberg funcionando. Cambiar de formato para ahorrar segundos no se paga; programar el mantenimiento, sí.
- Tu nube ya compacta por ti. Es el caso de las tablas Iceberg administradas, como S3 Tables.

**Dónde cabe.** Reemplaza a la pieza que se pone para juntar filas antes de escribir, no al data warehouse. El equipo pasa a hacerse cargo de un Postgres, con sus respaldos y actualizaciones, y de un comando programado que pasa las filas a Parquet. Las filas que ya pasaron no achican Postgres de inmediato: con lotes de 100 filas y umbral 1.000 ocupaba 15,8 MB antes y 15,9 después.

## Vocabulario

Los términos de este experimento están explicados desde cero en [datanomadlab.substack.com](https://datanomadlab.substack.com): [DuckLake](https://datanomadlab.substack.com/p/que-es-ducklake), [catálogo](https://datanomadlab.substack.com/p/que-es-catalogo), [compactación](https://datanomadlab.substack.com/p/que-es-compactacion), [Apache Iceberg](https://datanomadlab.substack.com/p/que-es-iceberg), [DuckDB](https://datanomadlab.substack.com/p/que-es-duckdb), [Postgres](https://datanomadlab.substack.com/p/que-es-postgres), [Parquet](https://datanomadlab.substack.com/p/que-es-parquet), [bucket](https://datanomadlab.substack.com/p/que-es-bucket) y [Docker](https://datanomadlab.substack.com/p/docker-como-probar-una-base-de-datos).
