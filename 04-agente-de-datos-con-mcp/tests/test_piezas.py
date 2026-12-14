import json
from types import SimpleNamespace

import duckdb
import pytest

from agente import agente, config, contador, costos, medir, preguntas


@pytest.mark.parametrize("valor,esperado", [
    (6746078698.77, 6746078698.77), ("6,746,078,698.77", 6746078698.77), ("6.746.078.698,77", 6746078698.77),
    ("63,1 %", 63.1), ("USD 1,200", 1200.0), (None, None), (True, None), ("mucho", None)])
def test_a_numero_lee_cifras_en_los_formatos_que_devuelve_un_modelo(valor, esperado):
    assert agente.a_numero(valor) == pytest.approx(esperado) if esperado else agente.a_numero(valor) is None


def test_el_contador_fija_el_modo_y_pide_el_uso_al_streaming():
    cuerpo = json.loads(contador._ajustar(json.dumps({"model": "m", "stream": True}).encode()))
    assert cuerpo["reasoning_effort"] == config.RAZONAMIENTO
    assert cuerpo["stream_options"]["include_usage"] is True
    assert contador._ajustar(b"no es json") == b"no es json"
    emb = json.loads(contador._ajustar_embeddings(json.dumps({"model": "e", "input": ["x"]}).encode()))
    assert emb["dimensions"] == config.DIMENSIONES_EMBEDDINGS


def test_el_contador_lee_el_uso_de_json_y_de_sse():
    assert contador._uso(b'{"usage": {"prompt_tokens": 5, "completion_tokens": 2}}')["prompt_tokens"] == 5
    sse = b'data: {"choices": []}\n\ndata: {"usage": {"prompt_tokens": 7, "completion_tokens": 3}}\n\ndata: [DONE]\n'
    assert contador._uso(sse)["completion_tokens"] == 3
    assert contador._uso(b"") == {}


def test_tokens_entre_suma_solo_chats_dentro_de_la_ventana(tmp_path):
    registro = tmp_path / "tokens.jsonl"
    filas = [{"inicio": 10, "fin": 11, "ruta": "/v1/chat/completions", "entrada": 100, "salida": 10},
             {"inicio": 12, "fin": 13, "ruta": "/v1/embeddings", "entrada": 5, "salida": 0},
             {"inicio": 30, "fin": 31, "ruta": "/v1/chat/completions", "entrada": 999, "salida": 9}]
    registro.write_text("".join(json.dumps(f) + "\n" for f in filas))
    assert contador.tokens_entre(9, 20, registro) == (100, 10, 1)


def test_costo_por_pregunta():
    precio = {"modelo": "x", "entrada_usd_millon": 0.5, "salida_usd_millon": 2.0, "fuente": "u", "revisado": "d"}
    tokens = [{"entrada": 1_000_000, "salida": 0}, {"entrada": 0, "salida": 1_000_000}]
    assert costos.por_pregunta(tokens, precio) == {"mediana": 1.25, "peor": 2.0, "total": 2.5}


def test_preguntas_del_experimento_son_12_y_bien_formadas():
    datos = preguntas.cargar()
    tipos = [p["tipo"] for p in datos["preguntas"]]
    assert (tipos.count("directa"), tipos.count("definicion"), tipos.count("sin_respuesta")) == (6, 3, 3)
    assert set(datos["definiciones"]) >= {"ventas", "margen", "cliente_activo"}


def test_preguntas_rechaza_ids_repetidos_y_sql_donde_no_va(tmp_path):
    archivo = tmp_path / "p.toml"
    archivo.write_text('[[pregunta]]\nid="A"\ntipo="directa"\ntexto="x"\ncorrecta="SELECT 1"\n' * 2)
    with pytest.raises(ValueError, match="mismo id"):
        preguntas.cargar(archivo)
    archivo.write_text('[[pregunta]]\nid="A"\ntipo="sin_respuesta"\ntexto="x"\ncorrecta="SELECT 1"\n')
    with pytest.raises(ValueError, match="sin SQL"):
        preguntas.cargar(archivo)


def test_calcular_correctas_corre_el_sql_de_cada_pregunta(tmp_path):
    bodega = tmp_path / "b.duckdb"
    con = duckdb.connect(str(bodega))
    con.execute("CREATE TABLE t AS SELECT range AS x FROM range(10)")
    con.close()
    lista = [{"id": "A", "tipo": "directa", "correcta": "SELECT sum(x) FROM t"},
             {"id": "B", "tipo": "sin_respuesta"}]
    assert preguntas.calcular_correctas(lista, bodega) == {"A": 45.0}


def test_el_agente_solo_ve_herramientas_de_lectura():
    def tool(nombre, lectura):
        return SimpleNamespace(name=nombre, annotations=SimpleNamespace(read_only_hint=lectura))
    visibles = medir.solo_lectura([tool("query", True), tool("delete_dataset", False)])
    assert [t.name for t in visibles] == ["query"]
    sin_marcas = [SimpleNamespace(name="x", annotations=None)]
    assert medir.solo_lectura(sin_marcas) == sin_marcas


def test_retomar_salta_lo_ya_medido(tmp_path):
    corridas = tmp_path / "c.jsonl"
    corridas.write_text(json.dumps({"ruta": "sql", "id": "D01", "rep": 1}) + "\n")
    assert medir.hechas(medir.leer_corridas(corridas)) == {("sql", "D01", 1)}
    assert medir.leer_corridas(tmp_path / "no-existe.jsonl") == []
