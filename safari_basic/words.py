"""Words that this BASIC has beside those of the engine: TRON, TROFF, TAN, and ``'``."""

from __future__ import annotations

import math
import random
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

from safari_basic.engine.language import Statement, SyntaxProblem
from safari_basic.engine.modern import MODERN_WORDS, ModernParser, Reader
from safari_basic.engine.numbers import BasicError, trim
from safari_basic.engine.statements import STATEMENT_READERS
from safari_basic.engine.values import FUNCTIONS, as_number

if TYPE_CHECKING:
    from collections.abc import Callable

    from safari_basic.engine.machine import Machine

__all__ = ["HostParser", "dice"]

dice = random.Random()  # nosec - for games
_WAYS = {"R": 4, "W": 8, "A": 9}  # the letters for OPEN, and the Atari's numbers


def _rnd(value: Any) -> Decimal:
    """A number from 0 up to 1. A negative value starts the same row of numbers again."""
    if as_number(value) < 0:
        dice.seed(int(value))
    return trim(Decimal(int(dice.random() * 65536)) / 65536)


def _open(p: ModernParser) -> list[Statement]:
    """``OPEN #1,8,0,"D:X"`` as on the Atari, or ``OPEN #1,"x.txt","w"``."""
    start = p.at
    try:
        made = STATEMENT_READERS["OPEN"](p)
        assert not isinstance(made, Statement)
        return [Statement("OPEN", made, 1.5)]
    except SyntaxProblem:
        p.at = start
        p.pending.clear()
    number = p.channel()
    if number is None:
        raise p.fail()
    p.need(",")
    name = p.string()
    p.need(",")
    way = p.string()

    def act(m: Machine) -> None:
        mode = _WAYS.get(way(m).upper())
        if mode is None:
            raise BasicError(3, 'The mode is "r", "w" or "a"')
        m.open(int(number(m)), mode, 0, name(m))

    return [Statement("OPEN", act, 1.5)]


def _trace(on: bool) -> Reader:
    def read(p: ModernParser) -> list[Statement]:
        variables = on and p.take("VARS")

        def act(m: Machine) -> None:
            if follow := getattr(m, "follow", None):
                follow(on, variables)

        return [Statement("TRON" if on else "TROFF", act, 0.1)]

    return read


class HostParser(ModernParser):
    words: ClassVar[dict[str, Reader]] = {
        **MODERN_WORDS,
        "OPEN": _open,
        "TRON": _trace(True),
        "TROFF": _trace(False),
    }
    functions: ClassVar[dict[str, tuple[int, int, Callable[..., Any]]]] = {
        **FUNCTIONS,
        "RND": (1, 1, _rnd),
    }

    def _one_statement(self) -> list[Statement]:
        if self.take("'"):
            self.at = len(self.text)
            return [Statement("REM", lambda m: None, 0.1)]
        return super()._one_statement()

    def _with_brackets(self, name: str, start: int) -> Callable[[Machine], Any]:
        if name != "TAN":
            return super()._with_brackets(name, start)
        self.need("(")
        value = self.number()
        self.need(")")

        def tangent(m: Machine) -> Decimal:
            return trim(Decimal(f"{math.tan(float(value(m)) * m.angle):.9e}"))

        return tangent
