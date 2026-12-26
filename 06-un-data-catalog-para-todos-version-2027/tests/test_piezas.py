import duckdb
import pytest

from catalogo import agente, definiciones, operaciones, permisos, preguntas, vueltas
from catalogo.motores import ErrorMotor, con_causa
from catalogo.servidor_mcp import texto_tabla


class MotorFalso:
    """DuckDB en memoria con el catálogo `lago`, para probar las ocho operaciones sin contenedores."""

    def __init__(self, nombre, con, falla=()):
        self.nombre, self._con, self._falla = nombre, con, falla

    def ejecutar(self, sql, como="cargador"):
        if any(sql.startswith(x) for x in self._falla):
            raise ErrorMotor("no soportado")
        try:
            return [list(f) for f in self._con.execute(sql).fetchall()]
        except duckdb.Error as e:
            raise ErrorMotor(str(e)) from e


@pytest.fixture
def con():
    c = duckdb.connect()
    c.execute("ATTACH ':memory:' AS lago; CREATE SCHEMA lago.prueba")
    return c


def test_probar_motor_pasa_las_operaciones_y_reporta_lo_que_no_se_puede(con):
    con.execute("CREATE TABLE lago.prueba.ajena (id INT, pais VARCHAR, monto DOUBLE)")
    con.execute(f"INSERT INTO lago.prueba.ajena VALUES {operaciones.VALORES}")
    m = MotorFalso("A", con, falla=("DELETE",))
    r = {x["operacion"]: x["clase"] for x in operaciones.probar_motor(m, [MotorFalso("B", con)], "lago.prueba.ajena")}
    assert r.pop("borrar") == "no_soporta"
    assert set(r.values()) == {"ok"} and len(r) == 6


def test_un_testigo_que_lee_otra_cosa_es_distinto(con):
    class Desfasado(MotorFalso):
        def ejecutar(self, sql, como="cargador"):
            return super().ejecutar(sql)[:-1] if sql.startswith("SELECT id") else super().ejecutar(sql)
    con.execute("CREATE TABLE lago.prueba.ajena (id INT, pais VARCHAR, monto DOUBLE)")
    r = operaciones.probar_motor(MotorFalso("A", con), [Desfasado("B", con)], "lago.prueba.ajena")
    assert next(x for x in r if x["operacion"] == "insertar")["clase"] == "distinto"


def test_las_preguntas_son_16_y_cada_definicion_existe():
    q = preguntas.cargar()
    tipos = [p["tipo"] for p in q["preguntas"]]
    assert {t: tipos.count(t) for t in set(tipos)} == {"directa": 6, "definicion": 6, "sin_respuesta": 4}


def test_las_definiciones_del_catalogo_son_las_escritas_en_las_preguntas():
    textos = " ".join(definiciones.leer_archivo()["tablas"].values()).lower()
    for definicion in preguntas.cargar()["definiciones"].values():
        assert definicion.lower() in textos


def test_el_texto_que_ve_el_agente_solo_cambia_en_las_descripciones():
    t = {"tabla": "orders", "descripcion": "Un pedido por fila",
         "columnas": [{"nombre": "o_orderdate", "tipo": "date", "descripcion": "Fecha del pedido"}]}
    vacia = {**t, "descripcion": "", "columnas": [{**t["columnas"][0], "descripcion": ""}]}
    assert texto_tabla(t) == "orders: Un pedido por fila\n  o_orderdate date: Fecha del pedido"
    assert texto_tabla(vacia) == "orders\n  o_orderdate date"


def test_pendientes_retoma_donde_quedo():
    ps = [{"id": "D01"}, {"id": "D02"}]
    hechas = [{"vuelta": "sin", "id": "D01", "rep": 1}]
    assert [(r, p["id"]) for r, p in vueltas.pendientes(ps, hechas, "sin", 2)] == [(1, "D02"), (2, "D01"), (2, "D02")]
    assert len(vueltas.pendientes(ps, hechas, "con", 2)) == 4


@pytest.mark.parametrize("texto, numero", [("1.234,5", 1234.5), ("1,234.5", 1234.5), (7, 7.0), ("nada", None), (None, None)])
def test_a_numero(texto, numero):
    assert agente.a_numero(texto) == numero


AJENA = "lago.prueba.ajena"


def _ajena(con):
    con.execute(f"CREATE TABLE {AJENA} (id INT, pais VARCHAR, monto DOUBLE)")
    con.execute(f"INSERT INTO {AJENA} VALUES {operaciones.VALORES}")


@pytest.mark.parametrize("falla, operacion", [("CREATE", "crear"), ("INSERT", "insertar"), ("UPDATE", "actualizar")])
def test_una_operacion_que_falla_no_arrastra_a_las_siguientes(con, falla, operacion):
    _ajena(con)
    r = {x["operacion"]: x["clase"] for x in
         operaciones.probar_motor(MotorFalso("A", con, falla=(falla,)), [MotorFalso("B", con)], AJENA)}
    assert r.pop(operacion) == "no_soporta"
    assert set(r.values()) == {"ok"}


def test_un_testigo_que_da_error_no_es_una_lectura_distinta(con):
    _ajena(con)
    class Ciego(MotorFalso):
        def ejecutar(self, sql, como="cargador"):
            if sql.startswith("SELECT unidades"):
                raise ErrorMotor("no sé leer esa columna")
            return super().ejecutar(sql)
    r = operaciones.probar_motor(MotorFalso("A", con), [Ciego("B", con)], AJENA)
    assert next(x for x in r if x["operacion"] == "agregar columna")["clase"] == "no_lee"


def test_agregar_una_columna_que_no_queda_no_pasa(con):
    _ajena(con)
    class Mudo(MotorFalso):
        def ejecutar(self, sql, como="cargador"):
            return [] if "ADD COLUMN" in sql else super().ejecutar(sql)
    r = operaciones.probar_motor(Mudo("A", con), [MotorFalso("B", con)], AJENA)
    assert next(x for x in r if x["operacion"] == "agregar columna")["clase"] == "no_lee"


@pytest.mark.parametrize("mensaje, rechazo", [
    ("HTTP 403: Principal 'agente' is not authorized", True), ("ForbiddenException: no", True),
    ("Access Denied: Cannot select", True), ("Connection refused", False), ("table 1403 does not exist", False)])
def test_solo_un_rechazo_de_permisos_cuenta_como_bloqueo(mensaje, rechazo):
    assert permisos.es_rechazo(mensaje) is rechazo


def test_no_se_mezclan_respuestas_de_otro_modelo():
    vueltas.revisar_mezcla([{"condiciones": vueltas.condiciones()}])
    with pytest.raises(RuntimeError):
        vueltas.revisar_mezcla([{"condiciones": {**vueltas.condiciones(), "modelo": "otro"}}])


def test_el_error_de_trino_muestra_la_causa():
    falla = {"message": "Failed to load table", "cause": {"message": "Forbidden: not authorized", "cause": None}}
    assert permisos.es_rechazo(con_causa(falla)) and not permisos.es_rechazo("Failed to load table")
