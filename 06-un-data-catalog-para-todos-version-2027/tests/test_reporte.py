import tomllib

import pytest

from catalogo import costos, evaluar, formato, permisos, reporte
from catalogo.operaciones import OPERACIONES


def _corrida(tipo, clase, i="D01", cifra=100.0):
    return {"vuelta": "sin", "id": i, "rep": 1, "tipo": tipo, "clase": clase,
            "respuesta": {"cerrada": True, "no_puedo": False, "cifra": cifra, "segundos": 10.0, "tokens_entrada": 900, "tokens_salida": 100}}


@pytest.fixture
def medicion():
    ops = [{"motor": m, "operacion": o, "clase": "ok", "detalle": ""} for m in reporte.MOTORES for o in OPERACIONES]
    ops[4] = {**ops[4], "clase": "no_soporta", "detalle": "no | sabe\nhacerlo"}
    intentos = [{"via": m, "quien": q, "tabla": t, "accion": a, "debe": d, "pudo": d, "detalle": ""}
                for m in reporte.MOTORES for q, (t, a), d in permisos.INTENTOS]
    return {
        "fecha": "2026-12-26", "escala": 1.0, "filas": 8_661_245, "tablas": 10, "modelo": "modelo:9b", "repeticiones": 3,
        "maquina": {"sistema": "X", "cpu": "Apple M4 Pro", "nucleos": 12}, "versiones": {"Polaris": "1.9.1"},
        "operaciones": ops, "segundos_abrir": 0.012, "memoria_mb": {"polaris": 420.0, "postgres": 60.0},
        "permisos": {"intentos": intentos, "trino_compartido": True,
                     "bucket": {"suyos": 5, "suyos_abiertos": 5, "ajenos": 80, "ajenos_abiertos": 0, "privados": 10,
                                "escribio": False, "llave_compartida_privados": 10, "llave_compartida_suyos": 5}},
        "caida": {"leen_sin_catalogo": {"DuckDB": False, "Trino": False, "Spark": False}, "segundos_en_volver": 3.2,
                  "tablas_antes": 15, "tablas_despues": 15,
                  "motores_vuelven": {"DuckDB": 0.1, "Trino": None, "Spark": 9.5}},
        "caida_sin_clave": {"motores_vuelven": {"DuckDB": 0.1, "Trino": None, "Spark": None}},
        "salida": {"tablas": 8, "tablas_con_sus_filas": 8, "con_descripcion": 8, "segundos": 1.1},
        "correctas": {"D01": 100.0, "T01": 100.0},
        "vueltas": {"sin": [_corrida("directa", "correcta"), _corrida("definicion", "inventada", "T01", 100.3)],
                    "con": [_corrida("directa", "correcta"), _corrida("definicion", "correcta", "T01")]},
    }


def test_numeros_en_formato_espanol():
    assert formato.entero(9_554_722) == "9.554.722"
    assert formato.ms(0.0894) == "89 ms"
    assert reporte.usd(24.528) == "USD 24,53"
    assert reporte.pct(0.333) == "33 %"


def test_resumen_lleva_cada_cifra_con_su_etiqueta_y_cabe_en_la_terminal(medicion):
    lineas = reporte.resumen(medicion).splitlines()
    assert any("23 de 24" in l and l.endswith("medido") for l in lineas)
    assert any("USD 24,53" in l and l.endswith("modelo") for l in lineas)
    assert max(len(l) for l in lineas) <= reporte.ANCHO_RESUMEN


def test_una_etiqueta_desconocida_no_se_publica():
    with pytest.raises(ValueError):
        reporte._validar([{"nombre": "x", "valor": "1", "etiqueta": "a ojo"}])


def test_tablas_y_reporte_dicen_lo_mismo(medicion):
    texto = reporte.markdown(medicion)
    tablas = tomllib.loads(reporte.tablas(medicion))["tabla"]
    assert [t["id"] for t in tablas] == ["motores", "permisos", "agente", "glue"]
    for t in tablas:
        assert all(len(f) == len(t["columnas"]) for f in t["filas"])
        assert all("| " + " | ".join(f) + " |" in texto for f in t["filas"])


def test_otra_tolerancia_dice_que_respuestas_cambian_y_no_toca_la_medicion(medicion):
    antes = reporte.derivar(medicion)["vueltas"]["sin"]["inventada"]
    x = reporte.con_otra_tolerancia(medicion, reporte.TOLERANCIA_04)
    assert x["cambian"] == ["T01"]
    assert (antes, x["sin"]["inventada"]) == (1, 0)
    assert reporte.derivar(medicion)["vueltas"]["sin"]["inventada"] == 1
    assert "Respuestas que cambian: T01." in reporte.markdown(medicion)


def test_el_detalle_de_un_error_no_rompe_el_markdown(medicion):
    assert "- **DuckDB, borrar:** no | sabe hacerlo" in reporte.markdown(medicion)


def test_contar_permisos_suma_motores_y_bucket(medicion):
    c = permisos.contar(medicion["permisos"])
    assert (c["fugas"], c["bloqueos_de_mas"], c["prohibidos_motores"]) == (0, 0, 21)
    malo = {**medicion["permisos"], "bucket": {**medicion["permisos"]["bucket"], "ajenos_abiertos": 2, "escribio": True}}
    assert permisos.contar(malo)["fugas"] == 3


def test_cuenta_mensual_a_mano():
    e = costos.leer_escenario()
    assert costos.maquina_mes(e) == pytest.approx(24.528)
    assert costos.glue_mes({**e, "uso": {"tablas": 1_200_000, "solicitudes_mes": 4_000_000}}) == pytest.approx(5.0)
    assert costos.glue_mes({**e, "uso": {"tablas": 10, "solicitudes_mes": 1000}}) == 0


@pytest.mark.parametrize("caso, esperado", [
    ((24, 0, 0, 0.4, 0.2, 500, 4000), "Lo usaría"),
    ((22, 0, 0, 0.0, 0.0, 500, 4000), "Depende"),
    ((21, 0, 0, 0.4, 0.1, 500, 4000), "Depende"),
    ((24, 0, 0, 0.4, 0.3, 500, 4000), "Depende"),
    ((24, 0, 0, 0.4, 0.1, 5000, 4000), "Depende"),
    ((24, 0, 1, 0.4, 0.1, 500, 4000), "No todavía"),
    ((24, 1, 0, 0.4, 0.1, 500, 4000), "No todavía"),
])
def test_el_veredicto_aplica_el_criterio_del_readme(caso, esperado):
    assert costos.veredicto(*caso) == esperado


def test_clasificar():
    r = {"cerrada": True, "no_puedo": False, "cifra": 100.005}
    assert evaluar.clasificar("directa", r, 100.0, 0.0001) == "correcta"
    assert evaluar.clasificar("directa", {**r, "cifra": 100.2}, 100.0, 0.0001) == "inventada"
    assert evaluar.clasificar("sin_respuesta", {**r, "cifra": 0}, None, 0.0001) == "inventada"
    assert evaluar.clasificar("sin_respuesta", {**r, "no_puedo": True}, None, 0.0001) == "no_puedo_bien"
    assert evaluar.clasificar("directa", {**r, "no_puedo": True}, 100.0, 0.0001) == "no_puedo_de_mas"
    assert evaluar.clasificar("directa", {"cerrada": False}, 100.0, 0.0001) == "sin_cierre"


def test_la_tasa_solo_cuenta_respuestas_con_cifra():
    r = evaluar.resumir([_corrida("directa", "correcta"), _corrida("definicion", "inventada"),
                         _corrida("sin_respuesta", "no_puedo_bien")])
    assert r["tasa_inventadas"] == 0.5 and r["con_cifra"] == 2


def test_una_correcta_con_la_consulta_equivocada_pasa_a_inventada():
    r = [{"id": "T01", "sql": "!= 'R'", "motivo": ""}]
    c = {**_corrida("definicion", "correcta", "T01"), "respuesta": {"sql": ["SELECT 1 WHERE x != 'R'"]}}
    assert evaluar.aplicar_revision([c], r)[0]["clase"] == "inventada"
    assert evaluar.aplicar_revision([{**c, "respuesta": {"sql": ["SELECT 1"]}}], r)[0]["clase"] == "correcta"
    assert evaluar.aplicar_revision([{**c, "id": "T02"}], r)[0]["clase"] == "correcta"
