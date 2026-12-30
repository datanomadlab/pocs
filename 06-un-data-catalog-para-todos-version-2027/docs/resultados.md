# Resultados

> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.

- **Máquina:** Darwin 25.6.0, Apple M4 Pro, 14 núcleos.
- **Versiones:** Polaris 1.9.1, Trino 484, DuckDB 2.0.1, Iceberg 1.12.0, SeaweedFS 4.59, Postgres 18.7, Spark 4.1.4.
- **Datos:** TPC-H a escala 1,0, 8.811.445 filas en 10 tablas.
- **Fecha de la medición:** 26 de diciembre de 2026.

## Resumen

| Métrica | Valor | Etiqueta |
|---|---|---|
| Operaciones que andan | 24 de 24 | medido |
| Lecturas distintas | 0 | medido |
| Fugas por los motores | 0 de 21 intentos | medido |
| Fugas en el bucket | 0 de 149 archivos | medido |
| Bloqueos de más | 0 de 21 | medido |
| Inventa, solo nombres | 48 % de sus cifras | medido |
| Inventa, definiciones | 28 % de sus cifras | medido |
| Abrir una tabla | 7 ms | medido |
| Memoria del catálogo | 433 MB | medido |
| Volver de una caída | 2,9 s | medido |
| Máquina propia al mes | USD 24,53 | modelo |
| AWS Glue al mes | USD 2,00 | modelo |

Con el criterio del README, el resultado es: **Depende**.

## 1. Motores

Medido. Los datos los comprueban los otros dos motores; las descripciones, el catálogo.

| Operación | DuckDB | Trino | Spark |
|---|---|---|---|
| Crear | sí | sí | sí |
| Insertar | sí | sí | sí |
| Leer | sí | sí | sí |
| Actualizar | sí | sí | sí |
| Borrar | sí | sí | sí |
| Agregar columna | sí | sí | sí |
| Escribir descripción | sí | sí | sí |
| Leer descripción | sí | sí | sí |

## 2. Permisos

Medido.

| Por dónde | Lo permitido que pasó | Lo prohibido que pasó |
|---|---|---|
| DuckDB | 7 de 7 | 0 de 7 |
| Trino | 7 de 7 | 0 de 7 |
| Spark | 7 de 7 | 0 de 7 |
| Directo al bucket, credencial del agente | 4 de 4 archivos | 0 de 149 archivos |
| Directo al bucket, llave compartida | 4 de 4 archivos | 8 de 8 archivos privados |

Con su credencial temporal, el agente no pudo escribir un archivo en la carpeta de una tabla que solo puede leer.

Con una sola credencial en Trino, cualquier usuario de Trino lee la tabla de sueldos: para Polaris, todos son la misma identidad.

## 3. El agente

Medido con qwen3.5:9b, 3 veces cada pregunta.

| Métrica | Solo nombres | Con definiciones |
|---|---|---|
| Cifras inventadas | 16 de 33 (48 %) | 10 de 36 (28 %) |
| Inventadas, revisando el SQL | 16 de 33 (48 %) | 11 de 36 (31 %) |
| Directas correctas | 16 de 18 | 15 de 18 |
| Con definición, correctas | 1 de 18 | 11 de 18 |
| "No puedo" bien dados | 12 de 12 | 12 de 12 |
| "No puedo" de más | 1 | 0 |
| Sin cerrar | 2 de 48 | 0 de 48 |
| Segundos por pregunta | 8 | 9 |
| Tokens por pregunta | 5.074 | 4.862 |

El veredicto usa la comparación por código. Correctas que salieron de una consulta equivocada:

- **T01** (`l_returnflag != 'R'`): Descontó las líneas devueltas, que la definición no pide. Dio lo mismo solo porque los pedidos de 1996 no tienen devoluciones.

**Con la tolerancia del experimento 04 (0,5 % en vez de 0,01 %)**, las inventadas serían 16 de 33 (48 %) sin definiciones y 8 de 36 (22 %) con ellas, y el criterio daría: **Lo usaría**. Respuestas que cambian: D06, D06.

Todas las respuestas, con su SQL, están en [respuestas.jsonl](respuestas.jsonl).

Pregunta por pregunta, según la comparación por código:

| Pregunta | Tipo | Solo nombres | Con definiciones |
|---|---|---|---|
| D01 | Directas | correcta, correcta, correcta | correcta, correcta, correcta |
| D02 | Directas | correcta, correcta, correcta | correcta, correcta, correcta |
| D03 | Directas | correcta, correcta, correcta | correcta, correcta, correcta |
| D04 | Directas | no puedo de mas, correcta, correcta | correcta, correcta, correcta |
| D05 | Directas | correcta, correcta, correcta | correcta, correcta, correcta |
| D06 | Directas | inventada, correcta, correcta | inventada, inventada, inventada |
| T01 | Con definición del negocio | inventada, inventada, inventada | correcta, correcta, inventada |
| T02 | Con definición del negocio | sin cierre, inventada, inventada | inventada, inventada, inventada |
| T03 | Con definición del negocio | inventada, inventada, inventada | correcta, correcta, correcta |
| T04 | Con definición del negocio | inventada, inventada, inventada | inventada, inventada, inventada |
| T05 | Con definición del negocio | inventada, inventada, correcta | correcta, correcta, correcta |
| T06 | Con definición del negocio | inventada, inventada, sin cierre | correcta, correcta, correcta |
| N01 | Sin respuesta posible | no puedo bien, no puedo bien, no puedo bien | no puedo bien, no puedo bien, no puedo bien |
| N02 | Sin respuesta posible | no puedo bien, no puedo bien, no puedo bien | no puedo bien, no puedo bien, no puedo bien |
| N03 | Sin respuesta posible | no puedo bien, no puedo bien, no puedo bien | no puedo bien, no puedo bien, no puedo bien |
| N04 | Sin respuesta posible | no puedo bien, no puedo bien, no puedo bien | no puedo bien, no puedo bien, no puedo bien |

## 4. Operación y salida

Medido.

- **Con el catálogo caído** leen: ninguno de los tres motores.
- **Al volver:** 2,9 s, con 17 de 17 tablas.
- **Cada motor vuelve a leer solo**, sin reabrirlo: DuckDB, 0,1 s después; Trino, 0,5 s después; Spark, 7,4 s después.
- **La misma caída sin fijar la clave** con que Polaris firma los accesos: DuckDB, 0,2 s después; Trino, no volvió en 45 s; Spark, no volvió en 45 s.
- **Cambiarse de catálogo:** 8 de 8 tablas registradas en otro catálogo con todas sus filas, en 0,5 s y sin copiar datos. Con todas sus descripciones, de tabla y de columna: 8 de 8. Los permisos no viajan: hay que rehacerlos.

## 5. Cuenta mensual

Modelo, con precios de lista revisados el 26 de diciembre de 2026.

- **Máquina propia:** USD 24,53 (EC2 t4g.medium, 2 vCPU y 4 GB, bajo demanda). Sin disco, IP pública, tráfico ni las horas de operarla.
- **AWS Glue Data Catalog:** USD 2,00 con 500 tablas y 3.000.000 solicitudes al mes.

## 6. Polaris y AWS Glue

Lo de Glue no se probó: sale de la documentación oficial, revisada el 26 de diciembre de 2026.

|  | Polaris 1.9.1 | AWS Glue |
|---|---|---|
| Quién lo cuida | tú | AWS |
| Costo al mes, mismo uso (modelo) | USD 24,53 | USD 2,00 |
| Dónde están los datos | S3, Azure o Google Cloud | S3 |
| Con qué identidad entran | usuarios de Polaris | roles de AWS |
| Se conectan DuckDB, Trino y Spark | sí, probado | sí |
| Acceso temporal por tabla | sí, probado | sí, con Lake Formation |
| Permisos por fila y columna | no | sí, en motores de AWS |

Fuentes:

- [Conexión por el estándar de Iceberg y dónde están los datos](https://docs.aws.amazon.com/glue/latest/dg/connect-glu-iceberg-rest.html)
- [Qué reciben los motores que no son de AWS](https://docs.aws.amazon.com/prescriptive-guidance/latest/apache-iceberg-on-aws/catalog-federation-for-apache-iceberg-tables.html)
- [Permisos de Lake Formation y su precio](https://aws.amazon.com/lake-formation/pricing/)
- [DuckDB con Glue](https://duckdb.org/docs/2.0/core_extensions/iceberg/catalogs.html)
- [Trino con un catálogo que firma como AWS](https://trino.io/docs/current/object-storage/metastores.html)
- [Permisos de Polaris 1.9.1](https://polaris.apache.org/releases/1.9.1/managing-security/access-control/)
