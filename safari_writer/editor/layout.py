"""Map logical buffer lines to screen rows. No Textual imports.

A logical line is laid out into one or more *visual rows*. With a wrap
width, rows break after spaces (or mid-word when a word is wider than the
row); without one, the line is a single row and the view scrolls
horizontally.

Every character has a cell width: tabs expand to the next tab stop, wide
characters (CJK, most emoji) take two cells, and formatting codes take the
width of their glyph (``"→→"`` is two cells). Columns are character indexes
into the logical line; ``x`` is a cell offset inside a visual row.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from rich.cells import cell_len

__all__ = ["LineLayout", "VisualRow", "display_text", "layout_line"]

DEFAULT_TAB_SIZE = 8


@dataclass(frozen=True)
class VisualRow:
    """Characters ``start..end`` of the logical line, drawn on one screen row."""

    start: int
    end: int
    width: int  # cells used by the row's characters


@dataclass(frozen=True)
class LineLayout:
    """Layout of one logical line."""

    text: str
    rows: tuple[VisualRow, ...]
    xs: tuple[int, ...]  # x (cells from row start) of each character
    widths: tuple[int, ...]  # cell width of each character
    glyphs: tuple[str, ...]  # what to draw for each character (len == width in cells)

    @property
    def width(self) -> int:
        """Widest row, in cells (the line's horizontal extent)."""
        return max((row.width for row in self.rows), default=0)

    def row_of(self, col: int) -> int:
        """Index of the visual row the cursor is on at ``col``.

        A column on a row boundary belongs to the later row (the cursor sits
        at the start of the next row); the end of the line belongs to the last
        row.
        """
        for i, row in enumerate(self.rows):
            if col < row.end or i == len(self.rows) - 1:
                if col >= row.start:
                    return i
        return len(self.rows) - 1

    def x_of(self, col: int) -> int:
        """Cell offset of ``col`` inside its visual row."""
        row = self.rows[self.row_of(col)]
        if col < row.end:
            return self.xs[col]
        return row.width

    def col_at(self, row_index: int, x: int) -> int:
        """Column nearest to cell ``x`` on visual row ``row_index``.

        Used for moving up/down and for mouse clicks. Past the end of a row
        that wraps, returns its last character, so the cursor stays on that
        row instead of jumping to the start of the next one.
        """
        row_index = min(max(row_index, 0), len(self.rows) - 1)
        row = self.rows[row_index]
        for col in range(row.start, row.end):
            if x < self.xs[col] + self.widths[col]:
                return col
        is_last = row_index == len(self.rows) - 1
        if is_last or row.end == row.start:
            return row.end
        return row.end - 1


def display_text(ch: str, x: int, glyphs: Mapping[str, str], tab_size: int) -> str:
    """What to draw for ``ch`` when it starts at cell ``x``."""
    if ch == "\t":
        return " " * (tab_size - x % tab_size)
    glyph = glyphs.get(ch)
    if glyph is not None:
        return glyph
    if ch < " " or ch == "\x7f":
        # Other control characters: show a visible placeholder, never raw.
        return "?"
    return ch


def layout_line(
    text: str,
    wrap_width: int | None,
    glyphs: Mapping[str, str],
    tab_size: int = DEFAULT_TAB_SIZE,
) -> LineLayout:
    """Lay ``text`` out into visual rows.

    ``wrap_width`` of ``None`` (or less than 1) means no wrapping.
    """
    wrap = wrap_width if wrap_width is not None and wrap_width > 0 else None
    rows: list[VisualRow] = []
    xs: list[int] = []
    widths: list[int] = []
    shown: list[str] = []

    row_start = 0
    x = 0
    break_at = -1  # index just after the last space in the current row

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        glyph = display_text(ch, x, glyphs, tab_size)
        w = cell_len(glyph)
        if wrap is not None and x + w > wrap and i > row_start and not ch.isspace():
            # Doesn't fit: break after the last space, else mid-word.
            cut = break_at if break_at > row_start else i
            rows.append(VisualRow(row_start, cut, xs[cut - 1] + widths[cut - 1]))
            # Re-lay the characters that moved to the new row.
            del xs[cut:], widths[cut:], shown[cut:]
            row_start = cut
            x = 0
            break_at = -1
            i = cut
            continue
        xs.append(x)
        widths.append(w)
        shown.append(glyph)
        x += w
        i += 1
        if ch == " ":
            break_at = i

    last_width = x
    rows.append(VisualRow(row_start, n, last_width))
    if wrap is not None and n and last_width >= wrap:
        # A full last row leaves no cell for the end-of-line cursor; give it
        # an empty row of its own.
        rows.append(VisualRow(n, n, 0))
    return LineLayout(
        text=text,
        rows=tuple(rows),
        xs=tuple(xs),
        widths=tuple(widths),
        glyphs=tuple(shown),
    )
