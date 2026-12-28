# Resultados

> Archivo generado por `make demo`. No lo edites a mano: vuelve a correr la demo.

- **Máquina:** Darwin 25.6.0, Apple M4 Pro, 14 núcleos. DuckDB limitado a 4 hilos y 4 GB; cada servicio de Docker, a 2 núcleos y 2 GB.
- **Versiones:** DuckDB 2.0.1, extensión ducklake 08089b16dc, extensión iceberg f979b5b28a, PostgreSQL 18.7, SeaweedFS 4.59, iceberg-rest-fixture 1.10.1, Docker 29.10.2.
- **Fecha de la medición:** 2026-12-26.
- **Qué se corrió:** 1.440 inserts por columna y tamaño de lote, 3 rondas. Cada cifra es la mediana de las rondas. Todo es **medido**.
- **Comprobado:** en cada ronda, las cuatro columnas respondieron lo mismo que las filas de origen, antes y después del mantenimiento.

## Archivos en el almacenamiento después de un día de inserts

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 5.775 | 5.775 | 5.775 |
| DuckLake | 0 | 0 | 1.440 |
| DuckLake, umbral 1.000 | 0 | 0 | 0 |
| DuckLake, umbral 0 | 1.440 | 1.440 | 1.440 |

Medido el 26 de diciembre de 2026 en Apple M4 Pro, todo en local. 1.440 inserts, los de un día a uno por minuto. Mediana de 3 rondas. Cuenta datos y metadatos. Con 0 archivos, las filas están guardadas en Postgres.

## Inserts por segundo (entre paréntesis, el p95 de cada insert)

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 32,0 (43 ms) | 33,2 (43 ms) | 32,8 (43 ms) |
| DuckLake | 196,7 (6 ms) | 196,0 (6 ms) | 126,8 (10 ms) |
| DuckLake, umbral 1.000 | 184,1 (7 ms) | 196,8 (6 ms) | 163,3 (7 ms) |
| DuckLake, umbral 0 | 144,7 (9 ms) | 140,3 (10 ms) | 140,3 (10 ms) |

Medido el 26 de diciembre de 2026 en Apple M4 Pro, todo en local. 1.440 inserts, los de un día a uno por minuto. Mediana de 3 rondas. Un solo escritor, un insert tras otro, cada uno confirmado.

## Leer antes y después del mantenimiento, p95

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 220 ms / 12 ms | 222 ms / 15 ms | 233 ms / 34 ms |
| DuckLake | 36 ms / 38 ms | 41 ms / 39 ms | 228 ms / 54 ms |
| DuckLake, umbral 1.000 | 37 ms / 37 ms | 41 ms / 39 ms | 94 ms / 60 ms |
| DuckLake, umbral 0 | 227 ms / 36 ms | 215 ms / 37 ms | 351 ms / 55 ms |

Medido el 26 de diciembre de 2026 en Apple M4 Pro, todo en local. 1.440 inserts, los de un día a uno por minuto. Mediana de 3 rondas. Tres consultas, 10 veces cada una, con DuckDB recién abierto.

## Mantenimiento de un día de inserts

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 3,3 s | 3,4 s | 3,4 s |
| DuckLake | 0,10 s | 0,12 s | 0,75 s |
| DuckLake, umbral 1.000 | 0,10 s | 0,11 s | 0,24 s |
| DuckLake, umbral 0 | 0,67 s | 0,69 s | 0,73 s |

Medido el 26 de diciembre de 2026 en Apple M4 Pro, todo en local. 1.440 inserts, los de un día a uno por minuto. Mediana de 3 rondas. Compactar, expirar versiones y borrar archivos viejos; en DuckLake, también pasar a Parquet lo guardado en Postgres. En Iceberg, el borrado es código de este experimento: DuckDB no lo trae.

## Archivos después del mantenimiento

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 158 | 158 | 158 |
| DuckLake | 1 | 1 | 1 |
| DuckLake, umbral 1.000 | 1 | 1 | 1 |
| DuckLake, umbral 0 | 1 | 1 | 1 |

En Iceberg quedan los últimos 100 archivos de metadatos, que la tabla lleva anotados, y los manifiestos que anotan lo reemplazado, que la versión vigente nombra hasta el próximo insert.

## Tamaño de los metadatos, antes y después del mantenimiento

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 698,6 MB / 91,3 MB | 703,2 MB / 91,9 MB | 707,0 MB / 92,4 MB |
| DuckLake | 0,8 MB / 0,9 MB | 2,2 MB / 2,2 MB | 1,8 MB / 2,0 MB |
| DuckLake, umbral 1.000 | 0,8 MB / 0,9 MB | 2,2 MB / 2,2 MB | 15,8 MB / 15,9 MB |
| DuckLake, umbral 0 | 1,8 MB / 2,0 MB | 1,8 MB / 2,0 MB | 1,8 MB / 2,0 MB |

Archivos de metadatos en el almacenamiento más las tablas de DuckLake en Postgres, incluidas las filas guardadas ahí. No cuenta el puntero que guarda el catálogo REST de Iceberg.

## Filas guardadas en Postgres antes del mantenimiento

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 0 | 0 | 0 |
| DuckLake | 1.440 | 14.400 | 0 |
| DuckLake, umbral 1.000 | 1.440 | 14.400 | 144.000 |
| DuckLake, umbral 0 | 0 | 0 | 0 |

Las demás están en Parquet.

## Leer, p50 con DuckDB recién abierto, antes y después del mantenimiento

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 205 ms / 11 ms | 204 ms / 12 ms | 210 ms / 19 ms |
| DuckLake | 33 ms / 36 ms | 38 ms / 36 ms | 208 ms / 37 ms |
| DuckLake, umbral 1.000 | 34 ms / 35 ms | 38 ms / 36 ms | 82 ms / 43 ms |
| DuckLake, umbral 0 | 201 ms / 34 ms | 192 ms / 36 ms | 215 ms / 36 ms |

Las mismas tres consultas.

## Leer, p50 con la caché de DuckDB llena, antes y después del mantenimiento

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 74 ms / 2 ms | 74 ms / 3 ms | 74 ms / 3 ms |
| DuckLake | 5 ms / 5 ms | 10 ms / 5 ms | 61 ms / 5 ms |
| DuckLake, umbral 1.000 | 5 ms / 5 ms | 10 ms / 5 ms | 54 ms / 6 ms |
| DuckLake, umbral 0 | 61 ms / 4 ms | 61 ms / 5 ms | 63 ms / 5 ms |

Las mismas consultas repetidas con una sola conexión abierta.

## Insert al empezar y al terminar

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | 15 ms / 40 ms | 16 ms / 41 ms | 15 ms / 41 ms |
| DuckLake | 5 ms / 5 ms | 5 ms / 5 ms | 6 ms / 6 ms |
| DuckLake, umbral 1.000 | 5 ms / 5 ms | 5 ms / 5 ms | 6 ms / 6 ms |
| DuckLake, umbral 0 | 6 ms / 7 ms | 6 ms / 6 ms | 6 ms / 6 ms |

p50 de los primeros y de los últimos 100 inserts.

## Mantenimiento, paso por paso

|  | Lotes de 1 fila | Lotes de 10 filas | Lotes de 100 filas |
|---|---|---|---|
| Iceberg | compactar 1,5 s, expirar 0,03 s, borrar 1,8 s | compactar 1,5 s, expirar 0,03 s, borrar 1,8 s | compactar 1,6 s, expirar 0,03 s, borrar 1,8 s |
| DuckLake | pasar a Parquet 0,04 s, compactar 0,01 s, expirar 0,04 s, borrar 0,01 s | pasar a Parquet 0,06 s, compactar 0,01 s, expirar 0,04 s, borrar 0,01 s | pasar a Parquet 0,03 s, compactar 0,26 s, expirar 0,04 s, borrar 0,43 s |
| DuckLake, umbral 1.000 | pasar a Parquet 0,04 s, compactar 0,01 s, expirar 0,04 s, borrar 0,01 s | pasar a Parquet 0,06 s, compactar 0,01 s, expirar 0,04 s, borrar 0,01 s | pasar a Parquet 0,18 s, compactar 0,01 s, expirar 0,04 s, borrar 0,01 s |
| DuckLake, umbral 0 | pasar a Parquet 0,03 s, compactar 0,20 s, expirar 0,04 s, borrar 0,40 s | pasar a Parquet 0,03 s, compactar 0,21 s, expirar 0,04 s, borrar 0,41 s | pasar a Parquet 0,03 s, compactar 0,25 s, expirar 0,04 s, borrar 0,42 s |

Cada paso es la mediana de las rondas, así que su suma puede no calzar justo con el total.

## El criterio, aplicado por el código

| Condición | DuckLake, 1 fila | DuckLake, 10 filas | DuckLake, 100 filas | DuckLake, umbral 1.000, 1 fila | DuckLake, umbral 1.000, 10 filas | DuckLake, umbral 1.000, 100 filas |
|---|---|---|---|---|---|---|
| Una décima parte de los archivos, o menos | sí | sí | no | sí | sí | sí |
| Inserta al menos igual de rápido | sí | sí | sí | sí | sí | sí |
| Leer sin mantenimiento: p95 hasta el doble | sí | sí | no | sí | sí | sí |
| Mantenimiento: menos de la mitad | sí | sí | sí | sí | sí | sí |

Mantenimiento de Iceberg en los lotes de 1 y 10 filas: 3,4 s como máximo (el criterio pide al menos 60 s para que importe).

**Resultado del criterio: Depende.**
