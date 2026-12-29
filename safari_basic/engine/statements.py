# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""What each statement of Atari BASIC looks like, and does."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING

from safari_basic.engine.atascii import EOL
from safari_basic.engine.language import (
    COST,
    Number,
    Parser,
    Run,
    Statement,
    SyntaxProblem,
    Text,
)
from safari_basic.engine.numbers import ONE, BasicError, read_number, to_int

if TYPE_CHECKING:
    from safari_basic.engine.machine import Machine

__all__ = ["STATEMENT_READERS", "read_input"]


def _simple(act: Run) -> Callable[[Parser], Run]:
    """A statement that is only a word."""
    return lambda p: act


def _numbers(
    count: int, act: Callable[..., None], least: int = -1
) -> Callable[[Parser], Run]:
    """A statement followed by numbers with commas between them."""
    least = count if least < 0 else least

    def read(p: Parser) -> Run:
        values: list[Number] = []
        if least or not p.done():
            values.append(p.number())
        while len(values) < count and p.take(","):
            values.append(p.number())
        if len(values) < least:
            raise p.fail()
        return lambda m: act(m, *(to_int(value(m)) for value in values))

    return read


def _channel(p: Parser, usual: int | None = None) -> Callable[[Machine], int]:
    number = p.channel()
    if number is None:
        if usual is None:
            raise p.fail()
        return lambda m: usual
    return lambda m: to_int(number(m))


# -- text and data -----------------------------------------------------------


def _rem(p: Parser) -> Statement:
    p.at = len(p.text)
    return Statement("REM", lambda m: None, COST["REM"])


def _data(p: Parser) -> Statement:
    words = p.text[p.at :].lstrip(" ")
    p.at = len(p.text)
    return Statement("DATA", lambda m: None, COST["DATA"], data=words)


def _print(p: Parser, usual: int = 0) -> Run:
    channel = _channel(p, usual)
    if p.peek() in (",", ";") and p.peek():
        p.at += 1
    pieces: list[Text | str] = []
    while not p.done():
        if (mark := p.peek()) in (",", ";"):
            p.at += 1
            pieces.append(mark)
        else:
            pieces.append(p.piece())
    open_end = bool(pieces) and isinstance(pieces[-1], str)

    def act(m: Machine) -> None:
        to = channel(m)
        column = 0
        for piece in pieces:
            if piece == ";":
                continue
            if isinstance(
                piece, str
            ):  # a comma: the next column of ten, two spaces off
                gap = 10 - column % 10
                words = " " * (gap if gap > 1 else gap + 10)
            else:
                words = piece(m)
            column += len(words)
            m.write(to, words)
        if not open_end:
            m.write(to, EOL)

    return act


def read_input(p: Parser) -> Run:
    channel = _channel(p, 0)
    if p.peek() in (",", ";") and p.peek():
        p.at += 1
    places = [_place(p)]
    while p.take(","):
        places.append(_place(p))

    def act(m: Machine) -> None:
        # Everything is read before anything is set: waiting starts the statement again.
        source = channel(m)
        needed = places[:]
        found: list[tuple[Callable[[Machine, str], None], str]] = []
        lines = 0
        while needed:
            line = m.read_line(source, lines)
            lines += 1
            rest: str | None = line
            while needed and rest is not None:
                is_text, put = needed.pop(0)
                if is_text:
                    found.append((put, rest))
                    rest = None
                else:
                    word, comma, more = rest.partition(",")
                    found.append((put, word))
                    rest = more if comma else None
        m.lines_used()
        for put, words in found:
            put(m, words)

    return act


def _place(p: Parser) -> tuple[bool, Callable[[Machine, str], None]]:
    """A variable for INPUT and READ, and whether it takes a whole line."""
    if p._text_ahead():
        part = p._part()
        return True, lambda m, words: m.assign(part, lambda _: words, None)
    put = p.number_place()
    anything = p.anything

    def put_number(m: Machine, words: str) -> None:
        clean = words.strip(" ")
        sign = -1 if clean[:1] == "-" else 1
        clean = clean[1:].lstrip(" ") if clean[:1] in ("+", "-") else clean
        found = read_number(clean.upper())
        if found is None or clean[found[1] :].strip(" "):
            if anything:
                m.put_words(put, words)
                return
            raise BasicError(8)
        put(m, found[0] * sign)

    return False, put_number


def _read(p: Parser) -> Run:
    places = [_place(p)]
    while p.take(","):
        places.append(_place(p))

    def act(m: Machine) -> None:
        for _, put in places:
            put(m, m.next_data())

    return act


def _restore(p: Parser) -> Run:
    line = None if p.done() else p.number()
    return lambda m: m.restore(to_int(line(m)) if line else 0)


def _dim(p: Parser) -> Run:
    makers: list[Run] = []
    while True:
        name = p.name()
        first, second = p._indexes()
        makers.append(_dim_one(name, first, second))
        if not p.take(","):
            break

    def act(m: Machine) -> None:
        for make in makers:
            make(m)

    return act


def _dim_one(name: str, first: Number, second: Number | None) -> Run:
    if name.endswith("$"):
        if second:
            raise SyntaxProblem(0)
        return lambda m: m.dim_text(name, to_int(first(m)))
    return lambda m: m.dim(
        name, to_int(first(m)), to_int(second(m)) if second else None
    )


# -- where to go next --------------------------------------------------------


def _goto(p: Parser) -> Run:
    line = p.number()
    return lambda m: m.goto(line(m))


def _gosub(p: Parser) -> Run:
    line = p.number()

    def act(m: Machine) -> None:
        m.push_return()
        m.goto(line(m))

    return act


def _on(p: Parser) -> Run:
    which = p.number()
    back = False
    if p.take("GOSUB"):
        back = True
    elif not p.take("GOTO"):
        raise p.fail()
    lines = [p.number()]
    while p.take(","):
        lines.append(p.number())

    def act(m: Machine) -> None:
        at = to_int(which(m))
        if at > 255:
            raise BasicError(3)
        if 1 <= at <= len(lines):
            if back:
                m.push_return()
            m.goto(lines[at - 1](m))

    return act


def _for(p: Parser) -> Run:
    name = p.name()
    if name.endswith("$"):
        raise p.fail()
    p.need("=")
    start = p.number()
    p.need("TO")
    end = p.number()
    step = p.number() if p.take("STEP") else None

    def act(m: Machine) -> None:
        m.numbers[name] = start(m)
        m.push_loop(name, end(m), step(m) if step else ONE)

    return act


def _next(p: Parser) -> Run:
    name = p.name()
    return lambda m: m.next_loop(name)


def _trap(p: Parser) -> Run:
    line = p.number()

    def act(m: Machine) -> None:
        at = to_int(line(m))
        m.trap = at if at < 32768 else None

    return act


def _run(p: Parser) -> Run:
    name = None if p.done() else p.string()
    return lambda m: m.run_command(name(m) if name else None)


# -- channels ----------------------------------------------------------------


def _open(p: Parser) -> Run:
    channel = _channel(p)
    p.need(",")
    mode = p.number()
    p.need(",")
    extra = p.number()
    p.need(",")
    name = p.string()
    return lambda m: m.open(channel(m), to_int(mode(m)), to_int(extra(m)), name(m))


def _close(p: Parser) -> Run:
    channel = _channel(p)
    return lambda m: m.close(channel(m))


def _put(p: Parser) -> Run:
    channel = _channel(p)
    if not p.take(","):
        p.need(";")
    value = p.number()
    return lambda m: m.write(channel(m), chr(to_int(value(m)) & 255))


def _get(p: Parser) -> Run:
    channel = _channel(p)
    if not p.take(","):
        p.need(";")
    place = p.number_place()
    return lambda m: place(m, Decimal(m.read_byte(channel(m))))


def _status(p: Parser) -> Run:
    channel = _channel(p)
    p.need(",")
    place = p.number_place()
    return lambda m: place(m, Decimal(m.status(channel(m))))


def _note(p: Parser) -> Run:
    channel = _channel(p)
    p.need(",")
    sector = p.number_place()
    p.need(",")
    byte = p.number_place()

    def act(m: Machine) -> None:
        at = m.place_in_file(channel(m))
        sector(m, Decimal(at // 125))
        byte(m, Decimal(at % 125))

    return act


def _point(p: Parser) -> Run:
    channel = _channel(p)
    p.need(",")
    sector = p.number()
    p.need(",")
    byte = p.number()
    return lambda m: m.go_in_file(channel(m), to_int(sector(m)) * 125 + to_int(byte(m)))


def _xio(p: Parser) -> Run:
    what = p.number()
    p.need(",")
    channel = _channel(p)
    p.need(",")
    one = p.number()
    p.need(",")
    two = p.number()
    p.need(",")
    name = p.string()
    return lambda m: m.xio(
        to_int(what(m)), channel(m), to_int(one(m)), to_int(two(m)), name(m)
    )


# -- screen and sound --------------------------------------------------------


def _locate(p: Parser) -> Run:
    x = p.number()
    p.need(",")
    y = p.number()
    p.need(",")
    place = p.number_place()

    def act(m: Machine) -> None:
        m.screen.position(to_int(x(m)), to_int(y(m)))
        place(m, Decimal(m.screen.locate()))

    return act


def _color(p: Parser) -> Run:
    value = p.number()

    def act(m: Machine) -> None:
        m.screen.color = to_int(value(m)) & 255

    return act


def _position(p: Parser) -> Run:
    x = p.number()
    p.need(",")
    y = p.number()
    return lambda m: m.screen.position(to_int(x(m)), to_int(y(m)))


# -- working on the program --------------------------------------------------


def _list(p: Parser) -> Run:
    name: Text = lambda m: ""
    named = not p.done() and p._text_ahead()
    if named:
        name = p.string()
    first = last = None
    if not named or p.take(","):
        first = None if p.done() else p.number()
        last = p.number() if p.take(",") else first

    def act(m: Machine) -> None:
        low = to_int(first(m)) if first else 0
        high = to_int(last(m)) if last else 32767
        m.list_program(name(m) if named else None, low, high)

    return act


def _named(act: Callable[[Machine, str], None]) -> Callable[[Parser], Run]:
    def read(p: Parser) -> Run:
        name = p.string()
        return lambda m: act(m, name(m))

    return read


def _clr(m: Machine) -> None:
    m.clear_variables()


def _angle(m: Machine, degrees: bool) -> None:
    m.set_degrees(degrees)


STATEMENT_READERS: dict[str, Callable[[Parser], Run | Statement]] = {
    "REM": _rem,
    "DATA": _data,
    "PRINT": _print,
    "LPRINT": lambda p: _print(p, usual=-1),
    "INPUT": read_input,
    "READ": _read,
    "RESTORE": _restore,
    "LET": lambda p: p._let(),
    "DIM": _dim,
    "CLR": _simple(_clr),
    "DEG": _simple(lambda m: _angle(m, True)),
    "RAD": _simple(lambda m: _angle(m, False)),
    "GOTO": _goto,
    "GOSUB": _gosub,
    "RETURN": _simple(lambda m: m.return_()),
    "POP": _simple(lambda m: m.pop()),
    "ON": _on,
    "FOR": _for,
    "NEXT": _next,
    "TRAP": _trap,
    "END": _simple(lambda m: m.end()),
    "STOP": _simple(lambda m: m.stop()),
    "CONT": _simple(lambda m: m.continue_()),
    "RUN": _run,
    "NEW": _simple(lambda m: m.new()),
    "BYE": _simple(lambda m: m.leave()),
    "DOS": _simple(lambda m: m.leave()),
    "POKE": _numbers(2, lambda m, at, value: m.poke(at, value & 255)),
    "OPEN": _open,
    "CLOSE": _close,
    "PUT": _put,
    "GET": _get,
    "STATUS": _status,
    "NOTE": _note,
    "POINT": _point,
    "XIO": _xio,
    "GRAPHICS": _numbers(1, lambda m, mode: m.graphics(mode)),
    "COLOR": _color,
    "PLOT": _numbers(2, lambda m, x, y: m.screen.plot(x, y)),
    "DRAWTO": _numbers(2, lambda m, x, y: m.draw_to(x, y)),
    "POSITION": _position,
    "LOCATE": _locate,
    "SETCOLOR": _numbers(
        3, lambda m, which, hue, light: m.set_color(which, hue, light)
    ),
    "SOUND": _numbers(4, lambda m, *how: m.sound(*how)),
    "LIST": _list,
    "SAVE": _named(lambda m, name: m.save_program(name)),
    "LOAD": _named(lambda m, name: m.load_program(name)),
    "ENTER": _named(lambda m, name: m.enter_program(name)),
    "CSAVE": _simple(lambda m: m.save_program("C:")),
    "CLOAD": _simple(lambda m: m.load_program("C:")),
}
