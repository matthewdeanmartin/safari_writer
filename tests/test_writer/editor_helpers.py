"""Shared helpers for editor tests.

``make_editor`` builds a real ``EditorArea`` (no running app needed) whose
``screen`` is a per-instance mock, so status-line messages can be asserted
with ``ed._mock_screen.set_message`` and nothing leaks between tests.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from safari_writer.editor.view import EditorArea
from safari_writer.state import AppState

__all__ = ["make_editor", "press", "rendered_rows"]


class _MockScreenEditorArea(EditorArea):
    """EditorArea whose ``screen`` is a per-instance mock.

    Overriding ``screen`` on a test-only subclass keeps the real
    ``EditorArea`` class untouched, so the mock cannot leak into other tests.
    """

    _mock_screen: MagicMock

    @property
    def screen(self) -> Any:  # type: ignore[override]
        return self._mock_screen


def make_editor(text: str = "", filename: str = "") -> Any:
    """Return an unmounted editor over ``text`` (lines split on ``\\n``).

    ``filename`` picks the file profile (``.sfw`` formatting, ``.py`` code, ...);
    the default is a new ``.sfw`` document.
    """
    state = AppState()
    if filename:
        state.filename = filename
        state.update_file_profile()
    state.buffer = text.split("\n") if text else [""]
    state.cursor_row = 0
    state.cursor_col = 0
    ed = _MockScreenEditorArea(state)
    ed._mock_screen = MagicMock()
    return ed


def press(ed: EditorArea, key: str, character: str | None = None) -> MagicMock:
    """Send one key through ``on_key``; returns the event."""
    event = MagicMock()
    event.key = key
    event.character = character
    ed.on_key(event)
    return event


def rendered_rows(ed: EditorArea) -> list[str]:
    """Every screen row of the document as drawn by ``render_line``."""
    ed._ensure_layout()
    return [ed.rendered_row_text(y) for y in range(ed._total_rows)]
