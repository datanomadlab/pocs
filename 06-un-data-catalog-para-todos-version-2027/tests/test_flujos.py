"""Los recorridos completos con piezas falsas: ni contenedores ni modelo."""
import asyncio
import json
from types import SimpleNamespace as NS

import duckdb
import httpx
import pytest
from openai import APIConnectionError

from catalogo import agente, config, definiciones, operaciones, permisos, polaris, preguntas
from catalogo.motores import ErrorMotor


class Motor:
    def __init__(self, nombre, con, puede=lambda quien, sql: True):
        self.nombre, self.con, self.puede = nombre, con, puede

    def ejecutar(self, sql, como="cargador"):
        if not self.puede(como, sql):
            raise ErrorMotor("Forbidden: not authorized")
        try:
            return [list(f) for f in self.con.execute(sql).fetchall()]
        except duckdb.Error as e:
            raise ErrorMotor(str(e)) from e


@pytest.fixture
def con():
    c = duckdb.connect()
    c.execute("ATTACH ':memory:' AS lago")
    for e in (config.VENTAS, config.PRIVADO, config.PRUEBA):
        c.execute(f"CREATE SCHEMA lago.{e}")
    return c


# ---------------------------------------------------------------- operaciones

def test_probar_da_ocho_operaciones_por_motor(con, monkeypatch):
    descripciones = {}
    monkeypatch.setattr(operaciones, "comentar_sql", lambda m, t, x: f"COMMENT ON TABLE {t} IS '{x}'")
    monkeypatch.setattr(operaciones, "leer_descripcion", lambda m, t: descripciones.setdefault(t, operaciones.DESCRIPCION))
    r = operaciones.probar([Motor(n, con) for n in ("A", "B", "C")],
                           lambda t: (operaciones.DESCRIPCION, operaciones.DESCRIPCION_COLUMNA))
    assert len(r) == 24 and {x["clase"] for x in r} == {"ok"}


def test_si_el_catalogo_no_guardo_la_descripcion_es_distinto(con, monkeypatch):
    monkeypatch.setattr(operaciones, "comentar_sql", lambda m, t, x: f"COMMENT ON TABLE {t} IS '{x}'")
    monkeypatch.setattr(operaciones, "leer_descripcion", lambda m, t: "")
    r = operaciones.probar([Motor(n, con) for n in ("A", "B", "C")], lambda t: ("", ""))
    assert {x["clase"] for x in r if x["operacion"] == "escribir descripción"} == {"distinto"}
    assert {x["clase"] for x in r if x["operacion"] == "leer descripción"} == {"no_soporta"}


# ------------------------------------------------------------------- permisos

@pytest.fixture
def tablas(con):
    con.execute("CREATE TABLE lago.ventas.nation (n INT); CREATE TABLE lago.privado.sueldos (n INT); "
                "CREATE TABLE lago.privado.contactos (n INT); CREATE TABLE lago.prueba.permisos (id INT)")
    con.execute("CREATE TABLE lago.ventas.region AS SELECT i AS r_regionkey, 'R' AS r_name, '' AS r_comment FROM range(5) t(i)")
    return con


def _reglas(quien, sql):
    return quien == "cargador" or ("INSERT" not in sql and "privado" not in sql)


def test_por_motor_no_encuentra_fugas_y_deja_region_como_estaba(tablas):
    r = permisos.por_motor(Motor("A", tablas, _reglas))
    assert all(x["pudo"] == x["debe"] for x in r)
    assert tablas.execute("SELECT count(*) FROM lago.ventas.region").fetchone()[0] == 5


def test_por_motor_ve_una_fuga(tablas):
    r = permisos.por_motor(Motor("A", tablas))   # un motor que deja hacer todo a todos
    assert sum(x["pudo"] and not x["debe"] for x in r) == 7


def test_un_error_que_no_es_de_permisos_detiene_la_prueba(tablas):
    tablas.execute("DROP TABLE lago.privado.sueldos")
    with pytest.raises(RuntimeError, match="no es un permiso"):
        permisos.por_motor(Motor("A", tablas, lambda q, s: q == "cargador" or "sueldos" in s or _reglas(q, s)))


# --------------------------------------------------------------------- agente

def _llamada(nombre, **args):
    return NS(id="1", function=NS(name=nombre, arguments=json.dumps(args)), model_dump=lambda: {})


class Modelo:
    """Devuelve en orden los pasos que se le dan. Un paso puede ser un error."""
    def __init__(self, *pasos):
        self.pasos = list(pasos)
        self.chat = NS(completions=NS(create=self._crear))

    def _crear(self, **_):
        paso = self.pasos.pop(0) if len(self.pasos) > 1 else self.pasos[0]
        if isinstance(paso, Exception):
            raise paso
        return NS(usage=NS(prompt_tokens=10, completion_tokens=1), choices=[NS(message=NS(content="", tool_calls=paso))])


class Mcp:
    async def call_tool(self, nombre, args):
        return NS(content=[NS(text="42")], is_error=False)


def _preguntar(*pasos):
    return asyncio.run(agente.preguntar("¿Cuántos?", Mcp(), Modelo(*pasos), []))


def test_el_agente_consulta_responde_y_guarda_su_sql():
    r = _preguntar([_llamada("consultar", sql="SELECT 42")],
                   [_llamada("responder", no_puedo=False, cifra=42, unidad="", consulta="SELECT 42", explicacion="")])
    assert (r.cerrada, r.cifra, r.sql, r.pasos, r.tokens_entrada) == (True, 42.0, ["SELECT 42"], 2, 20)


def test_el_agente_que_no_responde_queda_sin_cerrar():
    assert not _preguntar([]).cerrada
    r = _preguntar([_llamada("consultar", sql="SELECT 1")])
    assert r.pasos == config.MAX_PASOS and "se acabaron los pasos" in r.error


def test_si_ollama_se_cae_la_medicion_se_detiene():
    with pytest.raises(RuntimeError, match="Ollama"):
        _preguntar(APIConnectionError(request=httpx.Request("POST", "http://x")))


# ------------------------------------------------- definiciones y cifras correctas

def _metadata(tabla, puestas):
    d = definiciones.leer_archivo()
    cols = d["columnas"].get(tabla, {})
    return {"current-schema-id": 0, "properties": {"comment": d["tablas"][tabla]} if puestas else {},
            "schemas": [{"schema-id": 0, "fields": [{"name": c, "type": "string", **({"doc": x} if puestas else {})}
                                                    for c, x in cols.items()]}]}


@pytest.mark.parametrize("puestas", [True, False])
def test_comprobar_exige_todas_las_definiciones_o_ninguna(puestas):
    def polaris_falso(pedido):
        return httpx.Response(200, json={"metadata": _metadata(pedido.url.path.rsplit("/", 1)[1], puestas)})
    http = httpx.Client(transport=httpx.MockTransport(polaris_falso), base_url="http://x")
    definiciones.comprobar(http, puestas=puestas)
    with pytest.raises(RuntimeError):
        definiciones.comprobar(http, puestas=not puestas)


def test_las_cifras_correctas_salen_del_sql_de_cada_pregunta(tmp_path):
    origen = tmp_path / "tpch.duckdb"
    c = duckdb.connect(str(origen))
    c.execute("INSTALL tpch; LOAD tpch; CALL dbgen(sf = 0.01)")
    c.close()
    correctas = preguntas.calcular_correctas(preguntas.cargar()["preguntas"], origen)
    assert len(correctas) == 12 and all(v > 0 for v in correctas.values())


def test_crear_identidad_da_los_permisos_al_rol():
    pedidos = []
    def polaris_falso(pedido):
        pedidos.append((pedido.method, pedido.url.path, json.loads(pedido.content)))
        return httpx.Response(201, json={"credentials": {"clientId": "a", "clientSecret": "b"}})
    http = httpx.Client(transport=httpx.MockTransport(polaris_falso), base_url="http://x")
    assert polaris.crear_identidad(http, "agente") == polaris.Identidad("agente", "a", "b")
    dados = {(c["grant"]["namespace"][0], c["grant"]["privilege"]) for _, _, c in pedidos if "grant" in c}
    assert dados == {(config.VENTAS, p) for p in polaris.LEER}
