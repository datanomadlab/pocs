import gzip

import duckdb
import pytest

from lagos import almacen, config, datos, medir


@pytest.fixture
def parquet(tmp_path):
    origen, destino = tmp_path / "v.gz", tmp_path / "filas.parquet"
    lineas = [f'es Página_"{i}" {i} 0' for i in range(30)] + [f"es.m Otra_{i} 1 0" for i in range(30)] + ["en Ajena 9 0"]
    origen.write_bytes(gzip.compress("\n".join(lineas).encode()))
    assert datos.preparar(origen, destino, 50) == 50
    return destino


def test_las_filas_quedan_numeradas_sin_huecos_y_solo_en_espanol(parquet):
    r = duckdb.sql(f"SELECT min(id), max(id), count(DISTINCT id), count(*) FILTER (proyecto NOT IN ('es', 'es.m')) FROM '{parquet}'")
    assert r.fetchall() == [(0, 49, 50, 0)]


def test_pedir_mas_filas_de_las_que_hay_falla(parquet, tmp_path):
    with pytest.raises(ValueError, match="hacen falta 500"):
        datos.preparar(tmp_path / "v.gz", tmp_path / "x.parquet", 500)


def test_un_archivo_distinto_al_medido_no_se_usa(tmp_path):
    (tmp_path / "pageviews.gz").write_bytes(b"otra cosa")
    with pytest.raises(RuntimeError, match="sha256"):
        datos.descargar(tmp_path / "pageviews.gz")


@pytest.mark.parametrize("lote", [1, 5])
def test_los_lotes_suman_lo_mismo_que_las_filas_de_origen(parquet, lote):
    p = config.Parametros(10, (lote,), 1, 1)
    with duckdb.connect() as con:
        datos.cargar_en_memoria(con, parquet)
        con.execute(f"CREATE TABLE t ({datos.COLUMNAS})")
        for i in range(p.inserts):
            con.execute(datos.sql_lote("t", i, lote))
        assert con.execute("SELECT count(*), count(DISTINCT momento) FROM t").fetchone() == (10 * lote, 10)
        hay = {q: [list(f) for f in con.execute(s).fetchall()] for q, s in medir.consultas("t", p.inserts).items()}
    assert hay == medir.respuestas_esperadas(parquet, lote, p)


def test_contar_separa_datos_de_metadatos():
    c = almacen.contar({"a/1.parquet": 10, "a/m.avro": 3, "a/v.metadata.json": 4})
    assert (c.datos, c.metadatos, c.archivos, c.bytes_datos, c.bytes_metadatos) == (1, 2, 3, 10, 7)


@pytest.mark.parametrize("nombre, valor", [("INSERTS", "cero"), ("INSERTS", "0"), ("LOTES", "1;10"), ("LOTES", "0,5")])
def test_una_configuracion_mal_escrita_se_rechaza(monkeypatch, nombre, valor):
    monkeypatch.setenv(nombre, valor)
    with pytest.raises(ValueError):
        config.parametros()
