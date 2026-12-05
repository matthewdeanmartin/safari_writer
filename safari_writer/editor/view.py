"""The editor widget: a Textual ``ScrollView`` over the document model.

Only visible rows are drawn (``render_line``), from per-line layout caches.
Text never passes through markup parsing: every character becomes a
``Segment`` with an explicit ``Style``.

Data flow for a key press: ``on_key`` → ``KEYMAP`` → ``run_command`` (read-only
check, selection, undo bookkeeping) → a ``_cmd_*`` method → ``Document``
operation → ``_after_change`` (refresh, scroll to cursor, status bar).
"""

from __future__ import annotations

import logging
import os
from bisect import bisect_right
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.geometry import Region, Size
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.timer import Timer
from textual.worker import get_current_worker

import safari_core.locale_info as _locale_info
from safari_core.file_types import FileProfile, HighlightProfile
from safari_core.program_runner import (
    decode_stdin_text,
    is_runnable_profile,
    program_may_need_stdin,
    run_program_source,
)
from safari_writer.editor.codes import (
    CTRL_BOLD,
    CTRL_CENTER,
    CTRL_CHAIN,
    CTRL_EJECT,
    CTRL_ELONGATE,
    CTRL_FOOTER,
    CTRL_FORM,
    CTRL_GLYPHS,
    CTRL_HEADER,
    CTRL_HEADING,
    CTRL_MERGE,
    CTRL_PARA,
    CTRL_RIGHT,
    CTRL_SUB,
    CTRL_SUPER,
    CTRL_UNDERLINE,
    TOGGLE_MARKERS,
)
from safari_writer.editor.commands import KEYMAP, TYPE_COMMAND, Command
from safari_writer.editor.document import Document
from safari_writer.editor.layout import LineLayout, layout_line
from safari_writer.syntax_highlight import create_highlighter

if TYPE_CHECKING:
    from safari_writer.state import AppState

__all__ = ["DEFAULT_TAB_STOPS", "EditorArea"]


def _(s: str) -> str:
    return _locale_info.get_translation().gettext(s)


_log = logging.getLogger("safari_writer.editor")
if os.environ.get("SAFARI_LOG"):
    _log.setLevel(logging.DEBUG)
    if not _log.handlers:
        _fh = logging.FileHandler(
            Path(__file__).resolve().parent.parent / "debug.log", mode="a"
        )
        _fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        _log.addHandler(_fh)
else:
    _log.addHandler(logging.NullHandler())

# Default tab stop every 5 columns (16 stops shown in the tab bar)
DEFAULT_TAB_STOPS = set(range(5, 81, 5))

# How long typing must pause before code files are re-highlighted.
HIGHLIGHT_DELAY_SECONDS = 0.3

# Lines either side of the cursor checked for the incremental layout path.
WINDOW_LINES = 2

# Fallback page size when the widget has no size yet (tests, before mount).
FALLBACK_PAGE_ROWS = 20

_FMT_ORDER = (CTRL_BOLD, CTRL_UNDERLINE, CTRL_ELONGATE, CTRL_SUPER, CTRL_SUB)


def _toggle_parity(line: str) -> tuple[bool, ...]:
    """Which formatting toggles a line flips (an odd count of the marker)."""
    return tuple(line.count(marker) % 2 == 1 for marker in _FMT_ORDER)


class _ScreenHost(Protocol):
    def set_message(self, msg: str) -> None: ...

    def update_status(self) -> None: ...

    def update_tab_bar(self) -> None: ...


class _EditorApp(Protocol):
    def _action_print(self) -> None: ...

    def _action_preview_slides(self) -> None: ...

    def _action_save_via_safari_dos(self) -> None: ...


class EditorArea(ScrollView, can_focus=True):
    """The main text editing widget."""

    BINDINGS = [
        Binding("ctrl+c", "editor_copy", "Copy", show=False, priority=True),
        Binding("ctrl+v", "editor_paste", "Paste", show=False, priority=True),
        Binding("ctrl+x", "editor_cut", "Cut", show=False, priority=True),
    ]

    def __init__(self, state: AppState) -> None:
        super().__init__(id="editor-area")
        self.state = state
        self.doc = Document(state)
        self.tab_stops: set[int] = set(DEFAULT_TAB_STOPS)
        # Prompt state (Find, Replace, heading level, chain file, title)
        self._search_active = False
        self._replace_active = False
        self._heading_active = False
        self._chain_active = False
        self._title_active = False
        self._input_buffer = ""
        #: Last status-line message, kept even when no screen is attached.
        self.last_message = ""
        self._highlighter = create_highlighter(state.file_profile)
        # Remembered x for Up/Down so the cursor keeps its column across short rows.
        self._goal_x: int | None = None
        # Layout caches, rebuilt by _ensure_layout() when the buffer changes.
        self._laid_out_lines: list[str] | None = None
        self._layout_key: tuple[object, ...] = ()
        self._ed_layout_cache: dict[str, LineLayout] = {}
        self._layouts: list[LineLayout] = []
        self._line_first_row: list[int] = []
        self._total_rows = 0
        self._max_width = 0
        self._format_styles: dict[frozenset[str], Style | None] = {}
        self._fmt_start: list[frozenset[str]] = []
        self._hl_lines: list[Text | None] = []
        self._hl_by_text: dict[str, Text] = {}
        self._hl_timer: Timer | None = None
        self._ed_style_cache: dict[str, Style] = {}

    # ------------------------------------------------------------------
    # Hosts (screen / app), tolerant of running without an app (tests)
    # ------------------------------------------------------------------

    def _screen_host(self) -> _ScreenHost | None:
        try:
            return cast(_ScreenHost, self.screen)
        except Exception:
            return None

    def _app_host(self) -> _EditorApp:
        return cast(_EditorApp, self.app)

    def _set_screen_message(self, msg: str) -> None:
        self.last_message = msg
        host = self._screen_host()
        if host is not None:
            host.set_message(msg)

    def _update_status(self) -> None:
        host = self._screen_host()
        if host is not None:
            host.update_status()

    def _update_tab_bar(self) -> None:
        host = self._screen_host()
        if host is not None:
            host.update_tab_bar()

    def update_highlighter(self) -> None:
        """Re-create the highlighter when the file profile changes."""
        self._highlighter = create_highlighter(self.state.file_profile)
        self._hl_by_text = {}
        self._invalidate_layout()
        self.refresh()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    @property
    def _profile(self) -> FileProfile:
        return self.state.file_profile

    @property
    def soft_wraps(self) -> bool:
        """Prose and ``.sfw`` documents wrap at the window width; code scrolls."""
        return not self._profile.is_code

    def _wrap_width(self) -> int | None:
        if not self.soft_wraps:
            return None
        width = self.scrollable_content_region.width if self.is_mounted else 0
        # Keep one spare cell so the end-of-line cursor is always visible.
        return width - 1 if width > 1 else None

    @property
    def _uses_syntax_highlight(self) -> bool:
        return self._profile.highlight_profile not in (
            HighlightProfile.SAFARI_WRITER,
            HighlightProfile.PLAIN_TEXT,
        )

    def _invalidate_layout(self) -> None:
        self._laid_out_lines = None

    def _ensure_layout(self) -> None:
        """Bring the layout caches up to date with the buffer and window size.

        Screen rows are not stored one by one: ``_line_first_row[i]`` is the
        first screen row of line ``i``, and a screen row is mapped back to its
        line by binary search. So an edit near the cursor only re-lays out
        the lines it touched and renumbers the integers after them, even when
        it adds or removes lines (Enter, Backspace at line start, small
        pastes). Anything else falls back to a full rebuild.
        """
        s = self.state
        if not s.buffer:
            s.buffer.append("")
        wrap = self._wrap_width()
        key = (wrap, self._profile, s.allows_formatting)
        if key == self._layout_key and self._laid_out_lines is not None:
            if self._laid_out_lines == s.buffer:
                return
            window = self._changed_window(self._laid_out_lines, s.buffer)
            if window is not None:
                self._relayout_window(*window, wrap)
                return
        if key != self._layout_key:
            self._ed_layout_cache = {}
            self._layout_key = key

        old_cache = self._ed_layout_cache
        cache: dict[str, LineLayout] = {}
        layouts: list[LineLayout] = []
        for text in s.buffer:
            lay = cache.get(text) or old_cache.get(text)
            if lay is None:
                lay = layout_line(text, wrap, CTRL_GLYPHS)
            cache[text] = lay
            layouts.append(lay)
        self._ed_layout_cache = cache
        self._layouts = layouts
        self._line_first_row = []
        self._renumber_rows_from(0)
        self._max_width = max((lay.width for lay in layouts), default=0)
        self._fmt_start = self._compute_fmt_start(s.buffer)
        self._refresh_highlight(s.buffer)
        self._laid_out_lines = list(s.buffer)
        self._update_virtual_size(wrap)

    def _renumber_rows_from(self, start: int) -> None:
        """Recompute ``_line_first_row`` from line ``start`` on, and the row total."""
        first_row = self._line_first_row
        del first_row[start:]
        row = 0
        if start:
            row = first_row[start - 1] + len(self._layouts[start - 1].rows)
        for lay in self._layouts[start:]:
            first_row.append(row)
            row += len(lay.rows)
        self._total_rows = row

    def _line_of_row(self, y: int) -> tuple[int, int]:
        """(line, row within that line) for screen row ``y``."""
        line = bisect_right(self._line_first_row, y) - 1
        return line, y - self._line_first_row[line]

    def _update_virtual_size(self, wrap: int | None) -> None:
        # +1 leaves room for the end-of-line cursor.
        width = wrap + 1 if wrap is not None else self._max_width + 1
        size = Size(width, self._total_rows)
        if size != self.virtual_size:
            self.virtual_size = size

    def _changed_window(
        self, before: list[str], after: list[str]
    ) -> tuple[int, int, int] | None:
        """Find a small changed range around the cursor, if that's all that changed.

        Returns ``(lo, hi_before, hi_after)``: lines ``lo:hi_before`` of the old
        buffer became lines ``lo:hi_after`` of the new one. Only a few lines
        around the cursor are tried; the slice comparisons run in C, so the
        check stays cheap on long documents.
        """
        grown = len(after) - len(before)
        row = min(self.state.cursor_row, len(after) - 1)
        lo = max(0, row - WINDOW_LINES)
        hi_after = min(len(after), row + WINDOW_LINES + 1)
        hi_before = hi_after - grown
        if not lo <= hi_before <= len(before):
            return None
        if before[:lo] == after[:lo] and before[hi_before:] == after[hi_after:]:
            return lo, hi_before, hi_after
        return None

    def _relayout_window(
        self, lo: int, hi_before: int, hi_after: int, wrap: int | None
    ) -> None:
        """Update every cache after old lines ``lo:hi_before`` became ``lo:hi_after``."""
        s = self.state
        new_lines = s.buffer[lo:hi_after]
        old_lines = self._laid_out_lines[lo:hi_before] if self._laid_out_lines else []
        new_layouts = []
        for text in new_lines:
            lay = self._ed_layout_cache.get(text)
            if lay is None:
                lay = layout_line(text, wrap, CTRL_GLYPHS)
                self._ed_layout_cache[text] = lay
            new_layouts.append(lay)
        self._layouts[lo:hi_before] = new_layouts
        self._renumber_rows_from(lo)

        if s.allows_formatting:
            self._splice_fmt_start(lo, hi_before, old_lines, new_lines)
        if self._uses_syntax_highlight:
            if self.is_mounted:
                self._hl_lines[lo:hi_before] = [
                    self._hl_by_text.get(text) for text in new_lines
                ]
                self._schedule_highlight()
            else:
                self._highlight_now(s.buffer)
        assert self._laid_out_lines is not None
        self._laid_out_lines[lo:hi_before] = new_lines
        # A shrinking line can leave the width a little too large; harmless.
        self._max_width = max(
            [self._max_width, *(lay.width for lay in new_layouts)]
        )
        self._update_virtual_size(wrap)

    def _splice_fmt_start(
        self, lo: int, hi_before: int, old_lines: list[str], new_lines: list[str]
    ) -> None:
        """Update formatting state for a changed window; full pass only if needed."""
        def combined(lines: list[str]) -> tuple[bool, ...]:
            return _toggle_parity("".join(lines))

        if combined(old_lines) != combined(new_lines) or not self._fmt_start:
            self._fmt_start = self._compute_fmt_start(self.state.buffer)
            return
        active = set(self._fmt_start[lo]) if lo < len(self._fmt_start) else set()
        starts: list[frozenset[str]] = []
        for line in new_lines:
            starts.append(frozenset(active))
            for marker, flips in zip(_FMT_ORDER, _toggle_parity(line), strict=True):
                if flips:
                    active ^= {marker}
        self._fmt_start[lo:hi_before] = starts

    def _compute_fmt_start(self, buffer: list[str]) -> list[frozenset[str]]:
        """Formatting toggles active at the start of each line (.sfw only)."""
        if not self.state.allows_formatting:
            return []
        active: set[str] = set()
        starts: list[frozenset[str]] = []
        current: frozenset[str] = frozenset()
        for line in buffer:
            starts.append(current)
            changed = False
            for marker in _FMT_ORDER:
                if marker in line and line.count(marker) % 2:
                    active ^= {marker}
                    changed = True
            if changed:
                current = frozenset(active)
        return starts

    def _refresh_highlight(self, buffer: list[str]) -> None:
        """Re-use highlighting for unchanged lines; re-highlight the rest soon."""
        if not self._uses_syntax_highlight:
            self._hl_lines = []
            return
        if not self.is_mounted:
            self._highlight_now(buffer)
            return
        self._hl_lines = [self._hl_by_text.get(line) for line in buffer]
        self._schedule_highlight()

    def _schedule_highlight(self) -> None:
        """Re-highlight once typing pauses (debounced).

        Highlighting a long code file takes over a second, so it runs in a
        worker thread; until it finishes, changed lines are drawn unstyled.
        """
        if self._hl_timer is not None:
            self._hl_timer.reset()
        else:
            self._hl_timer = self.set_timer(
                HIGHLIGHT_DELAY_SECONDS, self._start_highlight_worker
            )

    def _highlight_now(self, buffer: list[str]) -> None:
        highlighted = self._highlighter.highlight_buffer(list(buffer))
        self._apply_highlight(list(buffer), highlighted)

    def _start_highlight_worker(self) -> None:
        self._hl_timer = None
        snapshot = list(self.state.buffer)
        highlighter = self._highlighter

        def work() -> None:
            highlighted = highlighter.highlight_buffer(snapshot)
            if not get_current_worker().is_cancelled:
                self.app.call_from_thread(self._apply_highlight, snapshot, highlighted)

        self.run_worker(work, thread=True, exclusive=True, group="editor-highlight")

    def _apply_highlight(self, snapshot: list[str], highlighted: list[Text]) -> None:
        """Use a finished highlight for every line whose text still matches."""
        self._hl_by_text = dict(zip(snapshot, highlighted, strict=False))
        self._hl_lines = [self._hl_by_text.get(line) for line in self.state.buffer]
        if self.is_mounted:
            self.refresh()

    # ------------------------------------------------------------------
    # Positions
    # ------------------------------------------------------------------

    def cursor_visual_position(self) -> tuple[int, int]:
        """(x, y) of the cursor in virtual (scrollable) coordinates."""
        self._ensure_layout()
        s = self.state
        lay = self._layouts[s.cursor_row]
        y = self._line_first_row[s.cursor_row] + lay.row_of(s.cursor_col)
        return lay.x_of(s.cursor_col), y

    def position_at(self, x: int, y: int) -> tuple[int, int]:
        """(row, col) in the buffer at virtual coordinates (x, y)."""
        self._ensure_layout()
        y = min(max(y, 0), self._total_rows - 1)
        line_no, row_index = self._line_of_row(y)
        return line_no, self._layouts[line_no].col_at(row_index, max(x, 0))

    def _scroll_to_cursor(self) -> None:
        if not self.is_mounted:
            return
        x, y = self.cursor_visual_position()
        self.scroll_to_region(
            Region(x, y, 1, 1), animate=False, force=True, immediate=True
        )

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _ed_style(self, spec: str) -> Style:
        style = self._ed_style_cache.get(spec)
        if style is None:
            style = Style.parse(spec) if spec else Style()
            self._ed_style_cache[spec] = style
        return style

    def _base_style(self) -> Style:
        try:
            return self.rich_style
        except Exception:
            return Style()

    def render_lines(self, crop: Region) -> list[Strip]:
        # Check the buffer once per frame; render_line runs once per row.
        self._ensure_layout()
        return super().render_lines(crop)

    def render_line(self, y: int) -> Strip:
        if self._laid_out_lines is None:
            self._ensure_layout()
        scroll_x, scroll_y = self.scroll_offset
        base = self._base_style()
        # Unmounted (tests): no viewport, so draw whole rows uncropped.
        width = self.size.width if self.is_mounted else 0
        vy = scroll_y + y
        if vy >= self._total_rows:
            return Strip.blank(width, base)
        line_no, row_index = self._line_of_row(vy)
        strip = Strip(self._row_segments(line_no, row_index, base))
        if width <= 0:
            return strip
        start = 0 if self._wrap_width() is not None else scroll_x
        return strip.crop_extend(start, start + width, base)

    def rendered_row_text(self, y: int) -> str:
        """Plain text of virtual row ``y`` as drawn (for tests and debugging)."""
        self._ensure_layout()
        line_no, row_index = self._line_of_row(y)
        return "".join(
            seg.text for seg in self._row_segments(line_no, row_index, Style())
        )

    def _row_segments(
        self, line_no: int, row_index: int, base: Style
    ) -> list[Segment]:
        s = self.state
        lay = self._layouts[line_no]
        row = lay.rows[row_index]
        text = lay.text
        sel = self.doc.selection()
        cursor_row, cursor_col = s.cursor_row, s.cursor_col
        on_cursor_line = line_no == cursor_row

        char_styles = self._char_styles(line_no, lay, row.start, row.end)
        reverse = self._ed_style("reverse")
        selected = self._ed_style("on blue")

        out: list[Segment] = []
        run_text: list[str] = []
        run_style: Style | None = None

        def flush() -> None:
            if run_text:
                out.append(Segment("".join(run_text), base + (run_style or Style())))
                run_text.clear()

        for col in range(row.start, row.end):
            style: Style | None
            if on_cursor_line and col == cursor_col:
                style = reverse
            elif sel is not None and sel[0] <= (line_no, col) < sel[1]:
                style = selected
            else:
                style = char_styles[col - row.start]
            if style is not run_style:
                flush()
                run_style = style
            run_text.append(lay.glyphs[col])
        flush()

        is_last_row = row_index == len(lay.rows) - 1
        if on_cursor_line and cursor_col >= len(text) and is_last_row:
            out.append(Segment(" ", base + reverse))
        return out

    def _char_styles(
        self, line_no: int, lay: LineLayout, start: int, end: int
    ) -> list[Style | None]:
        """Base style of each character in ``start..end`` before cursor/selection."""
        text = lay.text
        if self.state.allows_formatting:
            active = set(self._fmt_start[line_no]) if self._fmt_start else set()
            for ch in text[:start]:
                if ch in TOGGLE_MARKERS:
                    active ^= {ch}
            dim = self._ed_style("dim")
            styles: list[Style | None] = []
            for ch in text[start:end]:
                if ch in TOGGLE_MARKERS:
                    active ^= {ch}
                    styles.append(dim)
                elif ch in CTRL_GLYPHS:
                    styles.append(dim)
                else:
                    styles.append(self._format_style(active))
            return styles

        styles = [None] * (end - start)
        hl = self._hl_lines[line_no] if line_no < len(self._hl_lines) else None
        if hl is not None:
            for span in hl.spans:
                if not span.style or str(span.style) == "none":
                    continue
                style = (
                    span.style
                    if isinstance(span.style, Style)
                    else self._ed_style(span.style)
                )
                for i in range(max(span.start, start), min(span.end, end)):
                    styles[i - start] = style
        return styles

    def _format_style(self, active: Iterable[str]) -> Style | None:
        key = frozenset(active)
        if key not in self._format_styles:
            markup = self._format_markup(
                {marker: marker in key for marker in _FMT_ORDER}, False, False
            )
            self._format_styles[key] = self._ed_style(markup) if markup else None
        return self._format_styles[key]

    def _format_markup(
        self,
        fmt: dict[str, bool],
        is_cursor: bool,
        in_sel: bool,
    ) -> str:
        """Return a Rich style string for the active formatting toggles."""
        if is_cursor:
            return "reverse"
        if in_sel:
            return "on blue"
        parts = []
        if fmt.get(CTRL_BOLD):
            parts.append("bold")
        if fmt.get(CTRL_UNDERLINE):
            parts.append("reverse")  # inverse video = underline in TUI
        if fmt.get(CTRL_ELONGATE):
            parts.append("dim")
        if fmt.get(CTRL_SUPER) or fmt.get(CTRL_SUB):
            parts.append("bright_white")
        return " ".join(parts)

    # ------------------------------------------------------------------
    # Event entry points
    # ------------------------------------------------------------------

    def on_resize(self, event: events.Resize) -> None:
        self._invalidate_layout()
        self._ensure_layout()
        self._scroll_to_cursor()

    def on_key(self, event: events.Key) -> None:
        _log.debug("on_key: key=%r char=%r", event.key, event.character)
        if self._prompt_active:
            self._handle_prompt_key(event)
            return
        key = event.key.lower()
        command = KEYMAP.get(key)
        char = ""
        if command is None and event.character and event.character.isprintable():
            command, char = TYPE_COMMAND, event.character
        if command is None:
            return
        event.stop()
        self.run_command(command, char)

    def on_click(self, event: events.Click) -> None:
        offset = event.get_content_offset(self)
        if offset is None:
            return
        scroll_x, scroll_y = self.scroll_offset
        x = offset.x + (0 if self._wrap_width() is not None else scroll_x)
        row, col = self.position_at(x, offset.y + scroll_y)
        self.doc.clear_selection()
        self.doc.set_cursor(row, col)
        self._goal_x = None
        self.state.undo.note_cursor(self.state)
        self._after_change()

    def on_paste(self, event: events.Paste) -> None:
        """Ctrl+V arrives as a terminal paste event. Use the internal clipboard.

        The pasted text is ignored on purpose: Windows Terminal sends the
        system clipboard (often unrelated text), and the editor's copy/cut
        work with its own clipboard. See spec/learnings/01_windows_terminal_paste.md.
        """
        event.stop()
        self.action_editor_paste()

    def action_editor_copy(self) -> None:
        self.run_command(Command("_cmd_copy"))

    def action_editor_paste(self) -> None:
        self.run_command(Command("_cmd_paste", writes=True, undo="paste"))

    def action_editor_cut(self) -> None:
        self.run_command(Command("_cmd_cut", writes=True, undo="cut"))

    def run_command(self, command: Command, char: str = "") -> None:
        """Run one command with read-only, selection and undo handling."""
        s = self.state
        if command.writes and self._deny_write_access():
            self._after_change()
            return
        if command.selection == "clear":
            self.doc.clear_selection()
        elif command.selection == "extend":
            self.doc.begin_selection()
        if not command.vertical:
            self._goal_x = None
        if command.undo is not None:
            s.undo.begin(s, command.undo, char)
        method: Callable[..., None] = getattr(self, command.method)
        if command is TYPE_COMMAND:
            method(char)
        else:
            method()
        s.undo.note_cursor(s)
        self._after_change()

    def _after_change(self) -> None:
        self.doc.clamp_cursor()
        self._ensure_layout()
        self.refresh()
        self._scroll_to_cursor()
        self._update_status()

    def _deny_write_access(self, message: str | None = None) -> bool:
        if not self.state.read_only:
            return False
        self._set_screen_message(message or _("Read-only mode is enabled"))
        return True

    # ------------------------------------------------------------------
    # Movement commands
    # ------------------------------------------------------------------

    def _cmd_left(self) -> None:
        self.doc.move_left()

    def _cmd_right(self) -> None:
        self.doc.move_right()

    def _cmd_word_left(self) -> None:
        self.doc.word_jump(-1)

    def _cmd_word_right(self) -> None:
        self.doc.word_jump(1)

    def _cmd_home(self) -> None:
        self.doc.line_home()

    def _cmd_end(self) -> None:
        self.doc.line_end()

    def _cmd_doc_home(self) -> None:
        self.doc.doc_home()

    def _cmd_doc_end(self) -> None:
        self.doc.doc_end()

    def _cmd_up(self) -> None:
        self._move_rows(-1)

    def _cmd_down(self) -> None:
        self._move_rows(1)

    def _page_rows(self) -> int:
        height = self.scrollable_content_region.height if self.is_mounted else 0
        return max(1, height - 1) if height > 1 else FALLBACK_PAGE_ROWS

    def _cmd_page_up(self) -> None:
        self._move_rows(-self._page_rows())

    def _cmd_page_down(self) -> None:
        self._move_rows(self._page_rows())

    def _move_rows(self, delta: int) -> None:
        """Move the cursor by screen rows, keeping its column (goal x)."""
        x, y = self.cursor_visual_position()
        if self._goal_x is None:
            self._goal_x = x
        target = min(max(y + delta, 0), self._total_rows - 1)
        if target == y:
            return
        row, col = self.position_at(self._goal_x, target)
        self.doc.set_cursor(row, col)

    # Kept for callers and tests that move by line.
    def _move_up(self) -> None:
        self._cmd_up()

    def _move_down(self) -> None:
        self._cmd_down()

    # ------------------------------------------------------------------
    # Editing commands
    # ------------------------------------------------------------------

    def _replace_selection(self) -> None:
        """Typing, Enter, Backspace and Delete replace a selection."""
        self.doc.delete_selection()
        self.doc.clear_selection()

    def _cmd_type(self, char: str) -> None:
        self._replace_selection()
        self.doc.type_char(char)

    def _cmd_enter(self) -> None:
        self._replace_selection()
        self.doc.insert_newline()

    def _cmd_backspace(self) -> None:
        if not self.doc.delete_selection():
            self.doc.backspace()
        self.doc.clear_selection()

    def _cmd_delete(self) -> None:
        if not self.doc.delete_selection():
            self.doc.delete_char()
        self.doc.clear_selection()

    def _cmd_delete_to_eol(self) -> None:
        self.doc.delete_to_eol()

    def _cmd_delete_to_eof(self) -> None:
        self.doc.delete_to_eof()

    def _cmd_toggle_case(self) -> None:
        self.doc.toggle_case_at_cursor()

    def _cmd_toggle_insert(self) -> None:
        self.state.insert_mode = not self.state.insert_mode

    def _cmd_tab(self) -> None:
        if self.state.insert_mode and self._deny_write_access():
            return
        self._tab_forward()

    def _tab_forward(self) -> None:
        self.doc.tab_forward(self.tab_stops)

    def _tab_toggle(self) -> None:
        """Set or clear a tab stop at the current cursor column."""
        col = self.state.cursor_col
        if col in self.tab_stops:
            self.tab_stops.discard(col)
            self._set_screen_message(f"Tab stop cleared at column {col}")
        else:
            self.tab_stops.add(col)
            self._set_screen_message(f"Tab stop set at column {col}")
        self._update_tab_bar()

    def _tab_clear_all(self) -> None:
        self.tab_stops.clear()
        self._set_screen_message(_("All tab stops cleared"))
        self._update_tab_bar()

    def _undo(self) -> None:
        if self.state.undo.undo(self.state):
            self._set_screen_message("Undo")
        else:
            self._set_screen_message(_("Nothing to undo"))

    def _redo(self) -> None:
        if self.state.undo.redo(self.state):
            self._set_screen_message("Redo")
        else:
            self._set_screen_message("Nothing to redo")

    # -- clipboard ---------------------------------------------------------

    def _cmd_copy(self) -> None:
        self.doc.copy()

    def _cmd_cut(self) -> None:
        self.doc.cut()

    def _cmd_paste(self) -> None:
        self.doc.paste()

    # -- block operations ----------------------------------------------------

    def _word_count(self) -> None:
        label, count = self.doc.word_count()
        self._set_screen_message(f"Word count ({label}): {count}")

    def _cmd_alphabetize(self) -> None:
        self.doc.alphabetize()

    # -- inline formatting ---------------------------------------------------

    def _insert_control(self, ctrl: str) -> None:
        """Insert a formatting code (``.sfw`` documents only)."""
        if not self.state.allows_formatting:
            self._set_screen_message(_("Formatting is only available in .sfw files"))
            return
        self.doc.insert_text(ctrl)

    def _insert_structure_marker(self, marker: str) -> None:
        """Insert a structure marker on its own line above the cursor."""
        if not self.state.allows_formatting:
            self._set_screen_message(_("Formatting is only available in .sfw files"))
            return
        self.doc.insert_line_above(marker)

    def _cmd_bold(self) -> None:
        self._insert_control(CTRL_BOLD)

    def _cmd_underline(self) -> None:
        self._insert_control(CTRL_UNDERLINE)

    def _cmd_elongate(self) -> None:
        self._insert_control(CTRL_ELONGATE)

    def _cmd_superscript(self) -> None:
        self._insert_control(CTRL_SUPER)

    def _cmd_subscript(self) -> None:
        self._insert_control(CTRL_SUB)

    def _cmd_center(self) -> None:
        self._insert_control(CTRL_CENTER)

    def _cmd_flush_right(self) -> None:
        self._insert_control(CTRL_RIGHT)

    def _cmd_paragraph_mark(self) -> None:
        self._insert_control(CTRL_PARA)

    def _cmd_merge_field(self) -> None:
        self._insert_control(CTRL_MERGE)

    def _cmd_form_blank(self) -> None:
        self._insert_control(CTRL_FORM)

    def _cmd_header(self) -> None:
        self._insert_structure_marker(CTRL_HEADER)

    def _cmd_footer(self) -> None:
        self._insert_structure_marker(CTRL_FOOTER)

    def _is_slide_document(self) -> bool:
        from safari_core.slide_detect import (
            is_slide_filename,
            looks_like_slide_markdown,
        )

        return is_slide_filename(self.state.filename) or looks_like_slide_markdown(
            "\n".join(self.state.buffer)
        )

    def _cmd_eject(self) -> None:
        if self._is_slide_document():
            self._insert_slide_separator()
        else:
            self._insert_structure_marker(CTRL_EJECT)

    def _insert_slide_separator(self) -> None:
        s = self.state
        row = s.cursor_row + 1
        s.buffer[row:row] = ["", "---", ""]
        s.cursor_row = min(row + 2, len(s.buffer) - 1)
        s.cursor_col = 0
        s.modified = True
        self._set_screen_message(_("Inserted slide break"))

    # ------------------------------------------------------------------
    # Prompts (Find, Replace, heading level, chain file, title)
    # ------------------------------------------------------------------

    @property
    def _prompt_active(self) -> bool:
        return (
            self._search_active
            or self._replace_active
            or self._heading_active
            or self._chain_active
            or self._title_active
        )

    def _prompt_search(self) -> None:
        self._search_active = True
        self._input_buffer = ""
        self._set_screen_message("Find: ")

    def _prompt_replace(self) -> None:
        self._replace_active = True
        self._input_buffer = ""
        self._set_screen_message("Replace with: ")

    def _prompt_heading(self) -> None:
        """Prompt for heading level and insert CTRL_HEADING + digit."""
        self._set_screen_message("Heading level (1-9): ")
        self._search_active = False
        self._replace_active = False
        self._heading_active = True
        self._input_buffer = ""

    def _prompt_chain(self) -> None:
        """Prompt for chain filename."""
        self._set_screen_message("Chain to file: ")
        self._chain_active = True
        self._input_buffer = ""

    def _prompt_title(self) -> None:
        """Prompt for a document display title (stored without filesystem save)."""
        current = self.state.doc_title or ""
        self._set_screen_message(f"Document title: {current}█")
        self._title_active = True
        self._input_buffer = current

    def _current_prompt(self) -> str:
        if self._search_active:
            return "Find: "
        if self._replace_active:
            return "Replace with: "
        if self._heading_active:
            return "Heading level (1-9): "
        if self._chain_active:
            return "Chain to file: "
        if self._title_active:
            return "Document title: "
        return ""

    def _handle_prompt_key(self, event: events.Key) -> None:
        key = event.key.lower()
        event.stop()

        if key == "escape":
            self._search_active = False
            self._replace_active = False
            self._heading_active = False
            self._chain_active = False
            self._title_active = False
            self._input_buffer = ""
            self._set_screen_message(_("Cancelled"))
        elif key == "enter":
            self._finish_prompt()
        elif key == "backspace":
            self._input_buffer = self._input_buffer[:-1]
            self._set_screen_message(self._current_prompt() + self._input_buffer + "█")
        elif event.character and event.character.isprintable():
            max_len = 1 if self._heading_active else (60 if self._title_active else 37)
            if len(self._input_buffer) < max_len:
                self._input_buffer += event.character
                self._set_screen_message(
                    self._current_prompt() + self._input_buffer + "█"
                )
        self._after_change()

    def _finish_prompt(self) -> None:
        s = self.state
        if self._search_active:
            s.search_string = self._input_buffer
            self._search_active = False
            s.last_search_row = 0
            s.last_search_col = 0
            if self._find_next():
                self._set_screen_message(
                    f"Find: {s.search_string!r} — F3=next, Alt+H=replace"
                )
        elif self._replace_active:
            s.replace_string = self._input_buffer
            self._replace_active = False
            self._set_screen_message(
                f"Replace: {s.replace_string!r} — Alt+N=one, Alt+R=all"
            )
        elif self._heading_active:
            self._heading_active = False
            level = self._input_buffer.strip()
            if level and level in "123456789":
                s.undo.begin(s, "structure")
                self.doc.insert_line_above(CTRL_HEADING + level)
                self._set_screen_message(f"Heading level {level} inserted")
            else:
                self._set_screen_message("Cancelled — level must be 1-9")
        elif self._chain_active:
            self._chain_active = False
            filename = self._input_buffer.strip()
            if filename:
                s.undo.begin(s, "structure")
                s.buffer.append(CTRL_CHAIN + filename)
                self.doc.doc_end()
                s.modified = True
                self._set_screen_message(f"Chain: {filename}")
            else:
                self._set_screen_message(_("Cancelled"))
        elif self._title_active:
            self._title_active = False
            title = self._input_buffer.strip()
            s.doc_title = title
            self._update_status()
            label = title if title else "(cleared)"
            self._set_screen_message(f"Document title set: {label}")

    # ------------------------------------------------------------------
    # Search & replace
    # ------------------------------------------------------------------

    def _cmd_find_next(self) -> None:
        self._find_next()

    def _find_next(self, wrap: bool = True) -> bool:
        """Find the next occurrence of the search string after the cursor."""
        needle = self.state.search_string
        if not needle:
            self._set_screen_message(_("No search string set — press Ctrl+F"))
            return False
        found, wrapped = self.doc.find_next(needle, wrap)
        if not found:
            self._set_screen_message(_("Not found: {needle!r}").format(needle=needle))
        elif wrapped:
            self._set_screen_message(f"Found (wrapped): {needle!r}")
        else:
            self._set_screen_message(f"Found: {needle!r}")
        return found

    def _find_in_line(self, line: str, needle: str, start: int = 0) -> int:
        from safari_writer.editor.document import find_in_line

        return find_in_line(line, needle, start)

    def _replace_all_in_line_from(
        self, line: str, needle: str, repl: str, start: int
    ) -> tuple[str, int]:
        from safari_writer.editor.document import replace_all_in_line_from

        return replace_all_in_line_from(line, needle, repl, start)

    def _replace_current_and_find_next(self) -> None:
        """Replace the match at the cursor (if any), then find the next one."""
        s = self.state
        if not s.search_string:
            self._set_screen_message("No search string — press Ctrl+F first")
            return
        self.doc.replace_at_cursor(s.search_string, s.replace_string)
        self._find_next(wrap=True)

    def _global_replace(self) -> None:
        """Replace every match from the cursor to the end of the document."""
        s = self.state
        needle = s.search_string
        if not needle:
            self._set_screen_message("No search string — press Ctrl+F first")
            return
        count = self.doc.replace_all_from_cursor(needle, s.replace_string)
        if count:
            self._set_screen_message(f"Replaced {count} occurrence(s)")
        else:
            self._set_screen_message(_("Not found: {needle!r}").format(needle=needle))

    # ------------------------------------------------------------------
    # App-level commands
    # ------------------------------------------------------------------

    def _cmd_help(self) -> None:
        from safari_writer.screens.editor import HELP_CONTENT_PLAIN, HelpScreen

        if self.state.allows_formatting:
            self.app.push_screen(HelpScreen())
        else:
            self.app.push_screen(
                HelpScreen(
                    title="=== SAFARI WRITER — KEY COMMANDS ===",
                    content=HELP_CONTENT_PLAIN,
                )
            )

    def _cmd_save(self) -> None:
        self._app_host()._action_save_via_safari_dos()

    def _cmd_print(self) -> None:
        self._app_host()._action_print()

    def _cmd_preview_slides(self) -> None:
        self._app_host()._action_preview_slides()

    def _cmd_escape(self) -> None:
        if getattr(self.app, "_fed_compose_active", False):
            self.app.finish_fed_compose()  # type: ignore[attr-defined]
        else:
            self.app.pop_screen()

    def _run_macro(self) -> None:
        """Open the macro picker and insert the selected .BAS macro's output."""
        from safari_basic.runner import MacroRunner
        from safari_core.screens.macro_picker import MacroPickerScreen

        s = self.state
        sel_start = s.selection_anchor
        sel_end = (s.cursor_row, s.cursor_col) if sel_start is not None else None
        context = MacroRunner.build_context(
            document_lines=list(s.buffer),
            cursor_row=s.cursor_row,
            cursor_col=s.cursor_col,
            selection_start=sel_start,
            selection_end=sel_end,
            clipboard=s.clipboard,
            current_post=None,
        )

        def _on_picked(path: object) -> None:
            if not isinstance(path, Path):
                self._set_screen_message(_("Macro cancelled"))
                return
            output, error = MacroRunner.run(path, context)
            if error:
                self._set_screen_message(error)
                return
            if not output:
                self._set_screen_message(
                    _("Macro ran: {name} (no output)").format(name=path.stem)
                )
                return
            s.undo.begin(s, "macro")
            self.doc.delete_selection()
            self.doc.insert_text(output)
            self._set_screen_message(
                _("Macro: {name} — {count} line(s) inserted").format(
                    name=path.stem, count=len(output.split("\n"))
                )
            )
            self._after_change()

        self.app.push_screen(MacroPickerScreen(), _on_picked)

    def _run_program(self) -> None:
        """Run the current buffer as a program based on its file profile."""
        from safari_writer.screens.file_ops import FilePromptScreen

        profile = self.state.file_profile
        if not is_runnable_profile(profile):
            self._set_screen_message(_("No runner available for this file type"))
            return
        source = "\n".join(self.state.buffer)
        working_path = (
            Path(self.state.filename).resolve() if self.state.filename else None
        )
        if program_may_need_stdin(source, profile):
            self.app.push_screen(
                FilePromptScreen(_("Program Input (use \\n for new lines)")),
                callback=lambda value: self._run_program_with_stdin(
                    source, profile, working_path, value
                ),
            )
            return
        self._show_program_output(source, profile, working_path, stdin_text="")

    def _run_program_with_stdin(
        self,
        source: str,
        profile: FileProfile,
        working_path: Path | None,
        raw_stdin: str | None,
    ) -> None:
        if raw_stdin is None:
            self._set_screen_message(_("Execution cancelled"))
            return
        self._show_program_output(
            source, profile, working_path, stdin_text=decode_stdin_text(raw_stdin)
        )

    def _show_program_output(
        self,
        source: str,
        profile: FileProfile,
        working_path: Path | None,
        *,
        stdin_text: str,
    ) -> None:
        from safari_core.screens.output_screen import OutputScreen

        result = run_program_source(
            source,
            profile=profile,
            filename=self.state.filename,
            working_path=working_path,
            stdin_text=stdin_text,
        )
        self.app.push_screen(OutputScreen(result.output, title=result.title))
