"""Las cuatro columnas de verdad, con pocos inserts. Usa su propio proyecto de Docker y otros puertos,
para no tocar una medición en curso. Se salta si Docker no está abierto."""
import json
import subprocess
import tomllib

import pytest

from lagos import __main__ as cli
from lagos import almacen, config, datos, formatos, medir, servicios

INSERTS = 6


def _hay_docker():
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


pytestmark = pytest.mark.skipif(not _hay_docker(), reason="Docker no está abierto")


@pytest.fixture(scope="module")
def entorno(tmp_path_factory):
    """Los servicios arriba y 72 filas inventadas."""
    parche, carpeta = pytest.MonkeyPatch(), tmp_path_factory.mktemp("lagos")
    for nombre, valor in {"COMPOSE_PROJECT_NAME": "lab05-pruebas", "PUERTO_S3": "58334", "PUERTO_CATALOGO": "58182",
                          "PUERTO_POSTGRES": "55433", "INSERTS": str(INSERTS), "LOTES": "1,12", "RONDAS": "1",
                          "REPETICIONES": "1"}.items():
        parche.setenv(nombre, valor)
    filas = carpeta / "filas.parquet"
    import duckdb
    duckdb.connect().execute(f"""COPY (SELECT r AS id, if(r % 2 = 0, 'es', 'es.m') AS proyecto, 'P' || r AS pagina,
                                 r::INTEGER AS vistas FROM range(72) t(r)) TO '{filas}' (FORMAT parquet)""")
    for nombre, valor in {"DATOS": carpeta, "MEDICION": carpeta / "medicion.json", "RESULTADOS": config.RAIZ / "data" / "prueba.md",
                          "TABLAS": carpeta / "tablas.toml"}.items():
        parche.setattr(config, nombre, valor)
    parche.setattr(cli, "FILAS", filas)
    (config.RAIZ / "data").mkdir(exist_ok=True)
    formatos.instalar_extensiones()
    try:
        servicios.levantar()
        yield filas
    finally:
        servicios.bajar()
        config.RESULTADOS.unlink(missing_ok=True)
        parche.undo()


def test_la_medicion_completa_calza_y_se_puede_reportar(entorno, capsys):
    cli.medir_todo()      # se detiene sola si alguna columna responde distinto
    cli.escribir_reporte()
    celdas = {(c["columna"], c["lote"]): c for c in json.loads(config.MEDICION.read_text())["celdas"]}
    assert len(celdas) == 8
    assert celdas["iceberg", 1]["antes"]["datos"] == INSERTS
    assert celdas["ducklake", 1]["antes"]["archivos"] == 0
    assert celdas["ducklake", 1]["antes"]["filas_en_catalogo"] == INSERTS
    assert celdas["ducklake", 12]["antes"]["datos"] == INSERTS          # 12 filas pasan el umbral de 10
    assert celdas["ducklake_1000", 12]["antes"]["filas_en_catalogo"] == INSERTS * 12
    assert celdas["ducklake_0", 1]["antes"]["datos"] == INSERTS
    assert all(c["despues"]["datos"] == 1 and c["despues"]["filas_en_catalogo"] == 0 for c in celdas.values())
    assert len(tomllib.loads(config.TABLAS.read_text())["tabla"]) == 4
    assert "Resumen" in capsys.readouterr().out


def test_el_barrido_de_iceberg_borra_solo_lo_que_nadie_usa(entorno):
    columna, s3, corrida = formatos.Iceberg(), almacen.cliente(), "barrido"
    columna.crear(corrida, datos.COLUMNAS)
    medir._insertar(columna, corrida, entorno, 2, 3)
    antes = almacen.listar(s3, columna.prefijo(corrida))
    s3.put_object(Bucket=config.BUCKET, Key=columna.prefijo(corrida) + "vistas/data/huerfano.parquet", Body=b"x")
    with formatos.cerrando(columna.conectar(corrida)) as con:
        columna._barrer(con, s3, corrida)
        assert con.execute(f"SELECT count(*) FROM {columna.nombre_tabla(corrida)}").fetchone() == (6,)
    assert almacen.listar(s3, columna.prefijo(corrida)).keys() == antes.keys()


def test_despues_de_compactar_no_se_borra_nada_que_la_tabla_nombre(entorno):
    columna, s3, corrida = formatos.Iceberg(), almacen.cliente(), "compactada"
    columna.crear(corrida, datos.COLUMNAS)
    medir._insertar(columna, corrida, entorno, 2, 4)
    columna.mantener(s3, corrida)
    with formatos.cerrando(columna.conectar(corrida)) as con:
        assert con.execute(f"SELECT count(*) FROM {columna.nombre_tabla(corrida)}").fetchone() == (8,)
        assert columna.en_uso(con, corrida) <= almacen.listar(s3, columna.prefijo(corrida)).keys()


def test_vivo_cuenta_los_archivos_de_los_dos_formatos(entorno, capsys, monkeypatch):
    # Reusa los servicios de las pruebas: no los levanta ni los baja.
    monkeypatch.setattr(cli, "MINUTOS", 4)
    monkeypatch.setattr(cli, "CADA", 2)
    monkeypatch.setattr(cli, "levantar", lambda paso="": None)
    monkeypatch.setattr(cli.servicios, "bajar", lambda: None)
    monkeypatch.setattr(cli.datos, "descargar", lambda: None)
    monkeypatch.setattr(cli.datos, "preparar", lambda *a: None)
    cli.lado_a_lado()
    lineas = capsys.readouterr().out.splitlines()
    assert any(l.split() == ["4", "17", "archivos", "0", "archivos"] for l in lineas)
    assert lineas[-1].split() == ["filas", "4", "4"]
