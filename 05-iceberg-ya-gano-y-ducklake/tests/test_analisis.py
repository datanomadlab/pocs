import pytest
from ejemplo import celda, medicion

from lagos import analisis


def _veredicto(**cambios):
    return analisis.veredicto(analisis.resumir(medicion(**cambios)["celdas"]))["veredicto"]


def test_percentil_calculado_a_mano():
    assert analisis.percentil([5, 1, 4, 2, 3], 50) == 3
    assert analisis.percentil(list(range(1, 101)), 95) == 95
    with pytest.raises(ValueError):
        analisis.percentil([], 50)


def test_cada_cifra_es_la_mediana_de_las_rondas():
    rondas = [celda("iceberg", 1, r, mantener=m, insert=i) for r, m, i in ((1, 10, 0.1), (2, 99, 0.5), (3, 12, 0.2))]
    r = analisis.resumir(rondas)["iceberg", 1]
    assert r["mantenimiento_s"] == 12
    assert r["inserts_por_s"] == pytest.approx(5)


def test_lo_usaria_si_cumple_todo_y_el_mantenimiento_de_iceberg_importa():
    assert _veredicto() == "Lo usaría"


def test_depende_si_el_mantenimiento_de_iceberg_toma_menos_de_un_minuto():
    assert _veredicto(iceberg={"mantener": 59.0}) == "Depende"


def test_depende_si_solo_cumple_un_tamano_de_lote():
    m = medicion()
    celdas = [celda("ducklake", 10, archivos=5000) if (c["columna"], c["lote"]) == ("ducklake", 10) else c for c in m["celdas"]]
    assert analisis.veredicto(analisis.resumir(celdas))["veredicto"] == "Depende"


@pytest.mark.parametrize("cambio", [{"archivos": 600}, {"insert": 0.2}, {"antes": 0.21}, {"mantener": 45.0}])
def test_no_todavia_si_ninguna_combinacion_cumple_las_cuatro(cambio):
    assert _veredicto(ducklake=cambio) == "No todavía"


def test_sin_los_lotes_del_criterio_no_hay_veredicto():
    celdas = [c for c in medicion()["celdas"] if c["lote"] == 100]
    assert analisis.veredicto(analisis.resumir(celdas))["veredicto"] == analisis.SIN_VEREDICTO


def test_el_umbral_cero_tambien_es_una_combinacion():
    celdas = [celda(c["columna"], c["lote"], archivos=5000) if c["columna"] in ("ducklake", "ducklake_1000") and c["lote"] != 1
              else c for c in medicion()["celdas"]]
    detalle = analisis.veredicto(analisis.resumir(celdas))["detalle"]
    assert ("ducklake_0", 1) in detalle


def test_el_insert_se_compara_al_empezar_y_al_terminar():
    m = {**celda("iceberg"), "inserts_s": [0.01] * 100 + [0.02] * 50 + [0.04] * 100}
    r = analisis.resumir([m])["iceberg", 1]
    assert (r["insert_p50_inicio"], r["insert_p50_final"]) == (0.01, 0.04)
