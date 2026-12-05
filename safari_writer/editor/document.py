"""Editing operations on a Safari Writer buffer. No Textual imports.

``AppState.buffer`` is a list of *logical lines*: in ``.sfw`` documents and
prose each one is a paragraph (it ends where the user pressed Return); in
code it is an ordinary line. Wrapping is done only on screen (see
``safari_writer.editor.layout``), so these operations never insert line
breaks except for Enter and multi-line inserts.

Every method works on ``state.buffer``, ``state.cursor_row`` and
``state.cursor_col`` in place. Methods that change text set
``state.modified``. Undo is recorded by the caller (see
``safari_writer.editor.undo``), not here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from safari_writer.state import AppState

__all__ = [
    "Document",
    "find_in_line",
    "from_flat",
    "replace_all_in_line_from",
    "selection_range",
    "to_flat",
]

Pos = tuple[int, int]


# ---------------------------------------------------------------------------
# Position helpers
# ---------------------------------------------------------------------------


def to_flat(buffer: list[str], row: int, col: int) -> int:
    """Convert (row, col) to a flat character position in the joined buffer."""
    return sum(len(buffer[r]) + 1 for r in range(row)) + col


def from_flat(buffer: list[str], pos: int) -> Pos:
    """Convert a flat position back to (row, col)."""
    for i, line in enumerate(buffer):
        if pos <= len(line):
            return i, pos
        pos -= len(line) + 1
    last = len(buffer) - 1
    return last, len(buffer[last])


def selection_range(anchor: Pos, cursor: Pos) -> tuple[Pos, Pos]:
    """Return (start, end) in document order."""
    return (anchor, cursor) if anchor <= cursor else (cursor, anchor)


# ---------------------------------------------------------------------------
# Search helpers ("?" matches any one character)
# ---------------------------------------------------------------------------


def find_in_line(line: str, needle: str, start: int = 0) -> int:
    """Find needle in line starting from ``start``; ``?`` is a wildcard."""
    if "?" not in needle:
        return line.find(needle, start)
    nl, nn = len(line), len(needle)
    for i in range(start, nl - nn + 1):
        if all(needle[j] == "?" or line[i + j] == needle[j] for j in range(nn)):
            return i
    return -1


def replace_all_in_line_from(
    line: str, needle: str, repl: str, start: int
) -> tuple[str, int]:
    """Replace every match from ``start`` on, handling wildcards. Returns (line, count)."""
    nn = len(needle)
    parts = [line[:start]]
    count = 0
    i = start
    while i <= len(line) - nn:
        if all(needle[j] == "?" or line[i + j] == needle[j] for j in range(nn)):
            parts.append(repl)
            i += nn
            count += 1
        else:
            parts.append(line[i])
            i += 1
    parts.append(line[i:])
    return "".join(parts), count


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


class Document:
    """Text operations on an :class:`AppState`'s buffer, cursor and selection."""

    def __init__(self, state: AppState) -> None:
        self.state = state

    # -- cursor ------------------------------------------------------------

    @property
    def cursor(self) -> Pos:
        return self.state.cursor_row, self.state.cursor_col

    def set_cursor(self, row: int, col: int) -> None:
        """Move the cursor, clamped to the buffer."""
        s = self.state
        if not s.buffer:
            s.buffer.append("")
        s.cursor_row = min(max(row, 0), len(s.buffer) - 1)
        s.cursor_col = min(max(col, 0), len(s.buffer[s.cursor_row]))

    def clamp_cursor(self) -> None:
        self.set_cursor(self.state.cursor_row, self.state.cursor_col)

    # -- selection -----------------------------------------------------------

    def has_selection(self) -> bool:
        s = self.state
        return s.selection_anchor is not None and s.selection_anchor != self.cursor

    def clear_selection(self) -> None:
        self.state.selection_anchor = None

    def begin_selection(self) -> None:
        """Anchor a selection at the cursor unless one is already anchored."""
        if self.state.selection_anchor is None:
            self.state.selection_anchor = self.cursor

    def selection(self) -> tuple[Pos, Pos] | None:
        """Return the selected range in document order, or None."""
        anchor = self.state.selection_anchor
        if anchor is None or anchor == self.cursor:
            return None
        return selection_range(anchor, self.cursor)

    def selected_text(self) -> str:
        """Return the selected text with newlines between lines."""
        sel = self.selection()
        if sel is None:
            return ""
        (sr, sc), (er, ec) = sel
        buf = self.state.buffer
        if sr == er:
            return buf[sr][sc:ec]
        return "\n".join([buf[sr][sc:], *buf[sr + 1 : er], buf[er][:ec]])

    def delete_selection(self) -> bool:
        """Delete the selection, leaving the cursor at its start."""
        sel = self.selection()
        if sel is None:
            return False
        (sr, sc), (er, ec) = sel
        s = self.state
        s.buffer[sr : er + 1] = [s.buffer[sr][:sc] + s.buffer[er][ec:]]
        s.cursor_row, s.cursor_col = sr, sc
        s.selection_anchor = None
        s.modified = True
        return True

    # -- typing and inserting ----------------------------------------------

    def type_char(self, ch: str) -> None:
        """Type one character, honouring Caps and Insert/Type-over modes."""
        s = self.state
        if s.caps_mode:
            ch = ch.upper()
        row, col = s.cursor_row, s.cursor_col
        line = s.buffer[row]
        if s.insert_mode:
            s.buffer[row] = line[:col] + ch + line[col:]
        else:
            s.buffer[row] = line[:col] + ch + line[col + 1 :]
        s.cursor_col += 1
        s.modified = True

    def insert_text(self, text: str) -> None:
        """Insert text (possibly multi-line) at the cursor; cursor ends after it."""
        if not text:
            return
        s = self.state
        row, col = s.cursor_row, s.cursor_col
        line = s.buffer[row]
        pieces = text.split("\n")
        if len(pieces) == 1:
            s.buffer[row] = line[:col] + text + line[col:]
            s.cursor_col = col + len(text)
        else:
            new_lines = [line[:col] + pieces[0], *pieces[1:-1], pieces[-1] + line[col:]]
            s.buffer[row : row + 1] = new_lines
            s.cursor_row = row + len(pieces) - 1
            s.cursor_col = len(pieces[-1])
        s.modified = True

    def insert_newline(self) -> None:
        """Split the line at the cursor (Enter)."""
        self.insert_text("\n")

    def insert_line_above(self, text: str) -> None:
        """Insert a whole line above the cursor's line; cursor moves to column 0 below it."""
        s = self.state
        s.buffer.insert(s.cursor_row, text)
        s.cursor_row += 1
        s.cursor_col = 0
        s.modified = True

    def tab_forward(self, tab_stops: set[int]) -> None:
        """Move to the next tab stop, inserting spaces in Insert mode."""
        s = self.state
        col = s.cursor_col
        next_stop = min((t for t in tab_stops if t > col), default=col + 1)
        if s.insert_mode:
            self.insert_text(" " * (next_stop - col))
        else:
            s.cursor_col = min(next_stop, len(s.buffer[s.cursor_row]))

    # -- deleting ----------------------------------------------------------

    def backspace(self) -> None:
        s = self.state
        row, col = s.cursor_row, s.cursor_col
        if col > 0:
            line = s.buffer[row]
            s.buffer[row] = line[: col - 1] + line[col:]
            s.cursor_col -= 1
            s.modified = True
        elif row > 0:
            prev = s.buffer[row - 1]
            s.buffer[row - 1 : row + 1] = [prev + s.buffer[row]]
            s.cursor_row -= 1
            s.cursor_col = len(prev)
            s.modified = True

    def delete_char(self) -> None:
        s = self.state
        row, col = s.cursor_row, s.cursor_col
        line = s.buffer[row]
        if col < len(line):
            s.buffer[row] = line[:col] + line[col + 1 :]
            s.modified = True
        elif row < len(s.buffer) - 1:
            s.buffer[row : row + 2] = [line + s.buffer[row + 1]]
            s.modified = True

    def delete_to_eol(self) -> None:
        """Delete from the cursor to the end of the line, remembering it for undelete."""
        s = self.state
        line = s.buffer[s.cursor_row]
        s.last_deleted_line = line[s.cursor_col :]
        s.buffer[s.cursor_row] = line[: s.cursor_col]
        s.modified = True

    def undelete(self) -> None:
        """Re-insert the text removed by the last delete-to-end-of-line."""
        s = self.state
        if s.last_deleted_line:
            line = s.buffer[s.cursor_row]
            col = s.cursor_col
            s.buffer[s.cursor_row] = line[:col] + s.last_deleted_line + line[col:]
            s.modified = True

    def delete_to_eof(self) -> None:
        s = self.state
        s.buffer[s.cursor_row] = s.buffer[s.cursor_row][: s.cursor_col]
        del s.buffer[s.cursor_row + 1 :]
        s.modified = True

    def toggle_case_at_cursor(self) -> None:
        s = self.state
        line = s.buffer[s.cursor_row]
        col = s.cursor_col
        if col < len(line):
            ch = line[col]
            toggled = ch.lower() if ch.isupper() else ch.upper()
            s.buffer[s.cursor_row] = line[:col] + toggled + line[col + 1 :]
            s.modified = True

    # -- clipboard -----------------------------------------------------------

    def copy(self) -> None:
        """Copy the selection, or the current line if nothing is selected."""
        s = self.state
        s.clipboard = (
            self.selected_text() if self.has_selection() else s.buffer[s.cursor_row]
        )

    def cut(self) -> None:
        """Cut the selection, or the current line if nothing is selected."""
        s = self.state
        if self.has_selection():
            s.clipboard = self.selected_text()
            self.delete_selection()
            return
        row = s.cursor_row
        s.clipboard = s.buffer[row]
        if len(s.buffer) > 1:
            s.buffer.pop(row)
            s.cursor_row = min(row, len(s.buffer) - 1)
        else:
            s.buffer[row] = ""
        s.cursor_col = 0
        s.modified = True

    def paste(self) -> None:
        """Paste the internal clipboard, replacing any selection."""
        if not self.state.clipboard:
            return
        self.delete_selection()
        self.insert_text(self.state.clipboard)

    # -- block operations ----------------------------------------------------

    def word_count(self) -> tuple[str, int]:
        """Return ("Selection" or "Document", number of words)."""
        if self.has_selection():
            return "Selection", len(self.selected_text().split())
        return "Document", sum(len(line.split()) for line in self.state.buffer)

    def alphabetize(self) -> None:
        """Sort the selected lines, or the whole document."""
        s = self.state
        sel = self.selection()
        if sel is not None:
            (sr, _), (er, _) = sel
            s.buffer[sr : er + 1] = sorted(s.buffer[sr : er + 1])
            s.cursor_row, s.cursor_col = sr, 0
            s.selection_anchor = None
        else:
            s.buffer.sort()
            s.cursor_row, s.cursor_col = 0, 0
        s.modified = True

    # -- logical cursor movement ----------------------------------------------
    # Up/Down move by screen row and live in the view, which knows the layout.

    def move_left(self) -> None:
        s = self.state
        if s.cursor_col > 0:
            s.cursor_col -= 1
        elif s.cursor_row > 0:
            s.cursor_row -= 1
            s.cursor_col = len(s.buffer[s.cursor_row])

    def move_right(self) -> None:
        s = self.state
        if s.cursor_col < len(s.buffer[s.cursor_row]):
            s.cursor_col += 1
        elif s.cursor_row < len(s.buffer) - 1:
            s.cursor_row += 1
            s.cursor_col = 0

    def line_home(self) -> None:
        self.state.cursor_col = 0

    def line_end(self) -> None:
        s = self.state
        s.cursor_col = len(s.buffer[s.cursor_row])

    def doc_home(self) -> None:
        self.set_cursor(0, 0)

    def doc_end(self) -> None:
        last = len(self.state.buffer) - 1
        self.set_cursor(last, len(self.state.buffer[last]))

    def word_jump(self, direction: int) -> None:
        """Jump to the start of the next (+1) or previous (-1) word."""
        s = self.state
        row, col = s.cursor_row, s.cursor_col
        buf = s.buffer

        def char_at(r: int, c: int) -> str:
            line = buf[r]
            return line[c] if c < len(line) else "\n"

        if direction > 0:
            # Skip the rest of this word, then the whitespace after it.
            while True:
                if char_at(row, col).isspace():
                    break
                col += 1
            while char_at(row, col).isspace():
                if col < len(buf[row]):
                    col += 1
                elif row < len(buf) - 1:
                    row, col = row + 1, 0
                else:
                    break
        else:
            # Step back over whitespace, then to the start of that word.
            def step_back() -> bool:
                nonlocal row, col
                if col > 0:
                    col -= 1
                    return True
                if row > 0:
                    row, col = row - 1, len(buf[row - 1])
                    return True
                return False

            if not step_back():
                return
            while char_at(row, col).isspace() and step_back():
                pass
            while col > 0 and not buf[row][col - 1].isspace():
                col -= 1
        s.cursor_row, s.cursor_col = row, col

    # -- search & replace ------------------------------------------------------

    def find_next(self, needle: str, wrap: bool = True) -> tuple[bool, bool]:
        """Move to the next match after the cursor. Returns (found, wrapped)."""
        s = self.state
        curr_row, curr_col = s.cursor_row, s.cursor_col
        for row in range(curr_row, len(s.buffer)):
            start = curr_col + 1 if row == curr_row else 0
            idx = find_in_line(s.buffer[row], needle, start)
            if idx != -1:
                self._land_on_match(row, idx)
                return True, False
        if wrap:
            for row in range(curr_row + 1):
                idx = find_in_line(s.buffer[row], needle, 0)
                if idx != -1 and (row < curr_row or idx < curr_col):
                    self._land_on_match(row, idx)
                    return True, True
        return False, False

    def _land_on_match(self, row: int, col: int) -> None:
        s = self.state
        s.cursor_row = s.last_search_row = row
        s.cursor_col = s.last_search_col = col

    def replace_at_cursor(self, needle: str, repl: str) -> bool:
        """Replace ``needle`` if it starts exactly at the cursor."""
        s = self.state
        row, col = s.cursor_row, s.cursor_col
        line = s.buffer[row]
        if find_in_line(line, needle, col) != col:
            return False
        s.buffer[row] = line[:col] + repl + line[col + len(needle) :]
        s.cursor_col = col + len(repl)
        s.modified = True
        return True

    def replace_all_from_cursor(self, needle: str, repl: str) -> int:
        """Replace every match from the cursor to the end of the document."""
        s = self.state
        count = 0
        for row in range(s.cursor_row, len(s.buffer)):
            start = s.cursor_col if row == s.cursor_row else 0
            new_line, n = replace_all_in_line_from(s.buffer[row], needle, repl, start)
            if n:
                s.buffer[row] = new_line
                count += n
        if count:
            s.modified = True
        return count
