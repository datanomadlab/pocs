"""Cómo se escriben los números en todo lo que imprime o publica el experimento: formato español."""
from __future__ import annotations

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")


def es(texto: str) -> str:
    """Pasa un número formateado a la inglesa (1,234.5) a formato español (1.234,5)."""
    return texto.translate(str.maketrans(",.", ".,"))


def entero(n: int) -> str:
    return es(f"{n:,}")


def ms(segundos: float) -> str:
    return es(f"{segundos * 1000:,.0f}") + " ms"


def mb(b: float) -> str:
    return es(f"{b / 1e6:,.0f}") + " MB"


def usd_corto(valor: float) -> str:
    """Dólares para una imagen o un post: sin centavos salvo en montos menores a 1."""
    if valor == 0:
        return "USD 0"
    if valor < 1:
        return "USD " + es(f"{valor:.3f}".rstrip("0"))
    return "USD " + es(f"{valor:,.0f}")


def fecha_larga(iso: str) -> str:
    """2026-11-19 -> 19 de noviembre de 2026."""
    anio, mes, dia = (int(x) for x in iso.split("-"))
    return f"{dia} de {MESES[mes - 1]} de {anio}"


def decimal(valor: float, cifras: int = 1) -> str:
    return es(f"{valor:,.{cifras}f}")


def segundos(valor: float) -> str:
    """Segundos con los decimales que se alcanzan a distinguir: 0,33 s, 4,2 s, 85 s."""
    return decimal(valor, 2 if valor < 1 else 1 if valor < 10 else 0) + " s"


def mb1(b: float) -> str:
    """MB con un decimal, o KB si no llega a 0,1 MB."""
    return entero(round(b / 1e3)) + " KB" if b < 1e5 else decimal(b / 1e6, 1) + " MB"
