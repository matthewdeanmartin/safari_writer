# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""A small 6502 assembler, for ``ASM`` blocks in a BASIC program.

It reads what the Atari Assembler Editor read, more or less: labels, ``$`` for hexadecimal,
``#`` for a value, ``;`` for comments, ``.BYTE``, ``.WORD`` and ``*=``. A label may stand on a
line of its own, with or without a colon.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from safari_basic.engine.cpu import MODES

__all__ = ["Assembled", "AssemblyError", "assemble"]

_PLAIN = {
    "BRK": 0x00, "PHP": 0x08, "CLC": 0x18, "PLP": 0x28, "SEC": 0x38, "RTI": 0x40,
    "PHA": 0x48, "CLI": 0x58, "RTS": 0x60, "PLA": 0x68, "SEI": 0x78, "DEY": 0x88,
    "TXA": 0x8A, "TYA": 0x98, "TXS": 0x9A, "TAY": 0xA8, "TAX": 0xAA, "CLV": 0xB8,
    "TSX": 0xBA, "INY": 0xC8, "DEX": 0xCA, "CLD": 0xD8, "INX": 0xE8, "NOP": 0xEA,
    "SED": 0xF8,
}  # fmt: skip
_BRANCHES = {
    "BPL": 0x10, "BMI": 0x30, "BVC": 0x50, "BVS": 0x70,
    "BCC": 0x90, "BCS": 0xB0, "BNE": 0xD0, "BEQ": 0xF0,
}  # fmt: skip
CODES: dict[str, dict[str, int]] = {
    name: {way[2:]: int(way[:2], 16) for way in ways.split()}
    for name, ways in MODES.items()
}
CODES["JMP"] = {"m": 0x4C, "()": 0x6C}
CODES["JSR"] = {"m": 0x20}
_WORDS = {*_PLAIN, *_BRANCHES, *CODES, ".BYTE", ".WORD"}
_FIRST = re.compile(r"\s*([A-Z_][A-Z0-9_]*|\.[A-Z]+)(:?)\s*")
_PIECE = re.compile(
    r"\s*(?:\$([0-9A-F]+)|%([01]+)|(\d+)|'(.)|([A-Z_][A-Z0-9_]*)|(\*))\s*", re.DOTALL
)
# How an operand looks, and the letters for it in the processor's table. The first of a
# pair is for the first 256 bytes of memory, which has shorter instructions.
_SHAPES = (
    (re.compile(r"#(.+)$", re.DOTALL), ("#",)),
    (re.compile(r"\((.+),\s*X\s*\)$"), ("ix",)),
    (re.compile(r"\((.+)\)\s*,\s*Y$"), ("iy",)),
    (re.compile(r"\((.+)\)$"), ("()",)),
    (re.compile(r"(.+),\s*X$"), ("zx", "mx")),
    (re.compile(r"(.+),\s*Y$"), ("zy", "my")),
    (re.compile(r"(.+)$"), ("z", "m")),
)


class AssemblyError(Exception):
    """What is wrong, and in which line."""

    def __init__(self, line: int, detail: str) -> None:
        self.line = line
        self.detail = detail
        super().__init__(f"line {line}: {detail}")


@dataclass
class Assembled:
    start: int
    """The address to call."""
    code: dict[int, int] = field(default_factory=dict)
    """Address: byte."""
    labels: dict[str, int] = field(default_factory=dict)

    @property
    def data(self) -> bytes:
        return bytes(self.code[at] for at in sorted(self.code))


class _Unknown(Exception):
    """A label that has not come by yet."""


def assemble(
    lines: Sequence[tuple[int, str]], origin: int, known: Mapping[str, int]
) -> Assembled:
    """Twice over the lines: once to learn where the labels are, once to write the code."""
    work = _Work(origin, known)
    work.go(lines)
    work.final = True
    work.go(lines)
    return work.made


class _Work:
    def __init__(self, origin: int, known: Mapping[str, int]) -> None:
        self.origin = origin
        self.known = known
        self.labels: dict[str, int] = {}
        self.final = False
        self.chosen: dict[int, str] = {}  # the form of each instruction, from the first
        self.made = Assembled(origin)
        self.at = origin
        self.line = 0

    def go(self, lines: Sequence[tuple[int, str]]) -> None:
        self.at = self.origin
        self.made = Assembled(self.origin, {}, self.labels)
        for position, (number, text) in enumerate(lines):
            self.line = number
            self._read(position, _clean(text))

    def fail(self, detail: str) -> AssemblyError:
        return AssemblyError(self.line, detail)

    # -- lines -----------------------------------------------------------

    def _read(self, position: int, text: str) -> None:
        if not text:
            return
        if text.startswith("*") and "=" in text:
            self._move(text.partition("=")[2])
            return
        first = _FIRST.match(text)
        if first is None:
            raise self.fail(f"Cannot read {text[:12]}")
        word, rest = first[1], text[first.end() :]
        if word not in _WORDS:
            if word.startswith("."):
                raise self.fail(f"There is no {word}")
            if rest.startswith("="):
                self._label(word, self._value(rest[1:]))
                return
            self._label(word, self.at)
            first = _FIRST.match(rest)
            if not rest:
                return
            if rest.startswith("*"):
                self._read(position, rest)
                return
            if first is None or first[1] not in _WORDS:
                raise self.fail(f"No instruction {word if first is None else first[1]}")
            word, rest = first[1], rest[first.end() :]
        self._instruction(position, word, rest.strip(" "))

    def _move(self, words: str) -> None:
        self.at = self._value(words)
        if not self.made.code:
            self.made.start = self.at

    def _label(self, name: str, value: int) -> None:
        if not self.final and name in self.labels:
            raise self.fail(f"{name} is there twice")
        self.labels[name] = value

    def _put(self, *values: int) -> None:
        for value in values:
            if self.at > 0xFFFF:
                raise self.fail("Past the end of memory")
            self.made.code[self.at] = value & 255
            self.at += 1

    def _instruction(self, position: int, word: str, rest: str) -> None:
        if word in (".BYTE", ".WORD"):
            self._data(word, rest)
        elif word in _PLAIN:
            if rest:
                raise self.fail(f"{word} stands alone")
            self._put(_PLAIN[word])
        elif word in _BRANCHES:
            far = self._later(rest, self.at) - self.at - 2
            if not -128 <= far <= 127:
                raise self.fail(f"{word} can jump 127 bytes, and this is {abs(far)}")
            self._put(_BRANCHES[word], far)
        else:
            self._with_operand(position, word, rest)

    def _data(self, word: str, rest: str) -> None:
        for item in re.findall(r'"[^"]*"|[^,]+', rest) or [""]:
            if item.startswith('"') and word == ".BYTE":
                self._put(*(ord(letter) for letter in item.strip('"')))
                continue
            value = self._later(item, 0)
            if word == ".WORD":
                self._put(value, value >> 8)
            elif value > 255:
                raise self.fail(f"{value} is too large for a byte")
            else:
                self._put(value)

    def _with_operand(self, position: int, word: str, rest: str) -> None:
        ways = CODES[word]
        if rest in ("", "A") and "a" in ways:
            self._put(ways["a"])
            return
        for shape, forms in _SHAPES:
            if match := shape.match(rest):
                break
        else:
            raise self.fail(f"{word} needs a value")
        fit = [form for form in forms if form in ways]
        if not fit:
            raise self.fail(f"{word} cannot be used like that")
        if position not in self.chosen:
            try:
                small = self._value(match[1]) < 256
            except _Unknown:
                small = False
            self.chosen[position] = fit[0] if small else fit[-1]
        form = self.chosen[position]
        value = self._later(match[1], 0)
        if form.startswith("m") or form == "()":
            self._put(ways[form], value, value >> 8)
        elif value > 255:
            hint = " Put < or > before it" if form == "#" else ""
            raise self.fail(f"{value} is too large here.{hint}")
        else:
            self._put(ways[form], value)

    # -- values ----------------------------------------------------------

    def _later(self, words: str, meanwhile: int) -> int:
        """A value that may use labels further on, once they are known."""
        try:
            return self._value(words)
        except _Unknown as missing:
            if self.final:
                raise self.fail(f"There is no {missing}") from None
            return meanwhile

    def _value(self, words: str) -> int:
        """Numbers and labels with + - * / from left to right. < and > take a half."""
        words = words.strip(" ")
        half = words[:1] if words[:1] in ("<", ">") else ""
        at = len(half)
        total, sign = 0, "+"
        missing = ""
        while True:
            piece = _PIECE.match(words, at)
            if piece is None:
                raise self.fail(f"Cannot read {words[:16] or 'an empty value'}")
            at = piece.end()
            value = self._piece(piece)
            if value is None:
                missing = missing or piece[5]
                value = 1
            if sign == "/" and not value:
                raise self.fail("Division by zero")
            total = {
                "+": total + value,
                "-": total - value,
                "*": total * value,
                "/": total // (value or 1),
            }[sign]
            if at >= len(words):
                break
            sign = words[at]
            if sign not in "+-*/":
                raise self.fail(f"Cannot read {words[at : at + 12]}")
            at += 1
        if missing:
            raise _Unknown(missing)
        if half:
            return total >> 8 & 255 if half == ">" else total & 255
        if not 0 <= total <= 0xFFFF:
            raise self.fail(f"{total} is not between 0 and 65535")
        return total

    def _piece(self, piece: re.Match[str]) -> int | None:
        if piece[1]:
            return int(piece[1], 16)
        if piece[2]:
            return int(piece[2], 2)
        if piece[3]:
            return int(piece[3])
        if piece[4]:
            return ord(piece[4])
        if piece[6]:
            return self.at
        return self.labels.get(piece[5], self.known.get(piece[5]))


def _clean(text: str) -> str:
    """Without the comment, and in capitals except between quotes."""
    kept, quoted, at = [], False, 0
    while at < len(text):
        letter = text[at]
        if letter == '"':
            quoted = not quoted
        elif not quoted and letter == ";":
            break
        elif not quoted and letter == "'" and at + 1 < len(text):
            kept.append(text[at : at + 2])
            at += 2
            continue
        kept.append(letter if quoted or ord(letter) > 127 else letter.upper())
        at += 1
    return "".join(kept).strip(" ")
