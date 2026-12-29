# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""Atari numbers: five pairs of decimal digits, and whatever does not fit is dropped.

So 0.1 is exactly 0.1, a third is 0.3333333333, and nothing is ever rounded up.
"""

from __future__ import annotations

import re
from decimal import ROUND_DOWN, Context, Decimal
from typing import ClassVar

__all__ = [
    "ONE",
    "ZERO",
    "BasicError",
    "MixedTypes",
    "read_number",
    "show_number",
    "to_int",
    "trim",
]

ZERO, ONE = Decimal(0), Decimal(1)
HALF = Decimal("0.5")
# Enough digits that only trim() decides what is lost.
MATH = Context(prec=40, rounding=ROUND_DOWN, Emax=99999, Emin=-99999, traps=[])
_NUMBER = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?")


class BasicError(Exception):
    """An error with its Atari number."""

    MEANINGS: ClassVar[dict[int, str]] = {
        2: "Out of memory",
        3: "Value not allowed",
        5: "String part out of range",
        6: "Out of data",
        8: "Not a number",
        9: "DIM missing or index too large",
        11: "Number too large, or division by zero",
        12: "No such line",
        13: "NEXT without FOR",
        16: "RETURN without GOSUB",
        17: "Syntax error",
        18: "Not a number",
        128: "Stopped",
        129: "Channel is open already",
        130: "No such device",
        133: "Channel is not open",
        135: "Channel is for reading only",
        131: "Channel is for writing only",
        136: "End of file",
        138: "Device does not answer",
        141: "Outside the screen",
        144: "Not allowed here",
        165: "Not a file name",
        170: "No such file",
    }

    def __init__(self, number: int, detail: str = "") -> None:
        self.number = number
        self.detail = detail or self.MEANINGS.get(number, "")
        super().__init__(f"ERROR {number}: {self.detail}")


class MixedTypes(BasicError):
    """A number where a string belongs, and the like."""

    def __init__(self, detail: str) -> None:
        super().__init__(3, detail)


def trim(value: Decimal) -> Decimal:
    """Drop what an Atari number cannot hold."""
    if not value:
        return ZERO
    if not value.is_finite():
        raise BasicError(11)
    pair = value.adjusted() // 2
    if pair > 48:
        raise BasicError(11)
    if pair < -49:
        return ZERO
    last = 2 * (pair - 4)
    if value.as_tuple().exponent >= last:  # type: ignore[operator]
        return value
    return value.quantize(Decimal((0, (1,), last)), context=MATH)


def to_int(value: Decimal) -> int:
    """The nearest whole number, halves up, as used for lines and addresses."""
    if value < 0:
        raise BasicError(3)
    whole = int(value + HALF)
    if whole > 65535:
        raise BasicError(3)
    return whole


def show_number(value: Decimal) -> str:
    """How PRINT and STR$ write a number."""
    if not value:
        return "0"
    size = value.adjusted()
    value = value.normalize(MATH)
    if -2 <= size <= 9:
        return format(value, "f")
    sign = "-" if value < 0 else ""
    digits = "".join(map(str, value.as_tuple().digits))
    if len(digits) == 1 and size % 2:
        digits += "0"  # a pair of digits is always shown whole: 1.0E-03
    point = "." if len(digits) > 1 else ""
    way = "-" if size < 0 else "+"
    return f"{sign}{digits[0]}{point}{digits[1:]}E{way}{abs(size):02}"


def read_number(text: str, start: int = 0) -> tuple[Decimal, int] | None:
    """An unsigned number at this place, and where it ends."""
    match = _NUMBER.match(text, start)
    if match is None:
        return None
    return trim(Decimal(match[0])), match.end()
