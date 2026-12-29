# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""Modern BASIC: what a program gets if its first line is OPTION MODERN.

Everything of Atari BASIC stays. New are functions with variables of their own, blocks,
strings without DIM, lists, dictionaries, and assembler. How a function can be called in the
middle of an expression, although nothing here may wait: the calls in a statement are put
before it as statements of their own, and leave their results in ``temps``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar

from safari_basic.engine.blocks import Outline
from safari_basic.engine.language import (
    _COMPARE,
    COST,
    FUNCTION_COST,
    NUMBER_FUNCTIONS,
    STATEMENTS,
    TEXT_FUNCTIONS,
    Line,
    Number,
    Parser,
    Part,
    Run,
    Statement,
    SyntaxProblem,
    Text,
    _power,
    read_line,
)
from safari_basic.engine.numbers import (
    ONE,
    ZERO,
    BasicError,
    MixedTypes,
    read_number,
    show_number,
    to_int,
    trim,
)
from safari_basic.engine.statements import read_input
from safari_basic.engine.values import (
    FUNCTIONS,
    MOST,
    Value,
    add_item,
    as_items,
    as_number,
    as_text,
    get_item,
    put_item,
    remove_item,
    show_value,
    sort_list,
    truth,
)

if TYPE_CHECKING:
    from safari_basic.engine.machine import Machine

__all__ = ["MODERN_WORDS", "ModernParser", "Reader", "compile_modern"]

Any_ = Callable[["Machine"], Value]
Put = Callable[["Machine", Value], None]

# Functions that look at the machine, and take nothing.
_BARE: dict[str, Any_] = {
    "INKEY$": lambda m: m.key_now(),
    "ERR$": lambda m: m.error.detail if m.error else "",
    "ERR": lambda m: Decimal(m.error.number if m.error else 0),
}
_CLASSIC = {word for word in STATEMENTS if word.isalpha()}
_BUILT_IN = {*FUNCTIONS, *_BARE, *NUMBER_FUNCTIONS, *TEXT_FUNCTIONS}
_WHOLE = {"NOT", "EACH", "ELSE", "IF", "MODERN"}
_BUILT_IN |= {"ADR", "USR", "STR$", "CHR$"}


def compile_modern(
    number: int, text: str, names: Outline, parser: type[ModernParser] | None = None
) -> Line:
    if number in names.inside:  # assembler, which is read as a whole
        return Line(number, text, [], full=text)
    return read_line(number, (parser or ModernParser)(text, names))


class ModernParser(Parser):
    """Knows what a value is only when it runs, so a list can hold anything.

    A program that has BASIC inside can add words of its own: subclass this, give it other
    ``words`` and ``functions``, and set ``Machine.parser``.
    """

    words: ClassVar[dict[str, Reader]] = {}
    functions: ClassVar[dict[str, tuple[int, int, Callable[..., Value]]]] = FUNCTIONS

    def __init__(self, text: str, names: Outline) -> None:
        super().__init__(text)
        self.names = names
        self.pending: list[Statement] = []
        """Calls, to be done before the statement that is being read."""
        self.slots = 0
        self.inline = 0
        """How deep we are in IFs on one line, where ELSE ends a statement."""

    # -- small steps -----------------------------------------------------

    def take(self, words: str) -> bool:
        """Where a name could stand, words are whole: NOTES is a name, and not NOT ES."""
        self.spaces()
        end = self.at + len(words)
        after = self.upper[end : end + 1]
        if words in _WHOLE and (after == "_" or "A" <= after <= "Z"):
            return False
        return super().take(words)

    def coming(self, words: str) -> bool:
        at = self.at
        found = self.take(words)
        self.at = at
        return found

    def done(self) -> bool:
        return super().done() or (self.inline > 0 and self.coming("ELSE"))

    def name(self) -> str:
        self.spaces()
        start = self.at
        first = self.upper[start : start + 1]
        if not ("A" <= first <= "Z" or first == "_"):
            raise self.fail()
        while (c := self.upper[self.at : self.at + 1]) and (
            c == "_" or (c < "\x80" and c.isalnum())
        ):
            self.at += 1
        if self.upper[self.at : self.at + 1] == "$":
            self.at += 1
        return self.upper[start : self.at]

    def slot(self) -> int:
        self.slots += 1
        return self.slots

    # -- values ----------------------------------------------------------

    def value(self) -> Any_:
        return self._or()

    def number(self) -> Number:
        what = self.value()
        return lambda m: as_number(what(m))

    def string(self) -> Text:
        what = self.value()
        return lambda m: as_text(what(m))

    def _string(self) -> tuple[Text, Part | None]:
        return self.string(), None

    def piece(self) -> Text:
        what = self.value()
        return lambda m: show_value(what(m))

    def _joined(self, word: str, inner: Callable[[], Any_], enough: bool) -> Any_:
        """AND and OR look at the second value only if the first does not settle it."""
        left = inner()
        while self.take(word):
            before = len(self.pending)
            right = inner()
            if len(self.pending) > before:
                left = self._guarded(left, right, before, enough)
            else:
                left = _either(left, right) if enough else _both(left, right)
        return left

    def _guarded(self, left: Any_, right: Any_, before: int, enough: bool) -> Any_:
        """The second value calls functions: step over the calls if they are not needed."""
        slot, calls = self.slot(), len(self.pending) - before

        def test(m: Machine) -> None:
            found = truth(left(m))
            m.temps[slot] = found
            if found is enough:
                m.pc += calls

        self.pending.insert(before, Statement("TEST", test, 0.3))

        def value(m: Machine) -> Decimal:
            settled = m.temps[slot] is enough
            return ONE if (enough if settled else truth(right(m))) else ZERO

        return value

    def _or(self) -> Any_:
        return self._joined("OR", self._and, enough=True)

    def _and(self) -> Any_:
        return self._joined("AND", self._not, enough=False)

    def _not(self) -> Any_:
        if self.take("NOT"):
            what = self._not()
            return lambda m: ZERO if truth(what(m)) else ONE
        return self._comparison()

    @staticmethod
    def _compare(a: Any_, b: Any_, sign: str) -> Number:
        test = _COMPARE[sign]

        def compare(m: Machine) -> Decimal:
            left, right = a(m), b(m)
            simple = isinstance(left, (Decimal, str))
            if type(left) is not type(right) and (
                sign not in ("=", "<>")
                or (simple and isinstance(right, (Decimal, str)))
            ):
                raise MixedTypes("Only two numbers or two strings can be compared")
            if not simple and sign not in ("=", "<>"):
                raise MixedTypes("Only two numbers or two strings can be compared")
            return ONE if test(left, right) else ZERO

        return compare

    @staticmethod
    def _add(a: Any_, b: Any_, sign: str) -> Any_:
        def add(m: Machine) -> Value:
            left, right = a(m), b(m)
            if sign == "+" and isinstance(left, str) and isinstance(right, str):
                if len(left) + len(right) > MOST:
                    raise BasicError(2, "A string can have 65535 letters")
                m.clock += (len(left) + len(right)) * 1e-5
                return left + right
            if isinstance(left, str) != isinstance(right, str):
                raise MixedTypes("A string and a number: use STR$ or VAL")
            one, other = as_number(left), as_number(right)
            return trim(one + other if sign == "+" else one - other)

        return add

    def _product(self) -> Any_:
        left = self._raised()
        while sign := next((s for s in ("*", "/", "MOD", "DIV") if self.take(s)), ""):
            self.cost += 1.5 if sign == "*" else 4.0
            left = _multiplied(left, self._raised(), sign)
        return left

    @staticmethod
    def _raise(a: Any_, b: Any_) -> Number:
        return lambda m: _power(as_number(a(m)), as_number(b(m)))

    def _signed(self) -> Any_:
        if self.take("-"):
            what = self._signed()
            return lambda m: -as_number(what(m))
        if self.take("+"):
            return self._signed()
        if self.take("NOT"):
            other = self._signed()
            return lambda m: ZERO if truth(other(m)) else ONE
        return self._value()

    def _value(self) -> Any_:
        found = self._simple()
        while self.take("["):
            at = self.value()
            self.need("]")
            found = _item(found, at)
        return found

    def _simple(self) -> Any_:
        """One value, without what may come after it in square brackets."""
        char = self.peek()
        if char == '"':
            return self._quoted()
        if char.isdigit() or char == ".":
            found = read_number(self.upper, self.at)
            if found is None:
                raise self.fail()
            constant, self.at = found
            return lambda m: constant
        if self.take("$"):
            return self._hexadecimal()
        if self.take("["):
            return self._list()
        if self.take("("):
            inside = self.value()
            self.need(")")
            return inside
        start = self.at
        name = self.name()
        if name in _BARE:
            if self.take("("):
                self.need(")")
            return _BARE[name]
        if self.peek() == "(":
            return self._with_brackets(name, start)
        if name in self.names.code_names:
            return lambda m: Decimal(m.codes.get(name, 0))
        if name.endswith("$"):
            return Part(name).read
        return lambda m: m.numbers.get(name, ZERO)

    def _quoted(self) -> Any_:
        self.need('"')
        end = self.text.find('"', self.at)
        end = len(self.text) if end < 0 else end
        words = self.text[self.at : end]
        self.at = end + 1
        return lambda m: words

    def _hexadecimal(self) -> Any_:
        start = self.at
        while self.upper[self.at : self.at + 1] in tuple("0123456789ABCDEF"):
            self.at += 1
        if not 1 <= self.at - start <= 4:
            raise self.fail()
        constant = Decimal(int(self.upper[start : self.at], 16))
        return lambda m: constant

    def _list(self) -> Any_:
        """``[1, 2]`` is a list, ``["GOLD": 5]`` a dictionary, and ``[:]`` an empty one."""
        if self.take("]"):
            return lambda m: []
        if self.take(":"):
            self.need("]")
            return lambda m: {}
        first = self.value()
        if not self.take(":"):
            items = [first]
            while self.take(","):
                items.append(self.value())
            self.need("]")
            return lambda m: [item(m) for item in items]
        pairs = [(first, self.value())]
        while self.take(","):
            key = self.value()
            self.need(":")
            pairs.append((key, self.value()))
        self.need("]")

        def dictionary(m: Machine) -> Value:
            made: dict[Value, Value] = {}
            for key, value in pairs:
                put_item(made, key(m), value(m))
            return made

        return dictionary

    def _with_brackets(self, name: str, start: int) -> Any_:
        if name in self.names.routines:
            return self._call(name, wants_value=True)
        if name in self.functions:
            least, most, act = self.functions[name]
            values = self._values()
            if not least <= len(values) <= most:
                raise self.fail()
            self.cost += 1.0
            return lambda m: act(*[value(m) for value in values])
        if name in ("STR$", "CHR$"):
            self.need("(")
            number = self.number()
            self.need(")")
            if name == "STR$":
                return lambda m: show_number(number(m))
            return lambda m: chr(to_int(number(m)) & 255)
        if name in _BUILT_IN:
            self.cost += FUNCTION_COST.get(name, 0.8)
            return self._function(name)
        if name.endswith("$"):
            self.at = start
            return self._part().read
        return self._element(name)

    def _values(self) -> list[Any_]:
        """Values between brackets, with commas."""
        self.need("(")
        if self.take(")"):
            return []
        values = [self.value()]
        while self.take(","):
            values.append(self.value())
        self.need(")")
        return values

    def _call(self, name: str, wants_value: bool) -> Any_:
        values = self._values()
        slot = self.slot()

        def call(m: Machine) -> None:
            m.call_function(name, [value(m) for value in values], slot)

        made = Statement("CALL", call, 2.0 + self.cost)
        made.call = (name, len(values), wants_value)
        self.pending.append(made)
        return lambda m: m.temps[slot]

    # -- statements ------------------------------------------------------

    def statement(self) -> list[Statement]:
        kept, self.pending = self.pending, []
        made = self._one_statement()
        found, self.pending = [*self.pending, *made], kept
        return found

    def _one_statement(self) -> list[Statement]:
        start = self.at
        self.cost = 0.0
        word, after = self._look()
        furthest = start
        ways: list[Callable[[], list[Statement]]] = []
        if word in self.words or word in _CLASSIC:
            ways.append(lambda: self._keyword_statement(word))
        if after == "(" and word in self.names.routines:
            ways.insert(0, lambda: self._call_statement(word))
        elif word and after in ("=", "(", "["):
            ways.append(self._whole_let)
        ways.append(self._old_way)
        for way in ways:
            self.at = start
            self.pending.clear()
            self.abbreviated = [mark for mark in self.abbreviated if mark[1] <= start]
            try:
                return way()
            except SyntaxProblem as problem:
                furthest = max(furthest, problem.at)
        raise SyntaxProblem(furthest)

    def _look(self) -> tuple[str, str]:
        """The word that comes next, and what comes after it."""
        at = self.at
        try:
            word = self.name()
            return word, self.peek()
        except SyntaxProblem:
            return "", ""
        finally:
            self.at = at

    def _old_way(self) -> list[Statement]:
        """Abbreviations, ``?``, and words without spaces after them."""
        word = self._keyword()
        if not word:
            raise self.fail()
        return self._known({"?": "PRINT", "GO TO": "GOTO"}.get(word, word))

    def _keyword_statement(self, word: str) -> list[Statement]:
        self.name()
        if word == "END" and not self.done():  # END IF is ENDIF
            word += self.name()
            if word not in self.words:
                raise self.fail()
        return self._known(word)

    def _known(self, word: str) -> list[Statement]:
        if word == "IF":
            return self._if()
        if reader := self.words.get(word):
            made = reader(self)
            for statement in made:
                statement.cost += self.cost
            return made
        return super()._known(word)

    def _call_statement(self, word: str) -> list[Statement]:
        self.name()
        self._call(word, wants_value=False)
        return []

    def _whole_let(self) -> list[Statement]:
        """FORI=1TO3 begins like one, and is a FOR."""
        made = self._let()
        if not self.done():
            raise self.fail()
        return [made]

    def _copied_part(self) -> Part | None:
        """A string variable, or a part of one, and nothing else."""
        start = self.at
        try:
            if self._text_ahead() and (name := self._look()[0]) not in _BUILT_IN:
                part = self._part()
                if self.done() and name not in self.names.routines:
                    return part
        except SyntaxProblem:
            pass
        self.at = start
        return None

    def _let(self) -> Statement:
        start = self.at
        if self._text_ahead():
            to = self._part()
            self.need("=")
            if part := self._copied_part():  # A$(2)=A$ fills a string with its start
                run: Run = lambda m: m.assign(to, part.read, part)
                return Statement("LET", run, COST["LET"] + self.cost)
        self.at = start
        put = self.target()
        self.need("=")
        value = self.value()
        return Statement("LET", lambda m: put(m, value(m)), COST["LET"] + self.cost)

    def number_place(self, name: str = "") -> Put:
        if self._text_ahead():
            raise self.fail()
        return self.target()

    def target(self) -> Put:
        """Where a value can go: A, A$, A$(2,3), A(1), A[1], A["KEY"][2]."""
        self.anything = False
        if self._text_ahead():
            part = self._part()
            return lambda m, value: m.assign(part, _constant(as_text(value)), None)
        name = self.name()
        if name in self.names.code_names:
            raise self.fail()
        if self.peek() == "(":
            first, second = self._indexes()
            return lambda m, value: m.array(name).write(
                to_int(first(m)),
                to_int(second(m)) if second else None,
                as_number(value),
            )
        holder: Any_ = lambda m: m.numbers.get(name, ZERO)
        if not self.take("["):

            def put(m: Machine, value: Value) -> None:
                if isinstance(value, str):
                    raise MixedTypes(f"{name} cannot hold a string, but {name}$ can")
                m.numbers[name] = value

            return put
        at = self.value()
        self.need("]")
        while self.take("["):
            holder = _item(holder, at)
            at = self.value()
            self.need("]")
        self.anything = True
        return lambda m, value: put_item(holder(m), at(m), value)

    # -- IF --------------------------------------------------------------

    def _if(self) -> list[Statement]:
        test = self.value()
        cost = COST["IF"] + self.cost
        then = self.take("THEN")
        if self.peek() == "":
            if self.inline:
                raise self.fail()
            return [_test("IF", test, cost, "IF")]
        if not then:
            raise self.fail()
        self.inline += 1
        yes = self._until_else()
        no = self._until_else() if self.take("ELSE") else []
        self.inline -= 1
        over = len(yes) + bool(no)

        def decide(m: Machine) -> None:
            if not truth(test(m)):
                m.pc += over

        found = [Statement("IF", decide, cost), *yes]
        if no:
            count = len(no)

            def skip(m: Machine) -> None:
                m.pc += count

            found += [Statement("ELSE", skip, 0.1), *no]
        return found

    def _until_else(self) -> list[Statement]:
        found: list[Statement] = []
        if self.peek().isdigit():
            self.cost = 0.0
            line = self.number()
            goto = Statement("GOTO", lambda m: m.goto(line(m)), COST["GOTO"])
            found.append(goto)
        elif self.done():
            raise self.fail()
        while True:
            if found or self.peek() == ":":
                if not self.done():
                    raise self.fail()
                while self.take(":"):
                    pass
            if self.done():
                return found
            found += self.statement()


def _constant(words: str) -> Text:
    return lambda m: words


def _either(left: Any_, right: Any_) -> Number:
    return lambda m: ONE if truth(left(m)) or truth(right(m)) else ZERO


def _both(left: Any_, right: Any_) -> Number:
    return lambda m: ONE if truth(left(m)) and truth(right(m)) else ZERO


def _item(holder: Any_, at: Any_) -> Any_:
    return lambda m: get_item(holder(m), at(m))


def _multiplied(a: Any_, b: Any_, sign: str) -> Number:
    def multiply(m: Machine) -> Decimal:
        left, right = as_number(a(m)), as_number(b(m))
        if sign == "*":
            return trim(left * right)
        if not right:
            raise BasicError(11, "Division by zero")
        if sign == "/":
            return trim(left / right)
        whole = Decimal(math.floor(left / right))
        return trim(whole if sign == "DIV" else left - right * whole)

    return multiply


# -- the new statements ------------------------------------------------------

Reader = Callable[[ModernParser], list[Statement]]


def _jump(m: Machine) -> None:
    m.pc = m.code[m.pc - 1].jump


def _nothing(m: Machine) -> None:
    return


def _test(name: str, test: Any_, cost: float, block: str) -> Statement:
    """Goes on if it is true, and jumps if not."""

    def decide(m: Machine) -> None:
        if not truth(test(m)):
            m.pc = m.code[m.pc - 1].jump

    return Statement(name, decide, cost, block=block)


def _mark(block: str, run: Run = _nothing) -> Reader:
    """A word that stands alone."""
    return lambda p: [Statement(block, run, 0.3, block=block)]


def _else(p: ModernParser) -> list[Statement]:
    if p.take("IF"):
        return _elseif(p)
    if p.inline or not p.done():
        raise p.fail()
    return [Statement("ELSE", _jump, 0.3, block="ELSE")]


def _elseif(p: ModernParser) -> list[Statement]:
    test = p.value()
    p.take("THEN")
    if p.peek():
        raise p.fail()
    calls, p.pending = p.pending, []
    return [
        Statement("ELSEIF", _jump, 0.1, block="ELSEIF"),
        *calls,
        _test("ELSEIF", test, COST["IF"], "ELSETEST"),
    ]


def _while(p: ModernParser) -> list[Statement]:
    test = p.value()
    calls, p.pending = p.pending, []
    return [
        Statement("WHILE", _nothing, 0.1, block="WHILE"),
        *calls,
        _test("WHILE", test, COST["IF"], "WHILETEST"),
    ]


def _until(p: ModernParser) -> list[Statement]:
    test = p.value()
    calls, p.pending = p.pending, []
    return [
        Statement("UNTIL", _nothing, 0.1, block="UNTILTOP"),
        *calls,
        _test("UNTIL", test, COST["IF"], "UNTIL"),
    ]


def _leave_loop(word: str) -> Reader:
    def leave(m: Machine) -> None:
        here = m.code[m.pc - 1]
        if here.label and word == "EXIT":
            m.drop_loop(here.label)
        m.pc = here.jump

    return lambda p: [Statement(word, leave, 0.5, block=word)]


def _for(p: ModernParser) -> list[Statement]:
    if p.take("EACH"):
        return _for_each(p)
    name = p.name()
    if name.endswith("$"):
        raise p.fail()
    p.need("=")
    start = p.number()
    p.need("TO")
    end = p.number()
    step = p.number() if p.take("STEP") else None

    def act(m: Machine) -> None:
        """Not even once, if the start is past the end. The Atari did it once."""
        here = m.code[m.pc - 1]
        first, last = start(m), end(m)
        by = step(m) if step else ONE
        m.numbers[name] = first
        if here.jump >= 0 and (first < last if by < 0 else first > last):
            m.pc = here.jump
        else:
            m.push_loop(name, last, by)

    return [Statement("FOR", act, COST["FOR"], block="FOR", label=name)]


def _for_each(p: ModernParser) -> list[Statement]:
    start = p.at
    name = p.name()
    p.at = start
    put = p.target()
    if p.anything:
        raise p.fail()
    p.need("IN")
    those = p.value()

    def act(m: Machine) -> None:
        items = as_items(those(m))
        if items:
            put(m, items[0])
            m.push_items(name, items, put)
        elif (here := m.code[m.pc - 1]).jump >= 0:
            m.pc = here.jump
        else:
            raise BasicError(13, "This FOR EACH has no NEXT")

    return [Statement("FOR", act, COST["FOR"], block="FOR", label=name)]


def _next(p: ModernParser) -> list[Statement]:
    name = "" if p.done() else p.name()
    run: Run = lambda m: m.next_loop(name)
    return [Statement("NEXT", run, COST["NEXT"], block="NEXT", label=name)]


def _routine(kind: str) -> Reader:
    def read(p: ModernParser) -> list[Statement]:
        name = p.name()
        if name in _BUILT_IN or name in p.words or name in _CLASSIC:
            raise p.fail()
        if kind == "PROC" and name.endswith("$"):
            raise p.fail()
        found: list[str] = []
        if p.take("(") and not p.take(")"):
            found.append(p.name())
            while p.take(","):
                found.append(p.name())
            p.need(")")
        if len(set(found)) < len(found):
            raise p.fail()
        made = Statement(kind, _jump, 0.3, block=kind, label=name)
        made.parameters = tuple(found)
        return [made]

    return read


def _end_routine(word: str) -> Reader:
    return lambda p: [Statement(word, lambda m: m.leave_function(), 1.0, block=word)]


def _return(p: ModernParser) -> list[Statement]:
    if p.done():
        return [Statement("RETURN", lambda m: m.return_(), COST["RETURN"])]
    value = p.value()
    run: Run = lambda m: m.leave_function(value(m))
    return [Statement("RETURN", run, COST["RETURN"])]


def _global(p: ModernParser) -> list[Statement]:
    names = [p.name()]
    while p.take(","):
        names.append(p.name())
    return [Statement("GLOBAL", lambda m: m.share(names), 0.5)]


def _catch(p: ModernParser) -> list[Statement]:
    return [Statement("CATCH", _jump, 0.3, block="CATCH")]


def _option(p: ModernParser) -> list[Statement]:
    p.need("MODERN")
    return [Statement("OPTION", _nothing, 0.1)]


def _asm(p: ModernParser) -> list[Statement]:
    if p.name() not in p.names.code_names:
        raise p.fail()  # there is no ENDASM
    return [Statement("ASM", _nothing, 0.1)]


def _changing(name: str, act: Callable[..., None], count: int) -> Reader:
    """A statement about a list or dictionary, with ``count`` values after it."""

    def read(p: ModernParser) -> list[Statement]:
        values = [p.value()]
        for _ in range(count):
            p.need(",")
            values.append(p.value())
        run: Run = lambda m: act(*[value(m) for value in values])
        return [Statement(name, run, 1.5)]

    return read


def _pause(p: ModernParser) -> list[Statement]:
    time = p.number()
    return [Statement("PAUSE", lambda m: m.pause(time(m)), 1.0)]


def _input(p: ModernParser) -> list[Statement]:
    """INPUT "WHO";NAME$ asks before it waits."""
    prompt = p._quoted() if p.peek() == '"' else None
    if prompt and not p.take(";"):
        p.need(",")
    read = read_input(p)

    def act(m: Machine) -> None:
        if prompt and not m.prompted:
            m.write(0, prompt(m))
        read(m)

    return [Statement("INPUT", act, 1.5)]


MODERN_WORDS: dict[str, Reader] = {
    "INPUT": _input,
    "OPTION": _option,
    "ELSE": _else,
    "ELSEIF": _elseif,
    "ELIF": _elseif,
    "ENDIF": _mark("ENDIF"),
    "WHILE": _while,
    "WEND": _mark("WEND", _jump),
    "ENDWHILE": _mark("WEND", _jump),
    "REPEAT": _mark("REPEAT"),
    "UNTIL": _until,
    "DO": _mark("DO"),
    "LOOP": _mark("LOOP", _jump),
    "EXIT": _leave_loop("EXIT"),
    "CONTINUE": _leave_loop("CONTINUE"),
    "FOR": _for,
    "NEXT": _next,
    "FUNC": _routine("FUNC"),
    "PROC": _routine("PROC"),
    "ENDFUNC": _end_routine("ENDFUNC"),
    "ENDPROC": _end_routine("ENDPROC"),
    "RETURN": _return,
    "GLOBAL": _global,
    "TRY": _mark("TRY"),
    "CATCH": _catch,
    "ENDTRY": _mark("ENDTRY"),
    "ASM": _asm,
    "ENDASM": lambda p: [Statement("ENDASM", _nothing, 0.1)],
    "APPEND": _changing("APPEND", add_item, 1),
    "INSERT": _changing("INSERT", lambda a, at, v: add_item(a, v, at), 2),
    "REMOVE": _changing("REMOVE", remove_item, 1),
    "SORT": _changing("SORT", sort_list, 0),
    "PAUSE": _pause,
}
ModernParser.words = MODERN_WORDS
