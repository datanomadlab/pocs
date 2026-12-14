"""La línea de tiempo de la demo: tarjetas, notas y resaltado. No dibuja: no necesita la marca."""
from types import SimpleNamespace

import demo

M = SimpleNamespace(MINT="m", PAPER="p", AMBER="a", DARK_MUTED="d")


def test_tarjeta_limpia_la_terminal_y_dura_su_pausa(tmp_path):
    pasos = [{"comando": "echo uno", "pausa": 1},
             {"tarjeta": "La trampa", "texto": "ventas netas o brutas", "pausa": 3},
             {"comando": "echo dos", "nota": "mira el SQL"}]
    cuadros = demo.linea_de_tiempo(pasos, tmp_path)
    tarjetas = [(s, c) for s, c in cuadros if c.tarjeta]
    assert tarjetas == [(3, demo.Cuadro(tarjeta="La trampa", texto="ventas netas o brutas"))]
    despues = [c for _, c in cuadros[cuadros.index(tarjetas[0]) + 1:]]
    assert all("uno" not in " ".join(c.pantalla) for c in despues)
    assert all(c.nota == "mira el SQL" for c in despues)
    assert "dos" in despues[-1].pantalla


def test_el_guion_viejo_se_graba_igual(tmp_path):
    cuadros = demo.linea_de_tiempo([{"comando": "echo hola"}], tmp_path)
    assert all(not c.tarjeta and not c.nota for _, c in cuadros)
    assert "hola" in cuadros[-1][1].pantalla


def test_resalta_pinta_en_ambar_solo_lo_que_calza():
    import re
    partes = demo.tramos("  SQL directo   INVENTADA", M, [], [re.compile("INVENTADA")])
    assert partes == [("  SQL directo   ", "p"), ("INVENTADA", "a")]


def test_envolver_respeta_el_ancho_y_los_saltos():
    lineas = demo.envolver("una dos tres\ncuatro", len, 8)
    assert lineas == ["una dos", "tres", "cuatro"]


def test_una_ruta_personal_no_se_graba(tmp_path):
    import pytest
    with pytest.raises(SystemExit):
        demo.grabar("echo $HOME/algo", tmp_path)
