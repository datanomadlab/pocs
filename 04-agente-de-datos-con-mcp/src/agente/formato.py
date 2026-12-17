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


def numero(valor: float, decimales: int = 0) -> str:
    """1234567.891 -> 1.234.567,89 (con los decimales pedidos)."""
    return es(f"{valor:,.{decimales}f}")


def porcentaje(fraccion: float) -> str:
    """0.123 -> 12 %; bajo 10 %, con un decimal (0.034 -> 3,4 %)."""
    valor = fraccion * 100
    return numero(valor, 1 if 0 < valor < 10 else 0) + " %"


def usd(valor: float, decimales: int = 2) -> str:
    """Dólares con los decimales pedidos: usd(0.0042, 4) -> USD 0,0042."""
    return "USD " + numero(valor, decimales)
