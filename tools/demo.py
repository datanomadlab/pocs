#!/usr/bin/env python3
"""Graba la demo de un experimento como GIF de terminal, con la salida real de sus comandos.

Uso, desde la raíz del repo: `make demo-gif EXP=01-lakehouse-de-bolsillo`, o `make imagenes EXP=...`
para grabar la demo y después dibujar tablas y diagrama con la medición que quedó.

Lee docs/demo.toml, corre de verdad cada comando del guion dentro de la carpeta del experimento
y escribe docs/demo.gif. Nada de la salida se escribe a mano: las líneas y su orden son las que
imprimió el comando. Lo único que se edita es el tiempo: las esperas largas (una descarga, por
ejemplo) se acortan, y cuando eso pasa el GIF agrega un comentario con la duración real.
Las fuentes y los colores vienen del repo del sitio, igual que tools/diagrama.py.

Para que la demo se explique sola, el guion acepta además, todo opcional:
- un paso con `tarjeta` (título) y `texto` en vez de `comando`: una pantalla de la marca con un
  título grande y una o dos frases, que limpia la terminal;
- `nota` en un paso con comando: una franja al pie que dice qué mirar mientras corre;
- `resalta`, una lista de expresiones regulares: lo que calce se pinta en ámbar.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from diagrama import cargar_marca

ANCHO = 940
ALTO = 720
MARGEN = 28
BARRA = 44
TAM_FUENTE = 15
ALTO_LINEA = 22
TAM_TARJETA = 40
ALTO_LINEA_TARJETA = 50
TAM_TEXTO = 20
ALTO_LINEA_TEXTO = 28

MS_POR_TECLA = 55
ESPERA_MAX_S = 1.0       # una espera real más larga que esto se acorta a este valor
ENTRE_LINEAS_MIN_S = 0.08  # lo que se imprime de golpe aparece línea a línea para que se lea
ACORTADO_AVISO_S = 3.0   # si el GIF acorta más que esto, se agrega el comentario con la duración real
FINAL_S = 8.0

ETIQUETAS = ("medido", "estimado", "simulado", "modelo")


@dataclass(frozen=True)
class Cuadro:
    """Lo que se ve en un cuadro: la terminal, o una tarjeta que la tapa."""
    pantalla: tuple[str, ...] = ()
    nota: str = ""
    tarjeta: str = ""
    texto: str = ""


@dataclass(frozen=True)
class Linea:
    t: float
    texto: str


def grabar(comando: str, carpeta: Path) -> tuple[list[Linea], float]:
    """Corre el comando y devuelve cada línea de salida con el segundo en que apareció."""
    entorno = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    entorno |= {"PYTHONUNBUFFERED": "1", "NO_COLOR": "1", "TERM": "dumb"}
    inicio = time.monotonic()
    proc = subprocess.Popen(["bash", "-c", comando], cwd=carpeta, env=entorno, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lineas = [Linea(time.monotonic() - inicio, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", l.rstrip()))
              for l in proc.stdout]
    if proc.wait() != 0:
        sys.exit(f"'{comando}' terminó con error; no se graba una demo que falla:\n"
                 + "\n".join(l.texto for l in lineas[-15:]))
    personales = [l.texto for l in lineas if es_personal(l.texto)]
    if personales:
        sys.exit(f"'{comando}' imprime rutas de este equipo; la demo es pública y no se graba:\n"
                 + "\n".join(personales[:5]))
    return lineas, time.monotonic() - inicio


def es_personal(texto: str) -> bool:
    """Una línea con la carpeta personal o el usuario de este equipo no puede salir en la demo."""
    casa = str(Path.home())
    usuario = os.environ.get("USER", "")
    return casa in texto or (len(usuario) > 2 and f"/{usuario}/" in texto)


def segundos(s: float) -> str:
    return f"{s:.0f} s" if s >= 10 else f"{s:.1f} s".replace(".", ",")


def linea_de_tiempo(pasos: list[dict], carpeta: Path) -> list[tuple[float, Cuadro]]:
    """Lista de (duración del cuadro, lo que se ve)."""
    cuadros: list[tuple[float, Cuadro]] = []
    pantalla: list[str] = []
    nota = ""

    def mostrar(duracion: float) -> None:
        cuadros.append((duracion, Cuadro(tuple(pantalla), nota)))

    def alargar(segundos_extra: float) -> None:
        cuadros[-1] = (cuadros[-1][0] + segundos_extra, cuadros[-1][1])

    for paso in pasos:
        if "tarjeta" in paso:
            cuadros.append((paso.get("pausa", 4.0), Cuadro(tarjeta=paso["tarjeta"], texto=paso.get("texto", ""))))
            pantalla = []
            continue
        comando = paso["comando"]
        nota = paso.get("nota", "")
        print(f"Grabando: {comando}")
        salida, real = grabar(comando, carpeta)
        pantalla.append("$ ")
        for i in range(0, len(comando), 2):
            pantalla[-1] = "$ " + comando[: i + 2]
            mostrar(2 * MS_POR_TECLA / 1000)
        mostrar(0.4)
        anterior, mostrado = 0.0, 0.0
        for linea in salida:
            espera = max(min(linea.t - anterior, ESPERA_MAX_S), ENTRE_LINEAS_MIN_S)
            alargar(espera)
            mostrado += espera
            anterior = linea.t
            pantalla.append(linea.texto)
            mostrar(0)
        if real - mostrado > ACORTADO_AVISO_S:
            pantalla.append(f"# tardó {segundos(real)}; el video acorta las esperas")
            mostrar(0)
        alargar(paso.get("pausa", 2.0))
        pantalla.append("")
    alargar(FINAL_S)
    return [c for c in cuadros if c[0] > 0]


def tramos(texto: str, m, tenues: list[re.Pattern], resaltas: list[re.Pattern] = ()) -> list[tuple[str, str]]:
    """Parte una línea en (texto, color)."""
    if texto.startswith("$ "):
        return [("$ ", m.MINT), (texto[2:], m.PAPER)]
    if texto.startswith("# ") or any(p.search(texto) for p in tenues):
        return [(texto, m.DARK_MUTED)]
    paso = re.match(r"^\d+/\d+ ", texto)
    if paso:
        return [(paso.group(), m.AMBER), (texto[paso.end():], m.PAPER)]
    colores = {"medido": m.MINT, "estimado": m.AMBER, "simulado": m.DARK_MUTED, "modelo": m.DARK_MUTED}
    etiqueta = re.search(rf"\b({'|'.join(ETIQUETAS)})$", texto)
    if etiqueta:
        return [*_resaltar(texto[: etiqueta.start()], m, resaltas),
                (etiqueta.group(), colores[etiqueta.group()])]
    return _resaltar(texto, m, resaltas)


def _resaltar(texto: str, m, resaltas) -> list[tuple[str, str]]:
    """Pinta en ámbar lo que calza con alguna expresión de `resalta`; el resto queda en papel."""
    marcas = sorted((x.start(), x.end()) for p in resaltas for x in p.finditer(texto) if x.end() > x.start())
    partes, desde = [], 0
    for ini, fin in marcas:
        if ini < desde:
            continue
        partes += [(texto[desde:ini], m.PAPER), (texto[ini:fin], m.AMBER)]
        desde = fin
    partes.append((texto[desde:], m.PAPER))
    return [(s, c) for s, c in partes if s]


def envolver(texto: str, medir, ancho: float) -> list[str]:
    """Corta el texto en líneas que caben en `ancho`; respeta los saltos de línea del guion."""
    lineas: list[str] = []
    for parrafo in texto.split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = f"{actual} {palabra}".strip()
            if actual and medir(prueba) > ancho:
                lineas.append(actual)
                actual = palabra
            else:
                actual = prueba
        lineas.append(actual)
    return lineas


def _ttf(m, destino: Path, nombre: str) -> Path:
    """PIL no lee woff2: cada fuente de la marca se convierte a TTF una vez."""
    from fontTools.ttLib import TTFont
    ttf = destino / f"{nombre}.ttf"
    if not ttf.exists():
        f = TTFont(m.FONTS / f"{nombre}.woff2")
        f.flavor = None
        f.save(ttf)
    return ttf


def fuentes(m, destino: Path) -> dict:
    from PIL import ImageFont
    titulo = ImageFont.truetype(str(_ttf(m, destino, "archivo-var")), TAM_TARJETA)
    try:
        titulo.set_variation_by_axes([800] + [100] * (len(titulo.get_variation_axes()) - 1))
    except (OSError, AttributeError):  # sin soporte de fuentes variables queda en su peso por defecto
        pass
    return {"mono": ImageFont.truetype(str(_ttf(m, destino, "ibm-plex-mono-500")), TAM_FUENTE),
            "titulo": titulo,
            "texto": ImageFont.truetype(str(_ttf(m, destino, "ibm-plex-sans-var")), TAM_TEXTO)}


def dibujar(cuadro: Cuadro, titulo: str, m, f: dict, tenues, resaltas=()) -> "Image.Image":
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (ANCHO, ALTO), m.INK)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, ANCHO, BARRA], fill=m.DEEP)
    for i, color in enumerate((m.AMBER, m.MINT, m.DARK_MUTED)):
        x = MARGEN + i * 22
        d.ellipse([x - 6, BARRA / 2 - 6, x + 6, BARRA / 2 + 6], fill=color)
    d.text((ANCHO / 2, BARRA / 2), titulo, font=f["mono"], fill=m.DARK_MUTED, anchor="mm")
    if cuadro.tarjeta:
        return _tarjeta(img, d, cuadro, m, f)
    abajo = ALTO - MARGEN
    if cuadro.nota:
        lineas = envolver(cuadro.nota, lambda s: d.textlength(s, font=f["texto"]), ANCHO - 4 * MARGEN)
        alto_nota = len(lineas) * ALTO_LINEA_TEXTO + 2 * MARGEN // 2 + 8
        abajo = ALTO - alto_nota - 8
        d.rectangle([0, ALTO - alto_nota, ANCHO, ALTO], fill=m.DEEP)
        d.rectangle([0, ALTO - alto_nota, 6, ALTO], fill=m.AMBER)
        for n, linea in enumerate(lineas):
            d.text((2 * MARGEN, ALTO - alto_nota + MARGEN // 2 + 4 + n * ALTO_LINEA_TEXTO), linea,
                   font=f["texto"], fill=m.PAPER)
    filas = (abajo - BARRA - MARGEN) // ALTO_LINEA
    for n, texto in enumerate(cuadro.pantalla[-filas:] if filas > 0 else []):
        x, y = MARGEN, BARRA + MARGEN + n * ALTO_LINEA
        for parte, color in tramos(texto, m, tenues, resaltas):
            d.text((x, y), parte, font=f["mono"], fill=color)
            x += d.textlength(parte, font=f["mono"])
    return img


def _tarjeta(img, d, cuadro: Cuadro, m, f: dict):
    x = 3 * MARGEN
    ancho = ANCHO - 2 * x
    titulo = envolver(cuadro.tarjeta, lambda s: d.textlength(s, font=f["titulo"]), ancho)
    texto = envolver(cuadro.texto, lambda s: d.textlength(s, font=f["texto"]), ancho) if cuadro.texto else []
    alto = len(titulo) * ALTO_LINEA_TARJETA + (24 + len(texto) * ALTO_LINEA_TEXTO if texto else 0)
    y = BARRA + (ALTO - BARRA - alto) // 2
    d.rectangle([x - 2 * MARGEN, y + 6, x - 2 * MARGEN + 6, y + alto - 6], fill=m.AMBER)
    for linea in titulo:
        d.text((x, y), linea, font=f["titulo"], fill=m.PAPER)
        y += ALTO_LINEA_TARJETA
    y += 24
    for linea in texto:
        d.text((x, y), linea, font=f["texto"], fill=m.DARK_MUTED)
        y += ALTO_LINEA_TEXTO
    return img


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    carpeta = Path(sys.argv[1]).resolve()
    guion_ruta = carpeta / "docs" / "demo.toml"
    if not guion_ruta.exists():
        sys.exit(f"No existe {guion_ruta}")
    with guion_ruta.open("rb") as f:
        guion = tomllib.load(f)
    m = cargar_marca()
    for comando in guion.get("preparar", []):
        print(f"Preparando (no sale en el GIF): {comando}")
        grabar(comando, carpeta)
    cuadros = linea_de_tiempo(guion["paso"], carpeta)

    from PIL import Image
    cache = Path(__file__).resolve().parent / ".cache"
    cache.mkdir(exist_ok=True)
    f = fuentes(m, cache)
    tenues = [re.compile(p) for p in guion.get("tenue", [])]
    resaltas = [re.compile(p) for p in guion.get("resalta", [])]
    imagenes = [dibujar(c, guion["titulo"], m, f, tenues, resaltas) for _, c in cuadros]
    # La paleta sale de un cuadro de cada tipo (terminal, nota y tarjeta) para que ninguno pierda color.
    muestra = [imagenes[-1], *[imagenes[i] for i, (_, c) in enumerate(cuadros) if c.tarjeta][:1],
               *[imagenes[i] for i, (_, c) in enumerate(cuadros) if c.nota][:1]]
    mosaico = Image.new("RGB", (ANCHO, ALTO * len(muestra)))
    for i, img in enumerate(muestra):
        mosaico.paste(img, (0, ALTO * i))
    paleta = mosaico.quantize(colors=96, method=Image.Quantize.MEDIANCUT)
    gif = [i.quantize(palette=paleta, dither=Image.Dither.NONE) for i in imagenes]
    destino = carpeta / "docs" / "demo.gif"
    gif[0].save(destino, save_all=True, append_images=gif[1:], loop=0,
                duration=[round(s * 1000) for s, _ in cuadros])
    total = sum(s for s, _ in cuadros)
    print(f"Escribí {destino.relative_to(carpeta.parent)}: {len(gif)} cuadros, {total:.0f} s, "
          f"{destino.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
