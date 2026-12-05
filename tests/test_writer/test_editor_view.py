"""End-to-end editor tests: a real EditorScreen in Textual's test pilot.

These check what the user sees and what ends up in the file, which the
unit tests on the model can't: soft wrap, scrolling, the status bar, the key
map in a real terminal-sized window, and save/reload.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from textual.app import App
from textual.pilot import Pilot
from textual.widgets import Static

from safari_writer.document_io import load_document_buffer, serialize_document_buffer
from safari_writer.editor.codes import CTRL_PARA, CTRL_SUB, CTRL_SUPER
from safari_writer.editor.view import EditorArea
from safari_writer.screens.editor import EditorScreen
from safari_writer.state import AppState

PARAGRAPH = (
    "It was a bright cold day in April, and the clocks were striking "
    "thirteen. Winston hurried through the glass doors of Victory Mansions."
)


def make_state(filename: str, text: str = "") -> AppState:
    state = AppState()
    state.filename = filename
    state.update_file_profile()
    state.buffer = text.split("\n") if text else [""]
    return state


def run_editor(
    state: AppState,
    script: Callable[[Pilot[None], EditorArea], Awaitable[None]],
    size: tuple[int, int] = (40, 12),
) -> None:
    """Mount an EditorScreen for ``state`` and run ``script`` against it."""

    class _Host(App[None]):
        def on_mount(self) -> None:
            self.push_screen(EditorScreen(state))

    async def run() -> None:
        app = _Host()
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            editor = app.screen.query_one(EditorArea)
            await script(pilot, editor)

    asyncio.run(run())


async def type_text(pilot: Pilot[None], text: str) -> None:
    keys = ["space" if ch == " " else ch for ch in text]
    await pilot.press(*keys)


def visible_rows(editor: EditorArea) -> list[str]:
    height = editor.scrollable_content_region.height
    return [editor.render_line(y).text.rstrip() for y in range(height)]


class TestSoftWrap:
    def test_long_paragraph_wraps_on_screen_but_stays_one_line(self) -> None:
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await type_text(pilot, PARAGRAPH)
            await pilot.pause()
            width = editor.scrollable_content_region.width
            rows = [r for r in visible_rows(editor) if r]
            assert len(rows) >= 3
            assert all(len(r) <= width for r in rows)
            assert " ".join(r.strip() for r in rows) == PARAGRAPH

        run_editor(state, script)
        assert state.buffer == [PARAGRAPH]

    def test_up_and_down_move_between_wrapped_rows(self) -> None:
        state = make_state("doc.sfw", PARAGRAPH)

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.press("down")
            assert state.cursor_row == 0
            assert 0 < state.cursor_col < len(PARAGRAPH)
            _, y = editor.cursor_visual_position()
            assert y == 1
            await pilot.press("up")
            assert (state.cursor_row, state.cursor_col) == (0, 0)

        run_editor(state, script)

    def test_up_down_keep_the_column_across_short_lines(self) -> None:
        state = make_state("notes.txt", "abcdefgh\nab\nabcdefgh")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.press("end", "down", "down")
            assert (state.cursor_row, state.cursor_col) == (2, 8)

        run_editor(state, script)


class TestCodeFiles:
    def test_long_code_line_scrolls_horizontally(self) -> None:
        line = "x = " + "+".join(f"value_{i}" for i in range(20))
        state = make_state("script.py", line)

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.press("end")
            await pilot.pause()
            assert editor.scroll_offset.x > 0
            assert visible_rows(editor)[0].endswith(line[-5:])
            await pilot.press("home")
            await pilot.pause()
            assert editor.scroll_offset.x == 0

        run_editor(state, script)
        assert state.buffer == [line]


class TestHighlighting:
    def test_code_is_highlighted_in_the_background(self) -> None:
        state = make_state("script.py", "def greet(name):\n    return name")
        state.cursor_row = 1  # keep the cursor's reverse style off line 0

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            plain_color = editor.rich_style.color

            def highlighted_text() -> str:
                return "".join(
                    seg.text
                    for seg in editor.render_line(0)
                    if seg.style is not None and seg.style.color != plain_color
                )

            for _ in range(40):  # up to ~4 s for the worker thread
                await pilot.pause(0.1)
                if "def" in highlighted_text():
                    break
            assert "def" in highlighted_text()

        run_editor(state, script)


class TestLargeFile:
    def test_paging_through_10000_lines_is_fast(self) -> None:
        text = "\n".join(f"Line {i}: the quick brown fox" for i in range(10_000))
        state = make_state("big.txt", text)
        timings: list[float] = []

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.press("ctrl+end")
            await pilot.pause()
            assert state.cursor_row == 9_999
            assert editor.scroll_offset.y > 9_000
            assert any("Line 9999" in row for row in visible_rows(editor))
            for _ in range(20):
                start = time.perf_counter()
                await pilot.press("x")
                timings.append(time.perf_counter() - start)
            await pilot.press("ctrl+home")
            assert editor.scroll_offset.y == 0

        run_editor(state, script)
        assert state.buffer[-1].endswith("x" * 20)
        timings.sort()
        # Median keystroke, including the pilot's own overhead. Generous so
        # slow CI machines pass; the old editor took far longer per key on
        # this file because it copied the whole buffer for undo.
        assert timings[len(timings) // 2] < 0.25


class TestStatusAndKeys:
    def test_status_bar_shows_mode_labels(self) -> None:
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            status = pilot.app.screen.query_one("#status-bar", Static)
            assert "[Insert]" in str(status.render())
            await pilot.press("insert")
            assert "[Type-over]" in str(status.render())

        run_editor(state, script)

    def test_status_bar_shows_real_caps_lock_state(self, monkeypatch) -> None:
        import safari_writer.screens.editor as editor_screen

        caps: list[bool | None] = [True]
        monkeypatch.setattr(editor_screen, "caps_lock_on", lambda: caps[0])
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            status = pilot.app.screen.query_one("#status-bar", Static)
            assert "[Uppercase]" in str(status.render())
            caps[0] = False  # user presses Caps Lock: no key event arrives
            await pilot.pause(0.8)  # the screen polls every 0.5 s
            assert "[Lowercase]" in str(status.render())

        run_editor(state, script)

    def test_caps_label_hidden_when_unknown(self, monkeypatch) -> None:
        import safari_writer.screens.editor as editor_screen

        monkeypatch.setattr(editor_screen, "caps_lock_on", lambda: None)
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            text = str(pilot.app.screen.query_one("#status-bar", Static).render())
            assert "case]" not in text
            assert "[Insert]" in text

        run_editor(state, script)

    def test_new_formatting_keys(self) -> None:
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.press("alt+p", "alt+u", "alt+d")

        run_editor(state, script)
        assert state.buffer == [CTRL_PARA + CTRL_SUPER + CTRL_SUB]

    def test_click_moves_the_cursor(self) -> None:
        state = make_state("notes.txt", "first line\nsecond line")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await pilot.click(EditorArea, offset=(3, 1))
            assert (state.cursor_row, state.cursor_col) == (1, 3)

        run_editor(state, script)


class TestSaveAndReload:
    def test_typed_document_round_trips_through_sfw(self, tmp_path: Path) -> None:
        state = make_state("doc.sfw")

        async def script(pilot: Pilot[None], editor: EditorArea) -> None:
            await type_text(pilot, PARAGRAPH)
            await pilot.press("enter", "alt+m")
            await type_text(pilot, "1 at me@example.com")

        run_editor(state, script)
        path = tmp_path / "doc.sfw"
        path.write_text(serialize_document_buffer(state.buffer, path), encoding="utf-8")
        assert load_document_buffer(path) == state.buffer
        assert len(state.buffer) == 2
        assert state.buffer[1].endswith("me@example.com")
