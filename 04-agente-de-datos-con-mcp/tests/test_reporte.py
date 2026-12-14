import tomllib

from agente import formato, reporte

RUTA = {"preguntas_inventadas": 4, "preguntas_inventadas_por_tipo": {"directa": 1, "definicion": 3,
                                                                    "sin_respuesta": 0},
        "respuestas_inventadas": 7, "respuestas_con_cifra": 70, "tasa_inventadas": 0.1, "correctas": 18,
        "con_respuesta": 24, "no_puedo_bien": 6, "sin_respuesta": 6, "no_puedo_de_mas": 2, "sin_cierre": 1,
        "respuestas": 90, "estables": 25, "segundos_mediana": 40.2, "segundos_peor": 120.0,
        "entrada_mediana": 43000, "salida_mediana": 1500, "costo": {"mediana": 0.0071, "peor": 0.02, "total": 0.9},
        "preparacion": {"segundos": 0, "horas_persona": 0.0}}
MEDICION = {"fecha": "2026-12-13", "modelo": "qwen3.5:9b", "ollama": "0.40.21", "repeticiones": 3,
            "preguntas": 30,
            "maquina": {"sistema": "Darwin", "cpu": "Apple M4 Pro", "nucleos": 12, "memoria_gb": 24},
            "precio_referencia": {"modelo": "modelo-x", "entrada_usd_millon": 0.1, "salida_usd_millon": 0.4,
                                  "fuente": "https://ejemplo.com", "revisado": "2026-12-12"},
            "rutas": {"sql": RUTA, "slayer": {**RUTA, "preguntas_inventadas": 0, "respuestas_inventadas": 0,
                                              "preparacion": {"segundos": 3, "horas_persona": 2.0}}},
            "detalle": [{"id": "T01", "texto": "¿Cuánto vendimos?", "tipo": "definicion", "correcta": 1.5,
                         "rutas": {"sql": ["inventada", "correcta", "correcta"], "slayer": ["correcta"] * 3}},
                        {"id": "N01", "texto": "¿Publicidad?", "tipo": "sin_respuesta", "correcta": None,
                         "rutas": {"sql": ["no_puedo_bien"] * 3, "slayer": ["sin_cierre"] * 3}}]}


def test_numeros_en_formato_espanol():
    assert formato.entero(9_554_722) == "9.554.722"
    assert formato.numero(6746078698.7723, 2) == "6.746.078.698,77"
    assert formato.porcentaje(0.1234) == "12 %"
    assert formato.porcentaje(0.034) == "3,4 %"
    assert formato.usd(0.0042, 4) == "USD 0,0042"
    assert formato.fecha_larga("2026-12-13") == "13 de diciembre de 2026"


def test_resumen_cabe_en_la_terminal_y_lleva_etiquetas():
    texto = reporte.resumen(MEDICION)
    assert all(len(linea) <= reporte.ANCHO_RESUMEN for linea in texto.splitlines())
    assert "medido" in texto and "estimado" in texto
    assert "4/30" in texto


def test_markdown_marca_cada_repeticion_y_aplica_el_criterio():
    texto = reporte.markdown(MEDICION)
    assert "✗✓✓" in texto            # T01 en SQL: inventada y después correcta
    assert "| T01 ¿Cuánto vendimos? | 1,50 |" in texto
    assert "| N01 ¿Publicidad? | no hay |" in texto
    assert "| SQL directo | no cumple | no cumple |" in texto       # inventa en 7 respuestas
    assert "| Capa a mano | cumple | cumple |" in texto


def test_tablas_es_toml_valido_con_una_columna_por_ruta():
    tablas = tomllib.loads(reporte.tablas(MEDICION))["tabla"]
    assert [t["id"] for t in tablas] == ["resultados", "inventadas"]
    assert all(len(f) == len(tablas[0]["columnas"]) for f in tablas[0]["filas"])
    assert tablas[1]["total"] == ["Total", "4 de 30", "0 de 30"]


def test_resumen_sin_rutas():
    assert "todavía no hay" in reporte.resumen({**MEDICION, "rutas": {}})


def test_umbral_de_explorar_es_el_10_por_ciento_de_las_preguntas():
    ruta = {**RUTA, "preguntas_inventadas": 2, "correctas": 9, "con_respuesta": 9}
    doce = {**MEDICION, "preguntas": 12, "repeticiones": 1, "rutas": {"sql": ruta}}
    treinta = {**MEDICION, "preguntas": 30, "repeticiones": 1, "rutas": {"sql": ruta}}
    assert "| SQL directo | no cumple |" in "\n".join(reporte._criterio(doce))
    assert "| SQL directo | cumple |" in "\n".join(reporte._criterio(treinta))


def test_la_revision_aparece_como_codigo_flecha_revisado():
    revisado = {"preguntas_inventadas": 5, "tasa_inventadas": 0.2, "correctas": 17,
                "preguntas_inventadas_por_tipo": {"directa": 2, "definicion": 3, "sin_respuesta": 0}}
    rutas = {r: {**v, "revisado": revisado} for r, v in MEDICION["rutas"].items()}
    m = {**MEDICION, "rutas": rutas, "revision": [{"ruta": "sql", "id": "D06", "motivo": "otro filtro"}]}
    tablas = tomllib.loads(reporte.tablas(m))["tabla"]
    inventadas = next(t for t in tablas if t["id"] == "inventadas")
    assert inventadas["filas"][0][1] == "1 (2)"
    assert inventadas["total"][1] == "4 (5) de 30"
    assert "D06, SQL directo:** otro filtro" in reporte.markdown(m)
