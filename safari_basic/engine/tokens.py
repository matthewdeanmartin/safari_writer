# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""Reading programs that were kept with SAVE, which stores numbers in place of words.

A file is seven addresses, the names of the variables, their values, and the lines. Each
word of a line is a byte: a statement, an operator, a variable (128 and up), a number (14
and six bytes) or a string (15, its length, and its letters).
"""

from __future__ import annotations

from decimal import Decimal

from safari_basic.engine.numbers import show_number

__all__ = ["is_saved", "read_saved"]

STATEMENTS = (
    "REM DATA INPUT COLOR LIST ENTER LET IF FOR NEXT GOTO GO_TO GOSUB TRAP BYE CONT COM "
    "CLOSE CLR DEG DIM END NEW OPEN LOAD SAVE STATUS NOTE POINT XIO ON POKE PRINT RAD READ "
    "RESTORE RETURN RUN STOP POP ? GET PUT GRAPHICS PLOT POSITION DOS DRAWTO SETCOLOR "
    "LOCATE SOUND LPRINT CSAVE CLOAD"
).split()
_IMPLIED_LET, _BAD_LINE = 54, 55
_FIRST_OPERATOR = 0x12
OPERATORS = (
    ", $ : ; EOL _GOTO_ _GOSUB_ _TO_ _STEP_ _THEN_ # <= <> >= < > = ^ * + - / _NOT_ _OR_ "
    "_AND_ ( ) = = <= <> >= < > = + - ( ( ( ( ( , STR$ CHR$ USR ASC VAL LEN ADR ATN COS PEEK "
    "SIN RND FRE EXP LOG CLOG SQR SGN ABS INT PADDLE STICK PTRIG STRIG"
).split()
_END_OF_LINE = 0x16


def is_saved(raw: bytes) -> bool:
    return len(raw) > 14 and raw[0] == raw[1] == 0


def _word(raw: bytes, at: int) -> int:
    return raw[at] + 256 * raw[at + 1]


def _constant(raw: bytes) -> str:
    """Six bytes: sign and exponent, then five pairs of decimal digits."""
    if not raw[0]:
        return "0"
    digits = "".join(f"{byte >> 4}{byte & 15}" for byte in raw[1:])
    value = Decimal(int(digits)).scaleb(2 * ((raw[0] & 127) - 64 - 4))
    return show_number(-value if raw[0] & 128 else value)


def read_saved(raw: bytes) -> list[str]:
    """The listing of a saved program. Raises ValueError if it makes no sense."""
    try:
        return _read(raw)
    except (IndexError, ArithmeticError, ValueError) as error:
        raise ValueError("this is not a saved Atari BASIC program") from error


def _read(raw: bytes) -> list[str]:
    names_at, values_at, lines_at = (_word(raw, at) for at in (2, 6, 8))
    shift = 14 - names_at  # the file holds memory from the names on
    names = _names(raw, names_at + shift, values_at + shift)
    lines, at = [], lines_at + shift
    while at + 3 <= len(raw):
        number, length = _word(raw, at), raw[at + 2]
        if number > 32767 or length < 5:
            break  # the line for direct commands comes last
        lines.append(f"{number} " + _line(raw[at : at + length], names))
        at += length
    if not lines:
        raise ValueError("no lines")
    return lines


def _names(raw: bytes, at: int, end: int) -> list[str]:
    """Names end with their last letter inverse."""
    names, name = [], ""
    while at < end and raw[at]:
        name += chr(raw[at] & 127)
        if raw[at] & 128:
            names.append(name)
            name = ""
        at += 1
    return names


def _line(line: bytes, names: list[str]) -> str:
    out, at = "", 3
    while at < len(line):
        end, kind, at = line[at], line[at + 1], at + 2
        if kind in (0, 1, _BAD_LINE):  # REM, DATA and wrong lines are kept as typed
            word = "ERROR- " if kind == _BAD_LINE else STATEMENTS[kind] + " "
            return out + word + line[at:].decode("latin-1").removesuffix("\x9b")
        if kind != _IMPLIED_LET:
            out += STATEMENTS[kind].replace("_", " ") + " "
        while at < end:
            code, at = line[at], at + 1
            if code == 0x0E:
                out += _constant(line[at : at + 6])
                at += 6
            elif code == 0x0F:
                size = line[at]
                out += '"' + line[at + 1 : at + 1 + size].decode("latin-1") + '"'
                at += 1 + size
            elif code >= 128:
                name = names[code - 128]
                # The operator after an array's name brings its own bracket.
                out += name.removesuffix("(")
            elif code != _END_OF_LINE:
                out += OPERATORS[code - _FIRST_OPERATOR].replace("_", " ")
    return out.rstrip(" ") if not out.endswith('"') else out
