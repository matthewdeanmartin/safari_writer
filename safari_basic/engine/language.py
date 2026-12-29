# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""From a line of BASIC to something that runs.

Every statement and expression becomes a small Python function that takes the machine. How
Atari BASIC reads a line is odd in places, and kept: names are found before variables, so
``FORI=1TO3`` works and ``FORT=4`` does not, and there are abbreviations such as ``GR.``
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, DecimalException
from typing import TYPE_CHECKING

from safari_basic.engine.numbers import (
    ONE,
    ZERO,
    BasicError,
    read_number,
    show_number,
    to_int,
    trim,
)

if TYPE_CHECKING:
    from safari_basic.engine.machine import Machine

__all__ = ["STATEMENTS", "Line", "Statement", "compile_line", "shortest"]

Run = Callable[["Machine"], None]
Number = Callable[["Machine"], Decimal]
Text = Callable[["Machine"], str]

# In the order the Atari looks for them: the first that fits an abbreviation wins.
STATEMENTS = (
    "REM DATA INPUT COLOR LIST ENTER LET IF FOR NEXT GOTO GO_TO GOSUB TRAP BYE CONT COM CLOSE "
    "CLR DEG DIM END NEW OPEN LOAD SAVE STATUS NOTE POINT XIO ON POKE PRINT RAD READ RESTORE "
    "RETURN RUN STOP POP ? GET PUT GRAPHICS PLOT POSITION DOS DRAWTO SETCOLOR LOCATE SOUND "
    "LPRINT CSAVE CLOAD"
).split()

# How long things take on an Atari, in thousandths of a second, more or less.
COST = {
    "NEXT": 2.0, "FOR": 3.0, "GOTO": 1.2, "GOSUB": 1.4, "RETURN": 1.0, "IF": 0.8, "REM": 0.4,
    "PRINT": 2.0, "PLOT": 2.5, "DRAWTO": 4.0, "GRAPHICS": 40.0, "SOUND": 2.0, "SETCOLOR": 2.0,
    "DATA": 0.4, "POKE": 1.0, "LET": 1.0,
}  # fmt: skip
FUNCTION_COST = {
    "SIN": 25.0, "COS": 25.0, "ATN": 30.0, "EXP": 25.0, "LOG": 25.0, "CLOG": 25.0, "SQR": 40.0,
}  # fmt: skip


@dataclass
class Statement:
    """One statement, ready to run."""

    name: str
    run: Run
    cost: float = 1.0
    data: str = ""
    # The rest is for blocks and functions, and filled in by blocks.py.
    block: str = ""
    label: str = ""
    parameters: tuple[str, ...] = ()
    call: tuple[str, int, bool] | None = None
    """A function to call: its name, how many values, and whether a result is needed."""
    jump: int = -1


@dataclass
class Line:
    number: int
    text: str
    statements: list[Statement] = field(default_factory=list)
    wrong: bool = False
    """It could not be understood. Running it is an error."""
    full: str = ""
    """The text with abbreviations written out, as LIST showed it."""
    numbered: bool = True
    """False: the number is only for us, and a listing leaves it out."""


class SyntaxProblem(Exception):
    """Where in the line the trouble is."""

    def __init__(self, at: int) -> None:
        self.at = at
        super().__init__(f"at {at}")


def compile_line(number: int, text: str) -> Line:
    """``text`` is the line without its number. A wrong line is kept, as on the Atari."""
    return read_line(number, Parser(text))


def read_line(number: int, parser: Parser) -> Line:
    text = parser.text
    try:
        return Line(number, text, parser.statements(), full=parser.written_out())
    except (SyntaxProblem, RecursionError) as problem:
        at = problem.at + 1 if isinstance(problem, SyntaxProblem) else 1

        def fail(m: Machine) -> None:
            raise BasicError(17, f"Cannot read this from letter {at} on")

        return Line(
            number,
            text,
            [Statement("ERROR", fail, label=f"Cannot read this from letter {at} on")],
            wrong=True,
            full=text,
        )


def shortest(word: str) -> str:
    """The shortest abbreviation that means this statement."""
    for length in range(len(word)):
        first = next(w for w in STATEMENTS if w[:length] == word[:length])
        if first == word:
            return word[:length] + "."
    return word


# -- number functions --------------------------------------------------------


def _from_float(value: float) -> Decimal:
    if not math.isfinite(value):
        raise BasicError(11)
    return trim(Decimal(f"{value:.9e}"))


def _power(base: Decimal, by: Decimal) -> Decimal:
    if by == by.to_integral_value() and abs(by) < 1000:
        if not base:
            return ONE if not by else ZERO
        return trim(base ** int(by))
    if base < 0:
        raise BasicError(3)
    return _from_float(float(base) ** float(by)) if base else ZERO


def _log(value: Decimal, base10: bool = False) -> Decimal:
    if value <= 0:
        raise BasicError(3)
    return _from_float(math.log10(value) if base10 else math.log(value))


def _root(value: Decimal) -> Decimal:
    if value < 0:
        raise BasicError(3)
    return _from_float(math.sqrt(value))


def _exp(value: Decimal) -> Decimal:
    if value > 230:
        raise BasicError(11)
    return _from_float(math.exp(value))


def _val(text: str) -> Decimal:
    clean = text.lstrip(" ")
    sign = -1 if clean[:1] == "-" else 1
    clean = clean[1:].lstrip(" ") if clean[:1] in ("+", "-") else clean
    found = read_number(clean)
    if found is None:
        raise BasicError(18)
    return found[0] * sign


NUMBER_FUNCTIONS: dict[str, Callable[[Machine, Decimal], Decimal]] = {
    "ABS": lambda m, x: abs(x),
    "INT": lambda m, x: Decimal(math.floor(x)),
    "SGN": lambda m, x: Decimal((x > 0) - (x < 0)),
    "SQR": lambda m, x: _root(x),
    "EXP": lambda m, x: _exp(x),
    "LOG": lambda m, x: _log(x),
    "CLOG": lambda m, x: _log(x, base10=True),
    "SIN": lambda m, x: _from_float(math.sin(float(x) * m.angle)),
    "COS": lambda m, x: _from_float(math.cos(float(x) * m.angle)),
    "ATN": lambda m, x: _from_float(math.atan(x) / m.angle),
    "RND": lambda m, x: trim(Decimal(random.randrange(65536)) / 65536),
    "FRE": lambda m, x: Decimal(m.free_memory()),
    "PEEK": lambda m, x: Decimal(m.peek(to_int(x))),
    "STICK": lambda m, x: Decimal(m.peek(632 + (to_int(x) & 3))),
    "STRIG": lambda m, x: Decimal(m.peek(644 + (to_int(x) & 3))),
    "PADDLE": lambda m, x: Decimal(m.peek(624 + (to_int(x) & 7))),
    "PTRIG": lambda m, x: Decimal(m.peek(636 + (to_int(x) & 7))),
}
TEXT_FUNCTIONS: dict[str, Callable[[Machine, str], Decimal]] = {
    "LEN": lambda m, s: Decimal(len(s)),
    "ASC": lambda m, s: Decimal(ord(s[0]) if s else 0),
    "VAL": lambda m, s: _val(s),
}
_OTHER_FUNCTIONS = {"ADR", "USR", "STR$", "CHR$"}
_NAMES = {*NUMBER_FUNCTIONS, *TEXT_FUNCTIONS, *_OTHER_FUNCTIONS}
_COMPARE: dict[str, Callable[[object, object], bool]] = {
    "<=": lambda a, b: a <= b,  # type: ignore[operator]
    "<>": lambda a, b: a != b,
    ">=": lambda a, b: a >= b,  # type: ignore[operator]
    "<": lambda a, b: a < b,  # type: ignore[operator]
    ">": lambda a, b: a > b,  # type: ignore[operator]
    "=": lambda a, b: a == b,
}


@dataclass
class Part:
    """A string variable, or a part of one: ``A$``, ``A$(2)``, ``A$(2,5)``."""

    name: str
    first: Number | None = None
    last: Number | None = None

    def bounds(self, m: Machine) -> tuple[int, int]:
        first = to_int(self.first(m)) if self.first else 1
        last = to_int(self.last(m)) if self.last else 0
        if first < 1 or (self.last and last < first):
            raise BasicError(5)
        return first, last

    def read(self, m: Machine) -> str:
        if self.first is None:
            return m.text(self.name).read()
        return m.text(self.name).read(*self.bounds(m))


class Parser:
    """Reads one line from left to right."""

    def __init__(self, text: str) -> None:
        self.text = text
        # Outside quotes, small letters count as capitals. The Atari had no choice.
        self.upper = "".join(c.upper() if ord(c) < 128 else c for c in text)
        self.at = 0
        self.cost = 0.0
        self.anything = False
        """Whether the last place read can hold a string as well as a number."""
        self.abbreviated: list[tuple[int, int, str]] = []

    # -- small steps -----------------------------------------------------

    def fail(self) -> SyntaxProblem:
        return SyntaxProblem(self.at)

    def spaces(self) -> None:
        while self.text[self.at : self.at + 1] == " ":
            self.at += 1

    def peek(self) -> str:
        self.spaces()
        return self.upper[self.at : self.at + 1]

    def written_out(self) -> str:
        """The text without abbreviations."""
        text = self.text
        for start, end, word in reversed(self.abbreviated):
            gap = "" if text[end : end + 1] in ("", " ", ":") else " "
            text = text[:start] + word + gap + text[end:]
        return text

    def done(self) -> bool:
        return self.peek() in ("", ":")

    def take(self, words: str) -> bool:
        """Step over these letters, if they come next."""
        self.spaces()
        if self.upper.startswith(words, self.at):
            self.at += len(words)
            return True
        return False

    def need(self, words: str) -> None:
        if not self.take(words):
            raise self.fail()

    def name(self) -> str:
        """The name of a variable, with $ if it is a string."""
        self.spaces()
        start = self.at
        if not self.upper[start : start + 1].isalpha() or ord(self.upper[start]) > 127:
            raise self.fail()
        while (
            self.at < len(self.text)
            and (c := self.upper[self.at]) < "\x80"
            and c.isalnum()
        ):
            self.at += 1
        if self.upper[self.at : self.at + 1] == "$":
            self.at += 1
        return self.upper[start : self.at]

    # -- numbers ---------------------------------------------------------

    def number(self) -> Number:
        return self._or()

    def _logic(self, a: Number, b: Number, either: bool) -> Number:
        if either:
            return lambda m: ONE if (bool(a(m)) | bool(b(m))) else ZERO
        return lambda m: ONE if (bool(a(m)) & bool(b(m))) else ZERO

    def _or(self) -> Number:
        left = self._and()
        while self.take("OR"):
            left = self._logic(left, self._and(), either=True)
        return left

    def _and(self) -> Number:
        left = self._not()
        while self.take("AND"):
            left = self._logic(left, self._not(), either=False)
        return left

    def _not(self) -> Number:
        if self.take("NOT"):
            what = self._not()
            return lambda m: ZERO if what(m) else ONE
        return self._comparison()

    def _comparison(self) -> Number:
        left = self._sum()
        while sign := next((s for s in _COMPARE if self.take(s)), ""):
            left = self._compare(left, self._sum(), sign)
        return left

    @staticmethod
    def _compare(a: Number, b: Number, sign: str) -> Number:
        if sign == "=":
            return lambda m: ONE if a(m) == b(m) else ZERO
        test = _COMPARE[sign]
        return lambda m: ONE if test(a(m), b(m)) else ZERO

    def _sum(self) -> Number:
        left = self._product()
        while (sign := self.peek()) in ("+", "-") and sign:
            self.at += 1
            self.cost += 0.4
            left = self._add(left, self._product(), sign)
        return left

    @staticmethod
    def _add(a: Number, b: Number, sign: str) -> Number:
        if sign == "+":
            return lambda m: trim(a(m) + b(m))
        return lambda m: trim(a(m) - b(m))

    def _product(self) -> Number:
        left = self._raised()
        while (sign := self.peek()) in ("*", "/") and sign:
            self.at += 1
            self.cost += 1.5 if sign == "*" else 4.0
            left = self._times(left, self._raised(), sign)
        return left

    @staticmethod
    def _times(a: Number, b: Number, sign: str) -> Number:
        if sign == "*":
            return lambda m: trim(a(m) * b(m))

        def divide(m: Machine) -> Decimal:
            top, below = a(m), b(m)
            if not below:
                raise BasicError(11, "Division by zero")
            return trim(top / below)

        return divide

    def _raised(self) -> Number:
        left = self._signed()
        while self.take("^"):
            self.cost += 40.0
            left = self._raise(left, self._signed())
        return left

    @staticmethod
    def _raise(a: Number, b: Number) -> Number:
        return lambda m: _power(a(m), b(m))

    def _signed(self) -> Number:
        if self.take("-"):
            what = self._signed()
            return lambda m: -what(m)
        if self.take("+"):
            return self._signed()
        if self.take("NOT"):  # as in 5+NOT A
            other = self._signed()
            return lambda m: ZERO if other(m) else ONE
        return self._value()

    def _value(self) -> Number:
        """A number, a variable, a function, brackets, or two strings compared."""
        char = self.peek()
        if self._text_ahead():
            left = self.string()
            sign = next((s for s in _COMPARE if self.take(s)), "")
            if not sign:
                raise self.fail()
            right, test = self.string(), _COMPARE[sign]
            return lambda m: ONE if test(left(m), right(m)) else ZERO
        if char.isdigit() or char == ".":
            found = read_number(self.upper, self.at)
            if found is None:
                raise self.fail()
            constant, self.at = found
            return lambda m: constant
        if self.take("("):
            inside = self.number()
            self.need(")")
            return inside
        name = self.name()
        if name in _NAMES and self.peek() == "(":
            return self._function(name)
        if self.upper[self.at : self.at + 1] == "(" or self.peek() == "(":
            return self._element(name)
        return lambda m: m.numbers.get(name, ZERO)

    def _element(self, name: str) -> Number:
        first, second = self._indexes()
        return lambda m: m.array(name).read(
            to_int(first(m)), to_int(second(m)) if second else None
        )

    def _indexes(self) -> tuple[Number, Number | None]:
        self.need("(")
        first = self.number()
        second = self.number() if self.take(",") else None
        self.need(")")
        self.cost += 0.5
        return first, second

    def _function(self, name: str) -> Number:
        self.need("(")
        self.cost += FUNCTION_COST.get(name, 0.8)
        if name in NUMBER_FUNCTIONS:
            what, act = self.number(), NUMBER_FUNCTIONS[name]
            self.need(")")
            return lambda m: act(m, what(m))
        if name == "USR":
            values = [self.number()]
            while self.take(","):
                values.append(self.number())
            self.need(")")
            return lambda m: Decimal(m.machine_code([to_int(v(m)) for v in values]))
        if name == "ADR":
            return self._address()
        words = self.string()
        self.need(")")
        count = TEXT_FUNCTIONS[name]
        return lambda m: count(m, words(m))

    def _address(self) -> Number:
        if self.peek() == '"':
            words = self.string()
            self.need(")")
            place: list[int] = []  # a constant stays where it was put the first time

            def constant(m: Machine) -> Decimal:
                if not place or not m.holds(place[0], words(m)):
                    place[:] = [m.put_constant(words(m))]
                return Decimal(place[0])

            return constant
        part = self._part()
        self.need(")")

        def address(m: Machine) -> Decimal:
            return Decimal(m.text(part.name).address + part.bounds(m)[0] - 1)

        return address

    # -- strings ---------------------------------------------------------

    def piece(self) -> Text:
        """Something to print."""
        if self._text_ahead():
            start = self.at
            words = self.string()
            if self.peek() not in ("=", "<", ">"):
                return words
            self.at = start  # the start of a comparison: A$="X"
        number = self.number()
        return lambda m: show_number(number(m))

    def _text_ahead(self) -> bool:
        """Whether a string comes next."""
        if self.peek() == '"':
            return True
        at = self.at
        try:
            return self.name().endswith("$")
        except SyntaxProblem:
            return False
        finally:
            self.at = at

    def string(self) -> Text:
        return self._string()[0]

    def _string(self) -> tuple[Text, Part | None]:
        if self.take('"'):
            end = self.text.find('"', self.at)
            end = len(self.text) if end < 0 else end
            words = self.text[self.at : end]
            self.at = end + 1
            return (lambda m: words), None
        at = self.at
        name = self.name()
        if name in ("STR$", "CHR$") and self.take("("):
            number = self.number()
            self.need(")")
            if name == "STR$":
                return (lambda m: show_number(number(m))), None
            return (lambda m: chr(to_int(number(m)) & 255)), None
        self.at = at
        part = self._part()
        return part.read, part

    def _part(self) -> Part:
        name = self.name()
        if not name.endswith("$"):
            raise self.fail()
        if self.upper[self.at : self.at + 1] != "(" and self.peek() != "(":
            return Part(name)
        return Part(name, *self._indexes())

    # -- statements ------------------------------------------------------

    def statements(self) -> list[Statement]:
        found: list[Statement] = []
        while True:
            while self.take(":"):
                pass
            if self.peek() == "":
                return found
            found += self.statement()
            if not self.done():
                raise self.fail()

    def _keyword(self) -> str:
        """The statement that comes next, perhaps abbreviated. "" for a plain LET."""
        self.spaces()
        rest = self.upper[self.at :]
        for word in STATEMENTS:
            word = word.replace("_", " ")
            for length in range(len(word)):
                if rest[length : length + 1] == "." and rest[:length] == word[:length]:
                    start = self.at
                    self.at += length + 1
                    self.abbreviated.append((start, self.at, word))
                    return word
                if rest[length : length + 1] != word[length]:
                    break
            else:
                self.at += len(word)
                return word
        return ""

    def statement(self) -> list[Statement]:
        """Usually one; after THEN, whatever is left of the line."""
        start = self.at
        self.cost = 0.0
        before = len(self.abbreviated)
        word = self._keyword()
        if word:
            try:
                return self._known(word)
            except SyntaxProblem as problem:
                # Kinder than the Atari: PRINTER=5 is no PRINT, so perhaps a variable.
                furthest, self.at = problem.at, start
                del self.abbreviated[before:]
                try:
                    return [self._let()]
                except SyntaxProblem:
                    raise SyntaxProblem(furthest) from None
        self.at = start
        return [self._let()]

    def _known(self, word: str) -> list[Statement]:
        if word == "IF":
            return self._if()
        from safari_basic.engine.statements import STATEMENT_READERS

        word = {"?": "PRINT", "GO TO": "GOTO", "COM": "DIM"}.get(word, word)
        made = STATEMENT_READERS[word](self)
        if isinstance(made, Statement):
            return [made]
        return [Statement(word, made, COST.get(word, 1.5) + self.cost)]

    def _if(self) -> list[Statement]:
        test = self.number()
        cost = COST["IF"] + self.cost
        self.need("THEN")

        def decide(m: Machine) -> None:
            if not test(m):
                m.skip_line()

        first = Statement("IF", decide, cost)
        if self.peek().isdigit():
            self.cost = 0.0
            line = self.number()
            return [first, Statement("GOTO", lambda m: m.goto(line(m)), COST["GOTO"])]
        if self.done():
            raise self.fail()
        return [first, *self.statement()]

    def _let(self) -> Statement:
        name = self.name()
        if name.endswith("$"):
            self.at -= len(name)
            part = self._part()
            self.need("=")
            words, source = self._string()

            def assign(m: Machine) -> None:
                m.assign(part, words, source)

            return Statement("LET", assign, COST["LET"] + self.cost)
        place = self.number_place(name)
        self.need("=")
        value = self.number()
        return Statement("LET", lambda m: place(m, value(m)), COST["LET"] + self.cost)

    def number_place(self, name: str = "") -> Callable[[Machine, Decimal], None]:
        """Somewhere to put a number: ``A`` or ``A(3)``."""
        name = name or self.name()
        if name.endswith("$"):
            raise self.fail()
        if self.peek() != "(":

            def put(m: Machine, value: Decimal) -> None:
                m.numbers[name] = value

            return put
        first, second = self._indexes()

        def put_in_array(m: Machine, value: Decimal) -> None:
            m.array(name).write(
                to_int(first(m)), to_int(second(m)) if second else None, value
            )

        return put_in_array

    def channel(self) -> Number | None:
        """``#3``, if it is there."""
        if not self.take("#"):
            return None
        return self.number()


ARITHMETIC_ERRORS = (DecimalException, OverflowError, ZeroDivisionError)
