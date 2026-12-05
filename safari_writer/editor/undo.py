"""Grouped undo/redo for a line buffer.

Editing commands call :meth:`UndoHistory.begin` before they change the
buffer. Consecutive typing is coalesced into one step; any other command
starts a new step. A step stores only the lines that changed (found by
comparing the buffer with a snapshot taken when the step started), so
memory stays small even for long documents.

The snapshot is a shallow copy of the line list. Lines are immutable
strings, so the copy is cheap, and comparing unchanged lines is mostly an
identity check.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

__all__ = ["UndoHistory", "UndoRecord"]

# Typing pauses longer than this start a new undo step.
COALESCE_SECONDS = 1.0


class _BufferOwner(Protocol):
    buffer: list[str]
    cursor_row: int
    cursor_col: int
    modified: bool


@dataclass(frozen=True)
class UndoRecord:
    """Lines ``start..start+len(new)`` were ``old`` before the step."""

    start: int
    old: tuple[str, ...]
    new: tuple[str, ...]
    cursor_before: tuple[int, int]
    cursor_after: tuple[int, int]


@dataclass
class _OpenStep:
    kind: str
    snapshot: list[str]
    cursor_before: tuple[int, int]
    last_cursor: tuple[int, int]
    last_time: float
    last_char: str = ""


@dataclass
class UndoHistory:
    """Undo and redo stacks with typing coalescing."""

    cap: int = 1000
    _undo: list[UndoRecord] = field(default_factory=list)
    _redo: list[UndoRecord] = field(default_factory=list)
    _open: _OpenStep | None = None
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)

    def _now(self) -> float:
        return self.clock()

    # -- recording -------------------------------------------------------

    def begin(self, doc: _BufferOwner, kind: str, char: str = "") -> None:
        """Call before a command changes ``doc.buffer``.

        ``kind`` names the command ("type", "paste", ...). Only "type" steps
        coalesce: with the previous step when the cursor hasn't moved since,
        the pause is short, and the user isn't starting a new word.
        """
        cursor = (doc.cursor_row, doc.cursor_col)
        now = self._now()
        step = self._open
        if (
            step is not None
            and kind == "type"
            and step.kind == "type"
            and step.last_cursor == cursor
            and now - step.last_time <= COALESCE_SECONDS
            and not (char.isspace() and not step.last_char.isspace())
        ):
            step.last_time = now
            step.last_char = char
            return
        self.close(doc)
        self._open = _OpenStep(
            kind=kind,
            snapshot=list(doc.buffer),
            cursor_before=cursor,
            last_cursor=cursor,
            last_time=now,
            last_char=char,
        )

    def note_cursor(self, doc: _BufferOwner) -> None:
        """Call after a command so the next keystroke can tell if the cursor moved."""
        if self._open is not None:
            self._open.last_cursor = (doc.cursor_row, doc.cursor_col)

    def close(self, doc: _BufferOwner) -> None:
        """Finish the open step, recording it if the buffer changed."""
        step = self._open
        self._open = None
        if step is None:
            return
        record = _diff(step.snapshot, doc.buffer, step.cursor_before, doc)
        if record is None:
            return
        self._undo.append(record)
        if len(self._undo) > self.cap:
            del self._undo[0]
        self._redo.clear()

    # -- applying ----------------------------------------------------------

    def undo(self, doc: _BufferOwner) -> bool:
        """Revert the most recent step. Returns False if there is nothing to undo."""
        self.close(doc)
        if not self._undo:
            return False
        record = self._undo.pop()
        doc.buffer[record.start : record.start + len(record.new)] = list(record.old)
        _place_cursor(doc, record.cursor_before)
        self._redo.append(record)
        return True

    def redo(self, doc: _BufferOwner) -> bool:
        """Re-apply the most recently undone step."""
        self.close(doc)
        if not self._redo:
            return False
        record = self._redo.pop()
        doc.buffer[record.start : record.start + len(record.old)] = list(record.new)
        _place_cursor(doc, record.cursor_after)
        self._undo.append(record)
        return True

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
        self._open = None

    @property
    def can_undo(self) -> bool:
        return bool(self._undo) or self._open is not None

    def __len__(self) -> int:
        return len(self._undo)


def _diff(
    before: list[str],
    after: list[str],
    cursor_before: tuple[int, int],
    doc: _BufferOwner,
) -> UndoRecord | None:
    """Return the changed line range between two buffers, or None if equal."""
    limit = min(len(before), len(after))
    start = 0
    # str == checks identity first, so unchanged lines compare cheaply.
    while start < limit and before[start] == after[start]:
        start += 1
    if start == len(before) == len(after):
        return None
    end_b, end_a = len(before), len(after)
    while end_b > start and end_a > start and before[end_b - 1] == after[end_a - 1]:
        end_b -= 1
        end_a -= 1
    return UndoRecord(
        start=start,
        old=tuple(before[start:end_b]),
        new=tuple(after[start:end_a]),
        cursor_before=cursor_before,
        cursor_after=(doc.cursor_row, doc.cursor_col),
    )


def _place_cursor(doc: _BufferOwner, cursor: tuple[int, int]) -> None:
    if not doc.buffer:
        doc.buffer.append("")
    row = min(max(cursor[0], 0), len(doc.buffer) - 1)
    doc.cursor_row = row
    doc.cursor_col = min(max(cursor[1], 0), len(doc.buffer[row]))
    doc.modified = True
