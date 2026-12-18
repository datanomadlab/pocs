---
termino: "Ontología"
titulo: "Ontología: el mapa entre las palabras del negocio y las tablas"
subtitulo: "Qué es una ontología en datos, en qué se diferencia de una capa semántica y cómo un agente la recorre para pasar de «comprador» y «zona» a las tablas y uniones correctas."
descripcion: "Ontología explicada desde cero: los conceptos del negocio, sus sinónimos y relaciones, ligados a las tablas. Con un ejemplo que corre en tu equipo, sin modelo."
resumen: "Mapa de los conceptos del negocio, sus sinónimos y relaciones, ligado a las tablas que los guardan."
categoria: "ia"
estado: borrador
generado: 2026-12-14
probado_con: "rdflib 7.6.0 con Python 3.12, ejecutado con uv 0.13.5 en macOS"
relacionados: "capa-semantica, mcp, text-to-sql, embeddings, llm"
actualizado:
substack:
---

# Ontología: el mapa entre las palabras del negocio y las tablas

*Qué es una ontología en datos, en qué se diferencia de una capa semántica y cómo un agente la recorre para pasar de «comprador» y «zona» a las tablas y uniones correctas.*

> Este post es parte del **Vocabulario del Lab**: explicaciones cortas de las herramientas que aparecen en los experimentos, pensadas para quien recién parte o nunca usó esa herramienta en particular. Si llegaste desde un experimento, aquí está lo necesario para seguirlo.

![Ontología: de las palabras de una pregunta a las tablas y uniones que le corresponden](imagenes/ontologia.png)

## En una frase

Una ontología, en datos, es un mapa de los conceptos del negocio (cliente, pedido, región), escrito para que un programa lo pueda recorrer: cómo se llaman, qué otros nombres reciben, cómo se relacionan entre sí y en qué tablas viven.

## El problema que resuelve

Alguien de ventas pregunta: "¿cuántos pedidos hicieron los compradores de la zona Europa?". En la bodega de datos, la base donde la empresa ordena sus datos para analizarlos, las tablas se llaman `customer`, `orders`, `nation` y `region`. Ninguna se llama "comprador" ni "zona", y nada dice que de un cliente a su región se llega pasando por la tabla de países.

El equipo de datos lo sabe de memoria. Un agente, un programa que usa un modelo de lenguaje ([LLM](llm.md)) para decidir qué consultar, no: si escribe el SQL directo desde la pregunta ([text-to-SQL](text-to-sql.md)), adivina por los nombres de las columnas, y cuando adivina mal entrega la cifra con la misma seguridad. La ontología deja ese conocimiento escrito para que el agente lo consulte antes.

## Las cuatro palabras que vas a oír siempre

- **Concepto** (también "término" o "clase"): una cosa del negocio con nombre propio. Cliente, Pedido.
- **Atributo:** un dato del concepto: su descripción, sus sinónimos, su tabla.
- **Relación:** cómo se conectan dos conceptos, con un nombre que se lee como frase: cliente *vive en* nación. Ligada a tablas, dice además qué columnas las unen, lo que en SQL va en el `JOIN … ON`.
- **Certificación:** la marca de que alguien que conoce el negocio revisó un concepto y lo confirma. Sin ella, es un borrador.

## Pruébalo en 5 minutos

Vas a escribir una ontología mínima y hacer con ella lo que haría un agente: traducir palabras del negocio a tablas y uniones. Las tablas son las de TPC-H, datos de ventas de ejemplo muy usados en pruebas y la bodega del experimento 04, pero no hace falta tenerlas: solo se consulta el mapa, sin modelo de lenguaje ni cuentas. Necesitas [uv](https://docs.astral.sh/uv/), que corre programas de Python sin instalarlos en tu sistema.

Paso 1: una carpeta de prueba.

```bash
mkdir lab-ontologia && cd lab-ontologia
```

Paso 2: la ontología, en Turtle, uno de varios formatos posibles: texto estándar que describe todo con tripletas de sujeto, verbo y valor. `:Cliente rdfs:label "cliente"` se lee "Cliente tiene por nombre «cliente»", y `:Cliente a owl:Class` se lee "Cliente es un concepto" (`a` significa "es un"). El `;` sigue con el mismo sujeto y el `.` lo cierra.

Los prefijos son vocabularios estándar: `owl:ObjectProperty` marca una relación, `skos:altLabel` un sinónimo, y `rdfs:domain` y `rdfs:range` dicen de dónde sale y a dónde llega. Las direcciones de `@prefix` son apellidos para que los nombres no choquen; nadie las visita. Lo que empieza solo con `:` es nuestro. El `cat > … <<'EOF'` escribe en el archivo todo lo que va hasta `EOF`.

```bash
cat > ventas.ttl <<'EOF'
@prefix :     <http://ejemplo.org/ventas#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

# Conceptos: su nombre, sus sinónimos, su tabla y si alguien ya lo revisó
:Cliente a owl:Class ;
    rdfs:label "cliente" ; skos:altLabel "comprador" ;
    :tabla "customer" ; :estado "certificado" .

:Pedido a owl:Class ;
    rdfs:label "pedido" ; skos:altLabel "orden" ;
    :tabla "orders" ; :estado "certificado" .

:Nacion a owl:Class ;
    rdfs:label "nación" ; skos:altLabel "país" ;
    :tabla "nation" ; :estado "certificado" .

:Region a owl:Class ;
    rdfs:label "región" ; skos:altLabel "zona" ;
    :tabla "region" ; :estado "pendiente" .

# Relaciones: de qué concepto a cuál, y con qué columnas se unen sus tablas
:hizoPedido a owl:ObjectProperty ;
    rdfs:label "hizo pedido" ; rdfs:domain :Cliente ; rdfs:range :Pedido ;
    :union "orders.o_custkey = customer.c_custkey" .

:viveEn a owl:ObjectProperty ;
    rdfs:label "vive en" ; rdfs:domain :Cliente ; rdfs:range :Nacion ;
    :union "customer.c_nationkey = nation.n_nationkey" .

:perteneceA a owl:ObjectProperty ;
    rdfs:label "pertenece a" ; rdfs:domain :Nacion ; rdfs:range :Region ;
    :union "nation.n_regionkey = region.r_regionkey" .
EOF
```

Paso 3: el programa que hace de agente. No necesitas entender cada línea: hace tres cosas, marcadas 1, 2 y 3 en los comentarios.

1. Busca cada palabra entre nombres y sinónimos con SPARQL, el lenguaje de consultas para tripletas: como en SQL, `SELECT` pide columnas (aquí, variables con `?`) y `WHERE` dice qué debe calzar. `rdfs:label|skos:altLabel` es "nombre o sinónimo" y `FILTER` compara en minúsculas con tu palabra.
2. Lee todas las relaciones del mapa.
3. Busca la ruta entre los conceptos, como una ruta de metro con transbordos: desde el primero prueba cada relación, en los dos sentidos, hasta llegar al otro. Cada tramo de la ruta se vuelve un `JOIN`.

La librería que lee Turtle y entiende SPARQL es rdflib.

```bash
cat > preguntar.py <<'EOF'
import sys
from collections import deque
from rdflib import Graph, Literal

g = Graph().parse("ventas.ttl")
PREFIJOS = """PREFIX : <http://ejemplo.org/ventas#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""

# 1. Cada palabra del negocio: ¿qué concepto la usa como nombre o como sinónimo?
BUSCAR = PREFIJOS + """
SELECT ?concepto ?nombre ?tabla ?estado WHERE {
  ?concepto rdfs:label|skos:altLabel ?palabra ;
            rdfs:label ?nombre ; :tabla ?tabla ; :estado ?estado .
  FILTER (lcase(str(?palabra)) = ?buscada)
}"""
encontrados = []
for palabra in sys.argv[1:]:
    filas = list(g.query(BUSCAR, initBindings={"buscada": Literal(palabra.lower())}))
    if not filas:
        print(f'"{palabra}": no está en la ontología')
        continue
    fila = filas[0]
    aviso = "" if str(fila.estado) == "certificado" else "   <- sin certificar"
    print(f'"{palabra}" -> {fila.nombre} (tabla {fila.tabla}){aviso}')
    encontrados.append((fila.concepto, fila.tabla))

# 2. Todas las relaciones, con los conceptos que unen y sus tablas
RELACIONES = PREFIJOS + """
SELECT ?desde ?hasta ?nombre ?union ?desdeNombre ?hastaNombre ?desdeTabla ?hastaTabla WHERE {
  ?r rdfs:label ?nombre ; :union ?union ; rdfs:domain ?desde ; rdfs:range ?hasta .
  ?desde rdfs:label ?desdeNombre ; :tabla ?desdeTabla .
  ?hasta rdfs:label ?hastaNombre ; :tabla ?hastaTabla .
}"""
relaciones = list(g.query(RELACIONES))


def camino(origen, destino):
    """Recorre las relaciones, en los dos sentidos, hasta llegar de un concepto a otro."""
    vistos, cola = {origen: []}, deque([origen])
    while cola:
        actual = cola.popleft()
        if actual == destino:
            return vistos[actual]
        for r in relaciones:
            for a, b in ((r.desde, r.hasta), (r.hasta, r.desde)):
                if a == actual and b not in vistos:
                    vistos[b] = vistos[actual] + [r]
                    cola.append(b)
    return []


# 3. El camino que une todas las palabras, y las uniones de tablas que salen de él
if len(encontrados) > 1:
    inicio, tabla_inicio = encontrados[0]
    unidos = {inicio}
    sql = [f"FROM {tabla_inicio}"]
    print("\nCamino:")
    for concepto, _ in encontrados[1:]:
        for r in camino(inicio, concepto):
            if r.desde in unidos:
                nuevo, tabla = r.hasta, r.hastaTabla
            else:
                nuevo, tabla = r.desde, r.desdeTabla
            if nuevo in unidos:
                continue
            unidos.add(nuevo)
            print(f"  {r.desdeNombre} --{r.nombre}--> {r.hastaNombre}")
            sql.append(f"JOIN {tabla} ON {r.union}")
    print("\nUniones que puede escribir el agente:")
    print("\n".join(sql))
EOF
```

Paso 4: pregúntale por tres palabras de la pregunta de ventas. `--with` le dice a uv qué librería traer solo para esta ejecución.

```bash
uv run --no-project --with rdflib==7.6.0 python preguntar.py pedido comprador zona
```

La primera vez uv descarga rdflib y avisa que instaló dos paquetes; después verás:

```text
"pedido" -> pedido (tabla orders)
"comprador" -> cliente (tabla customer)
"zona" -> región (tabla region)   <- sin certificar

Camino:
  cliente --hizo pedido--> pedido
  cliente --vive en--> nación
  nación --pertenece a--> región

Uniones que puede escribir el agente:
FROM orders
JOIN customer ON orders.o_custkey = customer.c_custkey
JOIN nation ON customer.c_nationkey = nation.n_nationkey
JOIN region ON nation.n_regionkey = region.r_regionkey
```

"Comprador" y "zona" no están en ninguna tabla, y el mapa los llevó a `customer` y `region`. Nadie dijo "nación", pero el camino pasa por ahí. Al agente le falta agregar el filtro por Europa y el conteo. La marca en la región avisa que nadie revisó ese concepto, y el agente puede decirlo junto con la cifra.

Paso 5: dejar la máquina como estaba.

```bash
cd .. && rm -rf lab-ontologia
```

uv guarda rdflib en su caché; `uv cache clean` la vacía.

## Dónde lo vas a ver en el Lab

- [Experimento 04 · Agente de datos con MCP](../04-agente-de-datos-con-mcp/): ¿puede un agente responder preguntas de negocio sin inventar cifras? Una de sus rutas conecta el agente, por [MCP](mcp.md), a NVIDIA Auto-Ontology, una herramienta abierta que lee la bodega TPC-H y arma la ontología sola con un modelo de lenguaje. La guarda en una base de datos y no en Turtle, pero sus piezas son las de este post. En 542 segundos, sin que nadie la tocara, dejó 8 términos, uno por tabla (Customer, Order, Region…), los 8 con certificación "pending" (pendiente) y 6 sin descripción. Aun así, respondió "¿Cuántos pedidos hicieron los clientes de Europa en 1996?" con 46.518, la cifra correcta, y mostró su SQL. El experimento mide si ese borrador sin revisar basta para que el agente no invente cifras; el veredicto está pendiente.

## Errores típicos cuando partes

- **Buscar un valor como si fuera un concepto.** "Europa" es una fila de la tabla `region`, no un concepto. La ontología describe qué hay en las tablas, no cada dato:

  ```text
  "Europa": no está en la ontología
  ```

- **Una tilde.** Quien escribe "region" no encuentra "región":

  ```text
  "region": no está en la ontología
  ```

  Agrega las variantes como sinónimos, o busca por significado con [embeddings](embeddings.md), como hace Auto-Ontology.

- **Olvidar el punto que cierra un concepto en Turtle.** rdflib no carga el archivo:

  ```text
  rdflib.plugins.parsers.notation3.BadSyntax: at line 24 of <>:
  Bad syntax (expected '.' or '}' or ']' at end of statement)
  ```

## Lo que suele confundirse

**Ontología y [capa semántica](capa-semantica.md).** Las dos le dan significado a las tablas. La capa semántica define cifras: quien pide `ventas_netas` recibe un número, siempre con la misma fórmula. La ontología nombra conceptos y relaciones, y buena parte de eso ya está en la bodega, en los nombres de las tablas y en las columnas que apuntan a otra tabla. Por eso un programa puede armar el borrador solo, como en el experimento 04, donde no salió ninguna métrica como "ventas netas" o "margen". Qué cuenta como venta no está en ninguna tabla: lo decide alguien del negocio, que además tiene que certificar el borrador.

**Ontología y esquema.** El esquema es la lista de tablas, columnas y tipos: cómo se guardan los datos. La ontología dice qué significan y cómo los llama la gente.

## Cuándo no usarla

- Pocas tablas con nombres claros y alguien que conoce el negocio escribiendo el SQL: bastan comentarios en las columnas.
- Si el problema son cifras en disputa (ventas, margen): eso lo resuelve una capa semántica.
- Si nadie va a revisar y certificar los conceptos: un borrador sin revisar le da al agente una seguridad que no tiene.

## Para seguir aprendiendo

- [Documentación de rdflib](https://rdflib.readthedocs.io/en/stable/): la librería del ejemplo, con cómo cargar archivos y consultar con SPARQL.
- [Introducción a RDF](https://www.w3.org/TR/rdf11-primer/): las tripletas explicadas por el W3C, el organismo de los estándares de la web.
- [NVIDIA Auto-Ontology](https://github.com/NVIDIA/auto-ontology): la herramienta del experimento 04; su documentación explica cómo genera el borrador y cómo se certifica.

## Sigue con

- [Capa semántica](capa-semantica.md): la otra ruta del experimento 04, con métricas escritas a mano.
- [MCP](mcp.md): cómo llega el agente a la ontología.
- [Text-to-SQL](text-to-sql.md): lo que hace el agente sin ningún mapa.
- [Embeddings](embeddings.md): buscar un concepto por su significado.
- [LLM](llm.md): el modelo que arma el borrador y hace las preguntas.

---

*Este post lo redactó una IA a partir de los experimentos de Data Nomad Lab. Los comandos se corrieron el 14 de diciembre de 2026 y las salidas que ves son las reales.*
