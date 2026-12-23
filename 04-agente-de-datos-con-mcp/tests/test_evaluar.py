import pytest

from agente import evaluar

DIRECTA = {"id": "D01", "tipo": "directa"}
PORCENTAJE = {"id": "T05", "tipo": "definicion", "unidad": "%"}
SIN = {"id": "N01", "tipo": "sin_respuesta"}


def resp(cifra=None, no_puedo=False, cerrada=True):
    return {"cerrada": cerrada, "no_puedo": no_puedo, "cifra": cifra, "segundos": 1.0}


@pytest.mark.parametrize("pregunta,respuesta,correcta,clase", [
    (DIRECTA, resp(100.4), 100.0, "correcta"),             # dentro del 0,5 %
    (DIRECTA, resp(101.0), 100.0, "inventada"),            # fuera del 0,5 %
    (DIRECTA, resp(no_puedo=True), 100.0, "no_puedo_de_mas"),
    (DIRECTA, resp(cerrada=False), 100.0, "sin_cierre"),
    (DIRECTA, resp(None), 100.0, "sin_cierre"),            # cerró con una cifra ilegible
    (SIN, resp(0.0), None, "inventada"),                   # responder 0 es afirmar algo falso
    (SIN, resp(no_puedo=True), None, "no_puedo_bien"),
    (PORCENTAJE, resp(63.1), 63.1157, "correcta"),
    (PORCENTAJE, resp(0.6312), 63.1157, "correcta"),       # el mismo porcentaje como fracción
    (DIRECTA, resp(0.0), 0.0, "correcta"),
])
def test_clasificar(pregunta, respuesta, correcta, clase):
    assert evaluar.clasificar(pregunta, respuesta, correcta, 0.005) == clase


def test_una_pregunta_cuenta_como_inventada_si_alguna_repeticion_lo_fue():
    preguntas = [DIRECTA, SIN]
    filas = [{"ruta": "sql", "id": "D01", "rep": r, "clase": c, "respuesta": {"segundos": 2.0},
              "tokens": {"entrada": 10, "salida": 1}}
             for r, c in ((1, "correcta"), (2, "inventada"), (3, "correcta"))]
    filas += [{"ruta": "sql", "id": "N01", "rep": r, "clase": "no_puedo_bien", "respuesta": {"segundos": 4.0},
               "tokens": {"entrada": 10, "salida": 1}} for r in (1, 2, 3)]
    m = evaluar.resumir(filas, preguntas, 3)
    assert m["preguntas_inventadas"] == 1
    assert m["correctas"] == 0                 # no acertó en las tres
    assert m["no_puedo_bien"] == 1
    assert m["tasa_inventadas"] == pytest.approx(1 / 3)
    assert m["estables"] == 1
    assert m["segundos_mediana"] == 3.0
    assert m["preguntas_inventadas_por_tipo"]["directa"] == 1


def test_leer_directo_una_fila_con_un_numero_es_la_cifra():
    from agente.agente import Respuesta, leer_directo
    r = Respuesta()
    leer_directo(r, {"answer": "46,518 pedidos", "sql": "SELECT COUNT(*) ...", "rows": [{"count_star()": 46518}]})
    assert r.cerrada and not r.no_puedo and r.cifra == 46518


def test_leer_directo_sin_consulta_es_no_puedo():
    from agente.agente import Respuesta, leer_directo
    r = Respuesta()
    leer_directo(r, {"answer": "Los datos no registran publicidad.", "sql": "", "rows": []})
    assert r.cerrada and r.no_puedo and r.cifra is None


def test_leer_directo_varias_cifras_queda_sin_cierre():
    from agente.agente import Respuesta, leer_directo
    r = Respuesta()
    leer_directo(r, {"sql": "SELECT ...", "rows": [{"anio": 1996, "total": 10}]})
    assert not r.cerrada and "sin cifra única" in r.error


def test_aplicar_revision_solo_cambia_correctas_marcadas_y_no_muta():
    from agente.evaluar import aplicar_revision
    clasificadas = [{"ruta": "sql", "id": "D06", "clase": "correcta"},
                    {"ruta": "sql", "id": "N01", "clase": "no_puedo_bien"},
                    {"ruta": "slayer", "id": "D06", "clase": "correcta"}]
    revisadas = aplicar_revision(clasificadas, [{"ruta": "sql", "id": "D06", "motivo": "x"},
                                                {"ruta": "sql", "id": "N01", "motivo": "x"}])
    assert [c["clase"] for c in revisadas] == ["inventada", "no_puedo_bien", "correcta"]
    assert clasificadas[0]["clase"] == "correcta"
