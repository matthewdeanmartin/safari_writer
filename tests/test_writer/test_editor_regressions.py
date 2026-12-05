"""Regression tests for editor bugs fixed in sprint 01 (spec/sprints/sprint_01_editor_quick_fixes.md).

1. A backslash just before the cursor broke rendering (markup injection).
2. Typing past the right margin inserted real line breaks into the file.
3. ``@`` could not be typed outside ``.sfw`` documents.

Sprint 02 went further: rendering never uses markup at all, no file type is
hard-wrapped (``.sfw`` and prose soft-wrap on screen), and ``@`` is always
literal; the merge field is ``Alt+M``.
"""

from __future__ import annotations

import asyncio

import pytest
from textual.app import App

from safari_writer.editor.codes import CTRL_MERGE
from safari_writer.screens.editor import EditorScreen
from safari_writer.state import AppState
from tests.test_writer.editor_helpers import make_editor, press, rendered_rows

BACKSLASH = "\\"

# ---------------------------------------------------------------------------
# Bug 1: backslashes and brackets must never be parsed as markup
# ---------------------------------------------------------------------------

TRICKY_LINES = [
    f"dir{BACKSLASH}file",
    f"ends with{BACKSLASH}",
    f"{BACKSLASH}[bold]not markup[/bold]",
    "[reverse]literal tag[/reverse]",
    f"C:{BACKSLASH}{BACKSLASH}server{BACKSLASH}share",
    "a[b]c [/] [",
]


class TestRenderingIsMarkupSafe:
    @pytest.mark.parametrize("filename", ["doc.sfw", "script.py", "notes.txt"])
    @pytest.mark.parametrize("line", TRICKY_LINES)
    def test_every_cursor_position_renders_line_verbatim(
        self, filename: str, line: str
    ) -> None:
        ed = make_editor(line, filename)
        for col in range(len(line) + 1):
            ed.state.cursor_col = col
            trailing_cursor = " " if col == len(line) else ""
            assert rendered_rows(ed) == [line + trailing_cursor]

    def test_cursor_after_backslash_is_highlighted(self) -> None:
        ed = make_editor(f"dir{BACKSLASH}file", "doc.sfw")
        ed.state.cursor_col = 4  # on the "f" right after the backslash
        reversed_text = "".join(
            seg.text
            for seg in ed.render_line(0)
            if seg.style is not None and seg.style.reverse
        )
        assert reversed_text == "f"


class TestTypingBackslashInRunningApp:
    def test_typing_windows_path_does_not_crash(self) -> None:
        state = AppState()
        state.filename = "notes.txt"
        state.update_file_profile()

        class _EditorHost(App[None]):
            def on_mount(self) -> None:
                self.push_screen(EditorScreen(state))

        async def run() -> None:
            app = _EditorHost()
            async with app.run_test() as pilot:
                # "left" puts the cursor right after the backslash: the case
                # that used to crash the renderer.
                await pilot.press("d", "i", "r", "backslash", "f", "left")
                await pilot.pause()

        asyncio.run(run())
        assert state.buffer == [f"dir{BACKSLASH}f"]


# ---------------------------------------------------------------------------
# Bug 2: typing never inserts line breaks
# ---------------------------------------------------------------------------

LONG_LINE = "x = some_function_call(argument_one, argument_two, argument_three, arg4)"


class TestTypingNeverHardWraps:
    @pytest.mark.parametrize(
        "filename", ["script.py", "notes.txt", "readme.md", "doc.sfw"]
    )
    def test_long_lines_stay_one_buffer_line(self, filename: str) -> None:
        ed = make_editor("", filename)
        assert len(LONG_LINE) > ed.state.fmt.right_margin
        for ch in LONG_LINE:
            press(ed, ch, ch)
        assert ed.state.buffer == [LONG_LINE]
        assert (ed.state.cursor_row, ed.state.cursor_col) == (0, len(LONG_LINE))


# ---------------------------------------------------------------------------
# Bug 3: "@" is a literal character; Alt+M inserts a merge field
# ---------------------------------------------------------------------------


class TestAtSign:
    @pytest.mark.parametrize(
        "filename", ["script.py", "notes.txt", "readme.md", "doc.sfw"]
    )
    def test_at_sign_is_typed_literally(self, filename: str) -> None:
        ed = make_editor("me", filename)
        ed.state.cursor_col = 2
        press(ed, "at", "@")
        assert ed.state.buffer == ["me@"]
        assert ed.state.cursor_col == 3

    def test_alt_m_inserts_merge_field_in_sfw(self) -> None:
        ed = make_editor("", "doc.sfw")
        press(ed, "alt+m")
        assert ed.state.buffer == [CTRL_MERGE]

    def test_alt_m_is_refused_outside_sfw(self) -> None:
        ed = make_editor("", "notes.txt")
        press(ed, "alt+m")
        assert ed.state.buffer == [""]
        assert "only available in .sfw" in ed.last_message
