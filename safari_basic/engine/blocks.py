# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""How the lines of a modern program belong together: functions, loops, IF blocks, ASM.

``outline`` looks at the lines before they are read, because reading one line needs the names
of functions in others. ``resolve`` runs over the finished statements and tells each where to
jump. Mistakes, such as a WHILE without a WEND, are found here, before the program starts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from safari_basic.engine.language import Statement

__all__ = [
    "NOTHING",
    "Function",
    "Outline",
    "Structure",
    "Trouble",
    "is_modern",
    "outline",
    "resolve",
]

_SWITCH = re.compile(r"\s*OPTION\s+MODERN\s*$", re.IGNORECASE)
_ROUTINE = re.compile(r"\s*(FUNC|PROC)\s+([A-Z][A-Z0-9_]*\$?)", re.IGNORECASE)
_ASM = re.compile(r"\s*ASM\s+([A-Z][A-Z0-9_]*)\s*$", re.IGNORECASE)
_ENDASM = re.compile(r"\s*END\s*ASM\s*$", re.IGNORECASE)


def is_modern(first: str) -> bool:
    """Whether a program that begins with this line wants the new things."""
    return _SWITCH.match(first) is not None


@dataclass(frozen=True)
class Outline:
    """What has to be known before a line can be read."""

    modern: bool = False
    routines: frozenset[str] = frozenset()
    codes: tuple[tuple[str, tuple[int, ...]], ...] = ()
    """The ASM blocks: name, and the numbers of the lines inside."""
    inside: frozenset[int] = frozenset()
    """Lines of assembler."""

    @property
    def code_names(self) -> frozenset[str]:
        return frozenset(name for name, _ in self.codes)


NOTHING = Outline()


def outline(lines: Iterable[tuple[int, str]]) -> Outline:
    """``lines`` in order: number and text."""
    routines: set[str] = set()
    codes: list[tuple[str, tuple[int, ...]]] = []
    current: list[int] | None = None
    name = ""
    for number, text in lines:
        if current is not None:
            if _ENDASM.match(text):
                codes.append((name, tuple(current)))
                current = None
            else:
                current.append(number)
        elif match := _ASM.match(text):
            name, current = match[1].upper(), []
        elif match := _ROUTINE.match(text):
            routines.add(match[2].upper())
    inside = frozenset(number for _, numbers in codes for number in numbers)
    return Outline(True, frozenset(routines), tuple(codes), inside)


@dataclass(frozen=True)
class Trouble:
    line: int
    detail: str


@dataclass(frozen=True)
class Function:
    name: str
    start: int
    parameters: tuple[str, ...]
    returns: bool


@dataclass
class _Block:
    kind: str
    at: int
    name: str = ""
    test: int = -1
    """The IF or ELSEIF that still needs to know where to go if it is false."""
    outs: list[int] = field(default_factory=list)
    """Statements that jump to the end of the block."""
    again: list[int] = field(default_factory=list)
    """CONTINUE statements."""


@dataclass
class Structure:
    functions: dict[str, Function] = field(default_factory=dict)
    tries: list[tuple[int, int]] = field(default_factory=list)
    """From TRY to CATCH."""
    trouble: list[Trouble] = field(default_factory=list)
    bodies: list[tuple[int, int, str]] = field(default_factory=list)
    """Where each function is: first statement, last, name."""

    def body(self, at: int) -> str:
        """The function that a statement is in, or ""."""
        return next((n for first, last, n in self.bodies if first <= at <= last), "")


_ENDS = {
    "ENDIF": "IF",
    "WEND": "WHILE",
    "UNTIL": "REPEAT",
    "LOOP": "DO",
    "ENDTRY": "TRY",
    "ENDFUNC": "FUNC",
    "ENDPROC": "PROC",
}
_CLOSING = {begin: end for end, begin in _ENDS.items()}
_LOOPS = ("FOR", "WHILE", "REPEAT", "DO")


def resolve(
    code: Sequence[Statement],
    owners: Sequence[int],
    first: int = 0,
    known: Mapping[str, Function] | None = None,
) -> Structure:
    """Fill in ``jump`` for all statements from ``first`` on."""
    work = _Resolver(code, owners)
    for at in range(first, len(code)):
        if code[at].block:
            work.take(at)
    work.finish()
    functions = {**(known or {}), **work.made.functions}
    for at in range(first, len(code)):
        if call := code[at].call:
            work.check_call(at, *call, functions)
    return work.made


class _Resolver:
    def __init__(self, code: Sequence[Statement], owners: Sequence[int]) -> None:
        self.code = code
        self.owners = owners
        self.open: list[_Block] = []
        self.made = Structure()

    def wrong(self, at: int, detail: str) -> None:
        self.made.trouble.append(Trouble(self.owners[at], detail))

    def take(self, at: int) -> None:
        kind = self.code[at].block
        if kind in ("FUNC", "PROC"):
            self._routine(at, kind)
        elif kind in ("IF", "WHILE", "REPEAT", "DO", "TRY", "FOR"):
            self.open.append(_Block(kind, at, self.code[at].label, at))
        elif kind in ("ELSEIF", "ELSETEST", "ELSE"):
            self._otherwise(at, kind)
        elif kind == "WHILETEST":
            if block := self._innermost(at, "WHILE"):
                block.outs.append(at)
        elif kind == "UNTILTOP":
            if block := self._innermost(at, "REPEAT"):
                self._jump(block.again, at)
                block.again.clear()
        elif kind == "CATCH":
            if block := self._innermost(at, "TRY"):
                if block.test < 0:
                    self.wrong(at, "A second CATCH in one TRY")
                block.outs.append(at)
                self.made.tries.append((block.at, at))
                block.test = -1
        elif kind in ("EXIT", "CONTINUE"):
            self._leave(at, kind)
        elif kind == "NEXT":
            self._next(at)
        else:
            self._end(at, kind)

    def _jump(self, those: Iterable[int], to: int) -> None:
        for at in those:
            self.code[at].jump = to

    def _drop_loops(self) -> None:
        """FORs without a NEXT of their own. Old programs may have them, so no complaint."""
        while self.open and self.open[-1].kind == "FOR":
            block = self.open.pop()
            for at in block.outs + block.again:
                self.wrong(at, "This FOR has no NEXT, so there is no way out")

    def _innermost(self, at: int, kind: str) -> _Block | None:
        self._drop_loops()
        if self.open and self.open[-1].kind == kind:
            return self.open[-1]
        self.wrong(at, f"{self.code[at].name} without {kind}")
        return None

    def _routine(self, at: int, kind: str) -> None:
        self._drop_loops()
        name = self.code[at].label
        if self.open:
            self.wrong(at, f"{kind} {name} is inside another block")
        if name in self.made.functions:
            self.wrong(at, f"{name} is there twice")
        made = Function(name, at + 1, self.code[at].parameters, kind == "FUNC")
        self.made.functions[name] = made
        self.open.append(_Block(kind, at, name))

    def _otherwise(self, at: int, kind: str) -> None:
        block = self._innermost(at, "IF")
        if block is None:
            return
        if kind == "ELSETEST":
            block.test = at
            return
        if block.test < 0:
            self.wrong(at, f"{self.code[at].name} after ELSE")
            return
        self.code[block.test].jump = at + 1
        block.outs.append(at)
        block.test = -1

    def _leave(self, at: int, kind: str) -> None:
        for block in reversed(self.open):
            if block.kind in ("FUNC", "PROC"):
                break
            if block.kind in _LOOPS:
                self.code[at].label = block.name if block.kind == "FOR" else ""
                (block.outs if kind == "EXIT" else block.again).append(at)
                return
        self.wrong(at, f"{kind} is not in a loop")

    def _next(self, at: int) -> None:
        name = self.code[at].label
        loops = []
        for block in reversed(self.open):
            if block.kind != "FOR":
                break
            loops.append(block)
            if name in ("", block.name):
                break
        else:
            return
        if not loops or name not in ("", loops[-1].name):
            return  # found while running, as it always was
        while self.open[-1] is not loops[-1]:
            self.open.pop()
        block = self.open.pop()
        self._jump([block.at, *block.outs], at + 1)
        self._jump(block.again, at)

    def _end(self, at: int, kind: str) -> None:
        begin = _ENDS[kind]
        block = self._innermost(at, begin)
        if block is None:
            return
        self.open.pop()
        if begin == "IF" and block.test >= 0:
            self.code[block.test].jump = at
        if begin == "TRY" and block.test >= 0:
            self.wrong(block.at, "This TRY has no CATCH")
        self._jump(block.outs, at + 1)
        self._jump(block.again, block.at)
        if begin in ("WHILE", "REPEAT", "DO"):
            self.code[at].jump = block.at
        if begin in ("FUNC", "PROC"):
            self.code[block.at].jump = at + 1
            self.made.bodies.append((block.at + 1, at, block.name))

    def finish(self) -> None:
        for block in self.open:
            if block.kind != "FOR":
                name = f" {block.name}" if block.name else ""
                self.wrong(
                    block.at, f"{block.kind}{name} has no {_CLOSING[block.kind]}"
                )
        self._drop_loops()

    def check_call(
        self,
        at: int,
        name: str,
        given: int,
        wants_value: bool,
        functions: Mapping[str, Function],
    ) -> None:
        function = functions.get(name)
        if function is None:
            self.wrong(at, f"There is no {name}")
            return
        needed = len(function.parameters)
        if needed != given:
            self.wrong(at, f"{name} takes {needed} values, not {given}")
        if wants_value and not function.returns:
            self.wrong(at, f"{name} is a PROC, which has no result")
