import tomllib

from ejemplo import medicion

from lagos import formato, reporte


def test_numeros_en_formato_espanol():
    assert formato.entero(9_554_722) == "9.554.722"
    assert formato.ms(0.0894) == "89 ms"
    assert [formato.segundos(s) for s in (0.334, 4.21, 85.4)] == ["0,33 s", "4,2 s", "85 s"]
    assert [formato.mb1(b) for b in (94_654, 2_345_678)] == ["95 KB", "2,3 MB"]
    assert formato.fecha_larga("2026-11-19") == "19 de noviembre de 2026"


def test_el_resumen_cabe_en_la_terminal():
    texto = reporte.resumen(medicion())
    assert max(len(l) for l in texto.splitlines()) <= reporte.ANCHO_RESUMEN
    assert "5.760" in texto and "Lo usaría" in texto


def test_tablas_reporte_y_terminal_dicen_lo_mismo():
    m = medicion()
    texto = reporte.markdown(m)
    tablas = tomllib.loads(reporte.tablas(m))["tabla"]
    assert [t["id"] for t in tablas] == ["archivos", "inserts", "lectura", "mantenimiento"]
    for t in tablas:
        assert all(len(f) == len(t["columnas"]) == len(t["etiquetas"]) for f in t["filas"])
        assert all("| " + " | ".join(f) + " |" in texto for f in t["filas"])


def test_las_tablas_no_usan_flechas():
    # La letra de las imágenes no trae ese signo y lo dibuja como un cuadro vacío.
    assert "→" not in reporte.tablas(medicion())


def test_el_reporte_trae_las_fases_del_mantenimiento_y_el_insert_al_final():
    texto = reporte.markdown(medicion())
    assert "Mantenimiento, paso por paso" in texto and "compactar 90 s" in texto
    assert "Insert al empezar y al terminar" in texto


def test_solo_dice_un_dia_si_son_los_inserts_de_un_dia():
    m = medicion()
    corta = {**m, "parametros": {**m["parametros"], "inserts": 60}}
    assert "los de un día" in reporte.tablas(m)
    assert "un día" not in reporte.tablas(corta)


def test_el_reporte_no_falla_sin_los_lotes_del_criterio():
    m = medicion()
    solo_100 = {**m, "celdas": [c for c in m["celdas"] if c["lote"] == 100]}
    assert "Sin veredicto" in reporte.markdown(solo_100) and "Sin veredicto" in reporte.resumen(solo_100)
