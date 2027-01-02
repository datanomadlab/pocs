# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1"]
# ///
"""Le pasa a NuExtract3 la foto de 10 recibos y cuenta cuántos campos saca bien.

    uv run prueba.py elegir     # baja CORD v2 (234 MB) y deja las 10 fotos en data/
    uv run prueba.py medir      # le hace las preguntas que falten a Ollama
    uv run prueba.py resumen    # compara respuestas.json con recibos.json

Necesita Ollama corriendo, con `ollama pull numind/nuextract3:Q4_K_M`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DATA = AQUI / "data"
CORD = DATA / "cord-test.parquet"
RECIBOS, RESPUESTAS = AQUI / "recibos.json", AQUI / "respuestas.json"
VERSION_CORD = "7f0115a4b758a71d6473b8d085751692da2fef98"
URL_CORD = (f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{VERSION_CORD}"
            "/data/test-00000-of-00001-9c204eb3f4e11791.parquet")
HUELLA_CORD = "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"
OLLAMA = "http://localhost:11434/api/chat"
MODELO = "numind/nuextract3:Q4_K_M"
CUANTOS = 10
MONTOS = ("total", "subtotal", "impuesto", "pagado", "vuelto")
LISTAS = ("nombres", "precios")
PLANTILLA = {"total": "number", "subtotal": "number", "tax": "number", "cash_paid": "number", "change": "number",
             "items": [{"name": "verbatim-string", "price": "number"}]}
MONEDA = "Amounts are whole Indonesian rupiah, without decimals: 45.500 and 45,500 both mean 45500."
VUELTAS = {"con-instruccion": (MONEDA, 1), "con-instruccion-2": (MONEDA, 2), "sin-instruccion": ("", 1)}


def leer(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def guardar(ruta: Path, datos: dict) -> None:
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def sirve(anotacion: dict) -> bool:
    """La regla fija: total, dos ítems con nombre y precio, y otros dos campos de la lista."""
    datos = anotacion["gt_parse"]
    menu, sub, total = datos.get("menu"), datos.get("sub_total") or {}, datos.get("total") or {}
    if not isinstance(menu, list) or not isinstance(sub, dict) or not isinstance(total, dict):
        return False
    completos = [i for i in menu if isinstance(i, dict) and i.get("nm") and i.get("price")]
    otros = [sub.get("subtotal_price"), sub.get("tax_price"), total.get("cashprice"), total.get("changeprice")]
    return bool(total.get("total_price")) and len(completos) >= 2 and sum(map(bool, otros)) >= 2


def elegir() -> None:
    import duckdb
    DATA.mkdir(exist_ok=True)
    if not CORD.exists():
        urllib.request.urlretrieve(URL_CORD, CORD)
    if hashlib.sha256(CORD.read_bytes()).hexdigest() != HUELLA_CORD:
        raise SystemExit("el archivo de CORD no es el esperado: bórralo y vuelve a correr")
    filas = duckdb.sql(f"select file_row_number, image.bytes, ground_truth from read_parquet('{CORD}', file_row_number=true) "
                       "order by 1").fetchall()
    for n, foto, anotacion in [f for f in filas if sirve(json.loads(f[2]))][:CUANTOS]:
        (DATA / f"{n:03}.png").write_bytes(foto)
        print(n, json.dumps(json.loads(anotacion)["gt_parse"], ensure_ascii=False))


def preguntar(foto: Path, instruccion: str, semilla: int) -> dict:
    mensajes = [{"role": "template", "content": json.dumps(PLANTILLA, indent=4)}]
    if instruccion:
        mensajes = [*mensajes, {"role": "instructions", "content": instruccion}]
    mensajes = [*mensajes, {"role": "user", "content": "", "images": [base64.b64encode(foto.read_bytes()).decode()]}]
    cuerpo = {"model": MODELO, "messages": mensajes, "think": False, "stream": False,
              "options": {"temperature": 0.2, "seed": semilla, "num_ctx": 16384, "num_predict": 2048}}
    pedido = urllib.request.Request(OLLAMA, json.dumps(cuerpo).encode(), {"Content-Type": "application/json"})
    inicio = time.perf_counter()
    with urllib.request.urlopen(pedido, timeout=300) as r:
        d = json.load(r)
    return {"texto": d["message"]["content"], "segundos": round(time.perf_counter() - inicio, 1), "termino": d["done_reason"]}


def medir() -> None:
    hechas = leer(RESPUESTAS)
    for vuelta, (instruccion, semilla) in VUELTAS.items():
        for foto in sorted(DATA.glob("[0-9]*.png")):
            if foto.stem in hechas.get(vuelta, {}):
                continue
            r = preguntar(foto, instruccion, semilla)
            hechas = hechas | {vuelta: hechas.get(vuelta, {}) | {foto.stem: r}}
            guardar(RESPUESTAS, hechas)
            print(vuelta, foto.stem, r["segundos"], "s", flush=True)


def campos(texto: str) -> dict | None:
    """La respuesta con los nombres de la cuenta. None si no es JSON."""
    try:
        d = json.loads(re.sub(r"^```(?:json)?|```$", "", texto.strip()))
    except json.JSONDecodeError:
        return None
    items = d.get("items") or []
    return {"total": d.get("total"), "subtotal": d.get("subtotal"), "impuesto": d.get("tax"), "pagado": d.get("cash_paid"),
            "vuelto": d.get("change"), "nombres": [i.get("name") for i in items], "precios": [i.get("price") for i in items]}


def plano(nombre: str | None) -> str:
    return re.sub(r"[\W_]+", "", nombre or "").lower()


def clase(campo: str, esperado, dado) -> str:
    vacio = dado is None or dado == []
    if esperado is None:
        return "bien vacío" if vacio else "inventado"
    if vacio:
        return "omitido"
    igual = [plano(x) for x in esperado] == [plano(x) for x in dado] if campo == "nombres" else esperado == dado
    return "correcto" if igual else "mal leído"


def resumen() -> None:
    recibos = leer(RECIBOS)["recibos"]
    for vuelta, respuestas in leer(RESPUESTAS).items():
        cuenta, por_campo, totales = Counter(), Counter(), 0
        print(f"\n== {vuelta}")
        for n, esperado in recibos.items():
            dado = campos(respuestas[n]["texto"]) or {}
            for campo in MONTOS + LISTAS:
                if campo in esperado.get("fuera", []):
                    continue
                que = clase(campo, esperado[campo], dado.get(campo))
                cuenta[que] += 1
                por_campo[(campo, que)] += 1
                totales += campo == "total" and que == "correcto"
                if que not in ("correcto", "bien vacío"):
                    print(f"  {n} {campo}: {que}. Esperado {esperado[campo]}, dio {dado.get(campo)}")
        presentes = cuenta["correcto"] + cuenta["omitido"] + cuenta["mal leído"]
        tiempos = sorted(r["segundos"] for r in respuestas.values())
        print(f"  {cuenta['correcto']} de {presentes} campos presentes bien ({cuenta['correcto'] / presentes:.0%}); "
              f"{totales} de {len(recibos)} totales; {cuenta['inventado']} inventados de {cuenta['inventado'] + cuenta['bien vacío']} ausentes")
        print("  por campo:", {c: f"{por_campo[(c, 'correcto')]} de {sum(por_campo[(c, q)] for q in ('correcto', 'omitido', 'mal leído'))}"
                               for c in MONTOS + LISTAS})
        print(f"  segundos por recibo: mediana {tiempos[len(tiempos) // 2]}, máximo {tiempos[-1]}")


if __name__ == "__main__":
    pasos = {"elegir": elegir, "medir": medir, "resumen": resumen}
    if len(sys.argv) != 2 or sys.argv[1] not in pasos:
        raise SystemExit(__doc__)
    pasos[sys.argv[1]]()
