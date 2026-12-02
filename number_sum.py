"""Modulo de suma: encuentra los numeros de un texto reconocido y los totaliza.

Entiende los dos formatos habituales:
  ES  1.234,56   (punto de miles, coma decimal)
  US  1,234.56   (coma de miles, punto decimal)
y puede deducir cual se esta usando a partir del propio texto.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

FORMAT_ES = "es"
FORMAT_US = "us"
FORMAT_AUTO = "auto"

# Fragmentos que nunca se consideran importes.
_EXCLUDED = re.compile(
    r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"  # fechas 14/08/2026, 14-08-26, 14.08.2026
    r"|\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b"      # fechas 2026-08-14
    r"|\b\d{1,2}:\d{2}(?::\d{2})?\b"         # horas 12:40, 12:40:15
    r"|\b\d+(?:-\d+)+\b"                     # codigos 2026-0814, 593-99-123
)

# Numeros aislados (no pegados a letras ni a otros separadores). Se descartan los
# que empiezan por cero seguido de digito (RUC, telefonos, codigos), pero no "0,50".
_NUMBER = {
    FORMAT_ES: re.compile(
        r"(?<![\w.,])-?(?!0\d)(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)(?![\w.,]\d)"
    ),
    FORMAT_US: re.compile(
        r"(?<![\w.,])-?(?!0\d)(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w.,]\d)"
    ),
}

# Error tipico del OCR: "o"/"O" en lugar de "0" en los decimales (1.522,oo) o al inicio (o,50).
_OCR_LETTER_O = re.compile(
    r"(?<=\d[.,])[oO]{1,2}(?!\w)|(?<=\d)[oO]{1,2}(?!\w)|(?<!\w)[oO](?=[.,]\d)"
)

# Pistas para deducir el formato.
_ES_HINTS = re.compile(r"\d,\d{1,2}(?!\d)|\d{1,3}(?:\.\d{3}){2,}(?!\d)")
_US_HINTS = re.compile(r"\d\.\d{1,2}(?!\d)|\d{1,3}(?:,\d{3}){2,}(?!\d)")


@dataclass
class FoundNumber:
    text: str      # tal como aparece en el texto
    value: Decimal
    line: int      # numero de linea (desde 1)

    @property
    def decimals(self) -> int:
        exponent = self.value.as_tuple().exponent
        return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def detect_format(text: str) -> str:
    """Deduce ES o US segun las pistas del texto. En empate gana ES."""
    es = len(_ES_HINTS.findall(text))
    us = len(_US_HINTS.findall(text))
    return FORMAT_US if us > es else FORMAT_ES


def parse_number(token: str, fmt: str) -> Decimal | None:
    if fmt == FORMAT_ES:
        normalized = token.replace(".", "").replace(",", ".")
    else:
        normalized = token.replace(",", "")
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def extract_numbers(text: str, fmt: str = FORMAT_AUTO) -> tuple[str, list[FoundNumber]]:
    """Devuelve (formato usado, numeros encontrados en orden de aparicion)."""
    if fmt == FORMAT_AUTO:
        fmt = detect_format(text)
    pattern = _NUMBER[fmt]

    found: list[FoundNumber] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = _OCR_LETTER_O.sub(lambda m: "0" * len(m.group()), line)
        excluded = [m.span() for m in _EXCLUDED.finditer(line)]
        for match in pattern.finditer(line):
            start, end = match.span()
            if any(s <= start < e or s < end <= e for s, e in excluded):
                continue
            value = parse_number(match.group(), fmt)
            if value is not None:
                found.append(FoundNumber(match.group(), value, line_no))
    return fmt, found


def format_number(value: Decimal, fmt: str, decimals: int | None = None) -> str:
    """Formatea con separador de miles en el formato indicado."""
    if decimals is None:
        exponent = value.as_tuple().exponent
        decimals = -exponent if isinstance(exponent, int) and exponent < 0 else 0
    decimals = max(0, min(decimals, 6))
    us_style = f"{value:,.{decimals}f}"
    if fmt == FORMAT_US:
        return us_style
    return us_style.replace(",", "\0").replace(".", ",").replace("\0", ".")


def total(numbers: list[FoundNumber]) -> Decimal:
    return sum((n.value for n in numbers), Decimal(0))
