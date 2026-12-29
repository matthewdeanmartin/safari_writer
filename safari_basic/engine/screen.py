# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""The Atari's screen: what the operating system writes into memory.

Everything is in the Atari's memory, where programs look for it: the picture, the list that
says how to show it, the colors, the letters and the players. ``television.py`` reads all that.
"""

from __future__ import annotations

from collections.abc import Callable

from safari_basic.engine.atascii import screen_code, unicode_of
from safari_basic.engine.numbers import BasicError

__all__ = ["Screen"]

FONT = 0xE000

# mode: (picture at, list at, chip's mode, bytes in a line, lines of dots in a row, rows,
#        dots or letters across, bits for each)
_MODES = {
    0: (40000, 39968, 2, 40, 8, 24, 40, 8),
    1: (40320, 40286, 6, 20, 8, 24, 20, 8),
    2: (40560, 40536, 7, 20, 16, 12, 20, 8),
    3: (40560, 40526, 8, 10, 8, 24, 40, 2),
    4: (40320, 40266, 9, 10, 4, 48, 80, 1),
    5: (39840, 39786, 10, 20, 4, 48, 80, 2),
    6: (38880, 38786, 11, 20, 2, 96, 160, 1),
    7: (36960, 36770, 13, 40, 2, 96, 160, 2),
    8: (33104, 32848, 15, 40, 1, 192, 320, 1),
    9: (33104, 32822, 15, 40, 1, 192, 80, 4),
    10: (33104, 32822, 15, 40, 1, 192, 80, 4),
    11: (33104, 32822, 15, 40, 1, 192, 80, 4),
    12: (39840, 39808, 4, 40, 8, 24, 40, 8),
    13: (40320, 40300, 5, 40, 16, 12, 40, 8),
    14: (36960, 36674, 12, 20, 1, 192, 160, 1),
    15: (33104, 32848, 14, 40, 1, 192, 160, 2),
}
_WINDOW = 40800
_START_COLORS = (40, 202, 148, 70, 0)
_LETTERS = {0, 1, 2, 12, 13}


class Screen:
    """Drawing into memory, and showing what is there."""

    def __init__(
        self, memory: bytearray, shape: Callable[[str], bytes] | None = None
    ) -> None:
        """``shape`` gives eight bytes for a character. Without it, letters have none."""
        self.memory = memory
        self.color = 0
        self.mode = 0
        self.changed = True
        self.hardware = bytearray(32)
        self._escaped = False
        self.bells = 0
        self._stops = set(range(7, 40, 8))
        for code in range(128):
            letter = shape(unicode_of(code)) if shape else bytes(8)
            at = FONT + 8 * screen_code(code)
            memory[at : at + 8] = letter
            # A second set, for GRAPHICS 1 and 2 with POKE 756,226.
        memory[0xCC00:0xD000] = memory[FONT : FONT + 1024]

    # -- setting up ------------------------------------------------------

    def graphics(self, wanted: int) -> None:
        mode = wanted & 15
        memory = self.memory
        at, listed, chip, line, _, rows, _, _ = _MODES[mode]
        split = bool(mode) and mode not in (9, 10, 11) and not wanted & 16
        self.mode = mode
        self.color = 0
        memory[87] = mode
        memory[88], memory[89] = at & 255, at >> 8
        memory[559], memory[623] = 34, {9: 64, 10: 128, 11: 192}.get(mode, 0)
        memory[756] = FONT >> 8
        memory[752], memory[755] = 0, 2
        memory[708:713] = bytes(_START_COLORS)
        memory[704:708] = bytes(4)
        memory[84], memory[85], memory[86] = 0, memory[82] if not mode else 0, 0
        memory[90:94] = bytes(4)
        memory[656], memory[657], memory[658] = 0, memory[82], 0
        memory[660], memory[661] = _WINDOW & 255, _WINDOW >> 8
        memory[703] = 4 if split else 24
        self.hardware[:] = bytes(32)
        if not wanted & 32:
            memory[at : at + line * rows] = bytes(line * rows)
            memory[_WINDOW : _WINDOW + 160] = bytes(160)
        shown = rows - (rows // 6 if split else 0)
        program = [112, 112, 112, chip | 64, at & 255, at >> 8]
        address = at
        for _ in range(shown - 1):
            address += line
            # The chip cannot count past a 4K boundary: there it is told the address again.
            if address & 0xFFF < line and mode in (8, 9, 10, 11, 15):
                program += [chip | 64, address & 255, address >> 8]
            else:
                program.append(chip)
        if split:
            program += [66, _WINDOW & 255, _WINDOW >> 8, 2, 2, 2]
        program += [65, listed & 255, listed >> 8]
        memory[listed : listed + len(program)] = bytes(program)
        memory[560], memory[561] = listed & 255, listed >> 8
        self.changed = True

    def lowest(self) -> int:
        """The first address the screen uses."""
        return _MODES[self.mode][1]

    def write_hardware(self, at: int, value: int) -> None:
        self.hardware[at - 53248] = value
        if at == 53278:  # forget what touched what
            self.memory[53248:53264] = bytes(16)

    # -- text ------------------------------------------------------------

    def text_rows(self) -> int:
        """24, or 4 in a window, or 0 if there is only a picture."""
        if not self.mode:
            return 24
        return 4 if self.memory[703] == 4 else 0

    def cursor(self) -> tuple[int, int]:
        """Where in memory the row and column of the text cursor are kept."""
        return (656, 657) if self.mode else (84, 85)

    def column(self) -> int:
        return self.memory[self.cursor()[1]]

    def text_base(self) -> int:
        memory = self.memory
        return _WINDOW if self.mode else memory[88] + 256 * memory[89]

    def write_text(self, words: str) -> None:
        """What E: does with letters and control codes."""
        if not self.text_rows():
            return  # it would have gone to a screen without letters
        for letter in words:
            self._write_letter(ord(letter))

    def _write_letter(self, code: int) -> None:
        memory = self.memory
        rows = self.text_rows()
        row_at, column_at = self.cursor()
        if code == 0x9B:
            self._escaped = False
            memory[column_at] = memory[82]
            self._down(rows)
            return
        if not self._escaped and code in _CONTROLS:
            _CONTROLS[code](self, row_at, column_at, rows)
            return
        self._escaped = False
        row, column = min(memory[row_at], rows - 1), min(memory[column_at], 39)
        memory[self.text_base() + 40 * row + column] = screen_code(code)
        if column >= memory[83]:
            memory[column_at] = memory[82]
            self._down(rows)
        else:
            memory[column_at] = column + 1

    def _down(self, rows: int) -> None:
        """To the next row. At the bottom, everything moves up."""
        row_at = self.cursor()[0]
        if self.memory[row_at] < rows - 1:
            self.memory[row_at] += 1
            return
        base = self.text_base()
        self.memory[base : base + 40 * (rows - 1)] = self.memory[
            base + 40 : base + 40 * rows
        ]
        self.memory[base + 40 * (rows - 1) : base + 40 * rows] = bytes(40)

    def _escape(self, row_at: int, column_at: int, rows: int) -> None:
        self._escaped = True

    def _up(self, row_at: int, column_at: int, rows: int) -> None:
        self.memory[row_at] = (self.memory[row_at] - 1) % rows

    def _down_key(self, row_at: int, column_at: int, rows: int) -> None:
        self.memory[row_at] = (self.memory[row_at] + 1) % rows

    def _left(self, row_at: int, column_at: int, rows: int) -> None:
        memory = self.memory
        at_edge = memory[column_at] <= memory[82]
        memory[column_at] = memory[83] if at_edge else memory[column_at] - 1

    def _right(self, row_at: int, column_at: int, rows: int) -> None:
        memory = self.memory
        at_edge = memory[column_at] >= memory[83]
        memory[column_at] = memory[82] if at_edge else memory[column_at] + 1

    def _clear(self, row_at: int, column_at: int, rows: int) -> None:
        base = self.text_base()
        self.memory[base : base + 40 * rows] = bytes(40 * rows)
        self.memory[row_at], self.memory[column_at] = 0, self.memory[82]

    def _backspace(self, row_at: int, column_at: int, rows: int) -> None:
        memory = self.memory
        if memory[column_at] > memory[82]:
            memory[column_at] -= 1
            memory[self.text_base() + 40 * memory[row_at] + memory[column_at]] = 0

    def _tab(self, row_at: int, column_at: int, rows: int) -> None:
        after = [stop for stop in sorted(self._stops) if stop > self.memory[column_at]]
        if after:
            self.memory[column_at] = after[0]
        else:
            self.memory[column_at] = self.memory[82]
            self._down(rows)

    def _bell(self, row_at: int, column_at: int, rows: int) -> None:
        self.bells += 1

    def _delete_line(self, row_at: int, column_at: int, rows: int) -> None:
        base, row = self.text_base(), self.memory[row_at]
        rest = self.memory[base + 40 * (row + 1) : base + 40 * rows]
        self.memory[base + 40 * row : base + 40 * rows] = rest + bytes(40)
        self.memory[column_at] = self.memory[82]

    def _insert_line(self, row_at: int, column_at: int, rows: int) -> None:
        base, row = self.text_base(), self.memory[row_at]
        rest = self.memory[base + 40 * row : base + 40 * (rows - 1)]
        self.memory[base + 40 * row : base + 40 * rows] = bytes(40) + rest
        self.memory[column_at] = self.memory[82]

    def _delete_letter(self, row_at: int, column_at: int, rows: int) -> None:
        line = self.text_base() + 40 * self.memory[row_at]
        at = line + self.memory[column_at]
        self.memory[at : line + 40] = self.memory[at + 1 : line + 40] + bytes(1)

    def _insert_letter(self, row_at: int, column_at: int, rows: int) -> None:
        line = self.text_base() + 40 * self.memory[row_at]
        at = line + self.memory[column_at]
        self.memory[at : line + 40] = bytes(1) + self.memory[at : line + 39]

    # -- drawing ---------------------------------------------------------

    def position(self, x: int, y: int) -> None:
        self.memory[84] = min(y, 255)
        self.memory[85], self.memory[86] = x & 255, x >> 8

    def _here(self) -> tuple[int, int]:
        return self.memory[85] + 256 * self.memory[86], self.memory[84]

    def _find(self, x: int, y: int) -> tuple[int, int, int]:
        """The byte, the shift and the mask of a dot or letter."""
        _, _, _, line, _, rows, across, bits = _MODES[self.mode]
        split = self.mode and self.memory[703] == 4
        if x >= across or y >= rows - (rows // 6 if split else 0):
            raise BasicError(141)
        base = self.memory[88] + 256 * self.memory[89]
        per_byte = 8 // bits
        shift = 8 - bits - x % per_byte * bits
        return base + y * line + x // per_byte, shift, (1 << bits) - 1

    def _set(self, x: int, y: int, color: int) -> None:
        at, shift, mask = self._find(x, y)
        value = screen_code(color) if self.mode in _LETTERS else color & mask
        self.memory[at] = self.memory[at] & ~(mask << shift) & 255 | value << shift

    def _get(self, x: int, y: int) -> int:
        at, shift, mask = self._find(x, y)
        value = self.memory[at] >> shift & mask
        if self.mode in _LETTERS:
            low = value & 127
            low = low + 32 if low < 64 else low - 64 if low < 96 else low
            return low | value & 128
        return value

    def plot(self, x: int, y: int) -> None:
        self._set(x, y, self.color)
        self.position(x, y)
        self._remember(x, y)

    def _remember(self, x: int, y: int) -> None:
        """Where DRAWTO starts from."""
        self.memory[90] = min(y, 255)
        self.memory[91], self.memory[92] = x & 255, x >> 8

    def locate(self) -> int:
        """The dot at the cursor, which then moves on by one."""
        x, y = self._here()
        found = self._get(x, y)
        self._remember(x, y)
        across, rows = _MODES[self.mode][6], _MODES[self.mode][5]
        if x + 1 < across:
            self.position(x + 1, y)
        else:
            self.position(0 if self.mode else self.memory[82], (y + 1) % rows)
        return found

    def write_picture(self, words: str) -> None:
        """PRINT #6: letters in modes 1 and 2, dots elsewhere."""
        for letter in words:
            code = ord(letter)
            x, y = self._here()
            if code == 0x9B:
                self.position(0, y + 1)
            elif code == 125:
                _, _, _, line, _, rows, _, _ = _MODES[self.mode]
                base = self.memory[88] + 256 * self.memory[89]
                split = self.mode and self.memory[703] == 4
                size = line * (rows - (rows // 6 if split else 0))
                self.memory[base : base + size] = bytes(size)
                self.position(0, 0)
            else:
                if x >= _MODES[self.mode][6]:
                    x, y = 0, y + 1
                self._set(x, y, code)
                self._remember(x, y)
                self.position(x + 1, y)

    def _line(self, x1: int, y1: int) -> list[tuple[int, int]]:
        """The dots from the last one to here, without the first."""
        x, y = self.memory[91] + 256 * self.memory[92], self.memory[90]
        across, down = abs(x1 - x), abs(y1 - y)
        right, below = (1 if x1 > x else -1), (1 if y1 > y else -1)
        longer = max(across, down)
        a = b = longer // 2
        dots = []
        for _ in range(longer):
            a, b = a + across, b + down
            if a >= longer:
                a, x = a - longer, x + right
            if b >= longer:
                b, y = b - longer, y + below
            dots.append((x, y))
        return dots

    def draw_to(self, x: int, y: int) -> int:
        """Returns how many dots it took."""
        self._find(x, y)
        dots = self._line(x, y)
        for dot in dots:
            self._set(*dot, self.color)
        self.position(x, y)
        self._remember(x, y)
        return len(dots)

    def fill(self) -> None:
        """XIO 18: a line, and from each of its dots to the right until something is met."""
        x, y = self._here()
        self._find(x, y)
        inside, across = self.memory[765], _MODES[self.mode][6]
        for dot_x, dot_y in self._line(x, y):
            self._set(dot_x, dot_y, self.color)
            at = dot_x + 1
            while at < across and not self._get(at, dot_y):
                self._set(at, dot_y, inside)
                at += 1
        self.position(x, y)
        self._remember(x, y)


_CONTROLS = {
    27: Screen._escape,
    28: Screen._up,
    29: Screen._down_key,
    30: Screen._left,
    31: Screen._right,
    125: Screen._clear,
    126: Screen._backspace,
    127: Screen._tab,
    156: Screen._delete_line,
    157: Screen._insert_line,
    253: Screen._bell,
    254: Screen._delete_letter,
    255: Screen._insert_letter,
}
