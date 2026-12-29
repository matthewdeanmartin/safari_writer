# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""The Atari's own character set, and program files in it.

Inside the interpreter a character is ``chr(0)`` to ``chr(255)``: its ATASCII code. 128 and
up are the inverse ones. Here they become Unicode and back.
"""

from __future__ import annotations

__all__ = [
    "EOL",
    "from_unicode",
    "read_listing",
    "screen_code",
    "to_unicode",
    "unicode_of",
]

EOL = "\x9b"
# Inverse letters are characters of their own, the same ones as in safari_ui's font.
_INVERSE = 0xF0000


def _inverse(char: str) -> str:
    return chr(ord(char) + _INVERSE)


_GRAPHICS = "♥├🮇┘┤┐╱╲◢▗◣▝▘🮂▂▖♣┌─┼●▄▎┬┴▌└␛↑↓←→"
_OTHERS = {96: "♦", 123: "♠", 125: "↰", 126: "◀", 127: "▶"}


def unicode_of(code: int) -> str:
    """The Unicode character with the shape of an ATASCII code, inverse or not."""
    code &= 127
    if code < 32:
        return _GRAPHICS[code]
    return _OTHERS.get(code, chr(code))


_FROM = {unicode_of(code): chr(code) for code in range(128)}
_FROM |= {_inverse(unicode_of(code)): chr(code + 128) for code in range(128)}
_SHOWN = [unicode_of(code) for code in range(128)]
_SHOWN += [_inverse(shape) for shape in _SHOWN]
_FROM |= {"“": '"', "”": '"', "‘": "'", "’": "'", "\t": " "}


def to_unicode(text: str) -> str:
    """For showing in an editor. The end-of-line code becomes a new line."""
    return "".join("\n" if c == EOL else _SHOWN[ord(c)] for c in text)


def from_unicode(text: str) -> str:
    """For typing in. What the Atari does not have becomes a question mark."""
    return "".join(EOL if c == "\n" else _FROM.get(c, "?") for c in text)


def screen_code(code: int) -> int:
    """The number a character has in screen memory."""
    low = code & 127
    if low < 32:
        low += 64
    elif low < 96:
        low -= 32
    return low | code & 128


def read_listing(raw: bytes) -> list[str]:
    """The lines of a listing, whether it came from an Atari or was typed since."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:  # as every file with an Atari end of line is
        text = raw.decode("latin-1")
        if EOL in text:
            return text.rstrip(EOL).split(EOL)
        return text.replace("\r\n", "\n").rstrip("\n").split("\n")
    if EOL in text:  # Atari text that some tool took for Latin-1 and made into UTF-8
        kept = "".join(c if ord(c) < 256 else from_unicode(c) for c in text)
        return kept.rstrip(EOL).split(EOL)
    text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return [from_unicode(line) for line in text.split("\n")]
