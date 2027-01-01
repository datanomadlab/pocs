# NuExtract3, con la foto de 10 recibos

> **Pregunta:** ¿cuántos campos saca bien de la foto de 10 recibos, sin que salgan del Mac?
>
> **Cierre:** La sigo mirando. Sacó bien 49 de 57 campos y 9 de 10 totales, pero llenó casi todo lo que el recibo no traía.

[NuExtract3](https://huggingface.co/numind/NuExtract3) es un modelo abierto (Apache 2.0) que recibe la imagen de un documento y una lista de campos, y devuelve los datos en JSON. Esta es una prueba corta: una primera impresión, no una recomendación.

## Qué se hizo

Diez recibos de [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), elegidos con una regla fija, y siete campos por recibo: total, subtotal, impuesto, pagado, vuelto, nombres y precios de los ítems. La respuesta correcta se anotó mirando cada foto, antes de medir; después se comparó con las anotaciones de CORD y todos los montos coinciden. De los 70 campos, 57 están en los recibos y 13 no.

Se le dijo que los montos son enteros y que `45.500` es 45500. Aparte, se repitió igual para ver si la respuesta es estable, y sin esa instrucción para ver cuánto pesa.

## Resultado

Medido el 31 de diciembre de 2026 en un Mac con M4 Pro y 24 GB, con Ollama 0.40.21 y la versión Q4_K_M, que ocupa 3,4 GB.

| | Con la instrucción | Otra vez | Sin la instrucción |
|---|---|---|---|
| Campos bien, de los que están | 49 de 57 (86 %) | 51 de 57 (89 %) | 39 de 57 (68 %) |
| Totales bien | 9 de 10 | 9 de 10 | 7 de 10 |
| Precios de los ítems bien | 10 de 10 | 10 de 10 | 7 de 10 |
| Campos llenados que el recibo no trae | 10 de 13 | 9 de 13 | 9 de 13 |

La primera columna es la que cuenta. Demoró 4,5 segundos por recibo (mediana) y 16,8 en la foto más grande.

**Dónde se cayó:**

- **El impuesto.** En el recibo 004 puso el descuento como impuesto. En el 020, el cargo por servicio. En el 014 sumó los dos.
- **Un total.** En el 020 leyó 377.059 y dice 377.859.
- **Lo que no está.** Ocho de los diez campos de más son relleno: repitió el total como subtotal o puso impuesto 0. Los otros dos son cifras que no corresponden: el descuento del 004 y un pago de 347.351 en el 020, que no aparece en el recibo ni en la segunda vuelta.
- **Los nombres.** Cuatro recibos con algún nombre distinto. En dos pegó la cantidad al nombre ("4 AMBUSH DBL CHS"). En el 006 copió lo que se ve, `CUS'ARD`, donde a la impresora le falta una letra.

**Sin la instrucción**, en 3 de los 10 recibos leyó los miles como decimales: `63.000` pasó a ser 63.

**Con una suma se notaba.** En la vuelta principal, los tres recibos con un monto equivocado, sin contar el relleno, fallan al menos una de estas cuentas: subtotal más impuesto igual a total, o pagado menos total igual a vuelto. Los otros siete las pasan. Es una observación posterior a la medición, y el 014 falla por un cupón, no por el error de impuesto.

## Lo que esta prueba no dice

- Son 10 recibos de Indonesia. No dice nada de una factura chilena ni de un documento de varias páginas.
- CORD es público. No se sabe si NuExtract3 vio estos recibos al entrenarse.
- Es la versión comprimida. Sus autores publican otras dos, más grandes.

## Correrlo

Necesitas [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) corriendo y unos 4 GB de disco.

```bash
ollama pull numind/nuextract3:Q4_K_M
uv run prueba.py elegir     # baja CORD v2 (234 MB) y deja las 10 fotos en data/
uv run prueba.py medir      # retoma donde quedó
uv run prueba.py resumen
```

`respuestas.json` trae lo medido; bórralo para partir de cero. `recibos.json` trae las respuestas correctas.

Los recibos son de CORD v2, de Naver Clova, con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Aquí están solo sus datos anotados de nuevo; las fotos las baja el script.
