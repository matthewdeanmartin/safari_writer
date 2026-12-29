# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""What a variable of modern BASIC can hold: numbers, strings, lists and dictionaries."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from safari_basic.engine.numbers import (
    ONE,
    ZERO,
    BasicError,
    MixedTypes,
    show_number,
    to_int,
)

if TYPE_CHECKING:
    from safari_basic.engine.machine import Machine

__all__ = [
    "FUNCTIONS",
    "MOST",
    "FreeText",
    "Scope",
    "Value",
    "add_item",
    "as_items",
    "as_list",
    "as_number",
    "as_text",
    "get_item",
    "put_item",
    "remove_item",
    "show_value",
    "sort_list",
    "truth",
]

Value = Any  # Decimal, str, list[Value] or dict[Decimal | str, Value]
MOST = 65535  # letters in a string, and items in a list


def _kind(value: Value) -> str:
    if isinstance(value, Decimal):
        return "a number"
    if isinstance(value, str):
        return "a string"
    return "a list" if isinstance(value, list) else "a dictionary"


def as_number(value: Value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    raise MixedTypes(f"This needs a number, not {_kind(value)}")


def as_text(value: Value) -> str:
    if isinstance(value, str):
        return value
    raise MixedTypes(f"This needs a string, not {_kind(value)}")


def truth(value: Value) -> bool:
    return bool(as_number(value))


def as_list(value: Value) -> list[Value]:
    if isinstance(value, list):
        return value
    raise MixedTypes(f"This needs a list, not {_kind(value)}. Begin with A = []")


def as_items(value: Value) -> list[Value]:
    """What FOR EACH goes through."""
    if isinstance(value, Decimal):
        raise MixedTypes("FOR EACH needs a list, a dictionary or a string")
    return list(value)


def show_value(value: Value, inside: int = 0) -> str:
    """As PRINT writes it. Strings in a list keep their quotes."""
    if isinstance(value, Decimal):
        return show_number(value)
    if isinstance(value, str):
        return f'"{value}"' if inside else value
    if inside > 4:
        return "[...]"  # perhaps a list that has itself in it
    if isinstance(value, list):
        return "[" + ", ".join(show_value(item, inside + 1) for item in value) + "]"
    pairs = [
        f"{show_value(key, inside + 1)}: {show_value(item, inside + 1)}"
        for key, item in value.items()
    ]
    return "[" + (", ".join(pairs) or ":") + "]"


# -- items -------------------------------------------------------------------


def _place(items: list[Value], at: Value, extra: int = 0) -> int:
    number = as_number(at)
    if number < 0 or (place := to_int(number)) >= len(items) + extra:
        size = len(items)
        about = f"0 to {size - 1}" if size else "nothing in it yet"
        raise BasicError(9, f"No item {show_number(number)}: the list has {about}")
    return place


def _key(value: Value) -> Decimal | str:
    if isinstance(value, (Decimal, str)):
        return value
    raise MixedTypes(f"A key is a string or a number, not {_kind(value)}")


def get_item(holder: Value, at: Value) -> Value:
    if isinstance(holder, list):
        return holder[_place(holder, at)]
    if isinstance(holder, dict):
        if _key(at) not in holder:
            raise BasicError(9, f"There is no {show_value(at, 1)} in the dictionary")
        return holder[at]
    if isinstance(holder, str):
        raise MixedTypes("Letters of a string are A$(1,1), counted from 1")
    raise MixedTypes("[ ] needs a list or a dictionary, and this is a number")


def put_item(holder: Value, at: Value, value: Value) -> None:
    if isinstance(holder, list):
        holder[_place(holder, at)] = value
    elif isinstance(holder, dict):
        if len(holder) >= MOST:
            raise BasicError(2)
        holder[_key(at)] = value
    else:
        raise MixedTypes("[ ] needs a list or a dictionary. Begin with A = [] or [:]")


def add_item(holder: Value, value: Value, at: Value | None = None) -> None:
    items = as_list(holder)
    if len(items) >= MOST:
        raise BasicError(2)
    items.insert(len(items) if at is None else _place(items, at, 1), value)


def remove_item(holder: Value, at: Value) -> None:
    get_item(holder, at)  # explains what is wrong
    if isinstance(holder, list):
        del holder[_place(holder, at)]
    else:
        del holder[at]


def sort_list(holder: Value) -> None:
    items = as_list(holder)
    if not (
        all(isinstance(item, Decimal) for item in items)
        or all(isinstance(item, str) for item in items)
    ):
        raise BasicError(3, "SORT needs all numbers or all strings")
    items.sort()


# -- functions ---------------------------------------------------------------


def _size(value: Value) -> Decimal:
    return ZERO if isinstance(value, Decimal) else Decimal(len(value))


def _count(value: Value) -> int:
    number = as_number(value)
    return max(int(number), 0) if number < MOST else MOST


def _mid(text: Value, start: Value, size: Value | None = None) -> str:
    first = max(_count(start) - 1, 0)
    rest = as_text(text)[first:]
    return rest if size is None else rest[: _count(size)]


def _right(text: Value, size: Value) -> str:
    words = as_text(text)
    return words[max(len(words) - _count(size), 0) :]


def _in_string(text: Value, what: Value) -> Decimal:
    return Decimal(as_text(text).find(as_text(what)) + 1)


def _has(holder: Value, what: Value) -> Decimal:
    if isinstance(holder, dict):
        return ONE if _key(what) in holder else ZERO
    if isinstance(holder, str):
        return ONE if as_text(what) in holder else ZERO
    return ONE if what in as_list(holder) else ZERO


def _keys(holder: Value) -> list[Value]:
    if not isinstance(holder, dict):
        raise MixedTypes(f"KEYS needs a dictionary, not {_kind(holder)}")
    return list(holder)


def _split(text: Value, by: Value) -> list[Value]:
    words, mark = as_text(text), as_text(by)
    if not mark:
        return list(words)
    return list(words.split(mark))


def _join(items: Value, by: Value) -> str:
    made = as_text(by).join(show_value(item) for item in as_list(items))
    if len(made) > MOST:
        raise BasicError(2)
    return made


def _extreme(best: Callable[..., Value]) -> Callable[..., Value]:
    def find(*values: Value) -> Value:
        those = as_list(values[0]) if len(values) == 1 else list(values)
        if not those:
            raise BasicError(3, "There is nothing in the list")
        return best(as_number(value) for value in those)

    return find


def _letters(change: Callable[[str], str]) -> Callable[[Value], str]:
    def act(text: Value) -> str:
        return "".join(change(c) if c.isascii() else c for c in as_text(text))

    return act


# name: (fewest values, most, what it does)
FUNCTIONS: dict[str, tuple[int, int, Callable[..., Value]]] = {
    "LEFT$": (2, 2, lambda s, n: as_text(s)[: _count(n)]),
    "RIGHT$": (2, 2, _right),
    "MID$": (2, 3, _mid),
    "UPPER$": (1, 1, _letters(str.upper)),
    "LOWER$": (1, 1, _letters(str.lower)),
    "TRIM$": (1, 1, lambda s: as_text(s).strip(" ")),
    "HEX$": (1, 1, lambda n: f"{to_int(as_number(n)):X}"),
    "INSTR": (2, 2, _in_string),
    "LEN": (1, 1, _size),
    "HAS": (2, 2, _has),
    "KEYS": (1, 1, _keys),
    "COPY": (1, 1, lambda v: v.copy() if isinstance(v, (list, dict)) else v),
    "SPLIT": (2, 2, _split),
    "JOIN$": (2, 2, _join),
    "MIN": (1, 99, _extreme(min)),
    "MAX": (1, 99, _extreme(max)),
}


# -- where variables live ----------------------------------------------------


class FreeText:
    """A string without DIM: as long as it needs to be."""

    def __init__(self, machine: Machine, words: str = "") -> None:
        self.machine = machine
        self.words = words
        self._address = 0

    @property
    def address(self) -> int:
        """Machine code may look at it: then it gets a place in memory, as it is now."""
        if not self._address or not self.machine.holds(self._address, self.words):
            self._address = self.machine.put_constant(self.words)
        return self._address

    def read(self, first: int = 0, last: int = 0) -> str:
        if not first:
            return self.words
        size = len(self.words)
        if first > size or last > size:
            raise BasicError(5)
        return self.words[first - 1 : last or size]

    def write(self, first: int, last: int, text: str, whole: bool) -> None:
        """As with a DIM: A$(3)= cuts off what followed, A$(3,5)= does not."""
        if first > len(self.words) + 1:
            raise BasicError(5)
        if last:
            text = text[: last - first + 1]
        rest = "" if whole else self.words[first - 1 + len(text) :]
        made = self.words[: first - 1] + text + rest
        if len(made) > MOST:
            raise BasicError(2, "A string can have 65535 letters")
        self.words = made


class Scope(dict[str, Any]):
    """Variables of one function call. What it does not have, it sees in the main program."""

    def __init__(self, outer: dict[str, Any]) -> None:
        super().__init__()
        self.outer = outer
        self.shared: set[str] = set()

    def own(self, name: str) -> Any:
        """The variable that a change would go to, if there is one already."""
        if name in self.shared:
            return self.outer.get(name)
        return dict.get(self, name)

    def get(self, name: str, default: Any = None) -> Any:
        if name in self.shared or name not in self:
            return self.outer.get(name, default)
        return dict.__getitem__(self, name)

    def __setitem__(self, name: str, value: Any) -> None:
        if name in self.shared:
            self.outer[name] = value
        else:
            super().__setitem__(name, value)
