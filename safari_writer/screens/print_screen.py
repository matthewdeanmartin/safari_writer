"""Print / Export screens — modal menu and ANSI preview."""

from __future__ import annotations

from collections.abc import Sequence

from rich.markup import escape
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import ModalScreen, Screen
from textual.widgets import Static

import safari_core.locale_info as _locale_info
from safari_core.file_types import HighlightProfile
from safari_core.mail_merge_db import MailMergeDB
from safari_writer.editor.codes import (
    CTRL_MERGE,
)
from safari_writer.preview_render import (
    is_page_rule,
    render_document,
    render_inline,
    strip_inline,
)
from safari_writer.state import AppState, GlobalFormat


def _(s: str) -> str:
    return _locale_info.get_translation().gettext(s)


# -----------------------------------------------------------------------
# Print / Export menu
# -----------------------------------------------------------------------

PRINT_CSS = """
PrintScreen {
    align: center middle;
}

#print-dialog {
    width: 44;
    height: 19;
    border: solid $primary;
    background: $surface;
    padding: 1 2;
}

#print-title {
    text-align: center;
    text-style: bold;
    color: $accent;
    margin-bottom: 1;
}

.print-option {
    height: 1;
}

#print-hint {
    text-align: center;
    color: $text-muted;
    margin-top: 1;
}
"""


class PrintScreen(ModalScreen[str | None]):
    """Modal dialog offering print/export options.

    Dismisses with one of: "ansi", "markdown", "postscript", "pdf",
    "slides", "slides_preview", or None.
    """

    CSS = PRINT_CSS

    def __init__(
        self,
        highlight_profile: HighlightProfile,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self.highlight_profile = highlight_profile

    def compose(self) -> ComposeResult:
        with Container(id="print-dialog"):
            yield Static(_("*** PRINT / EXPORT ***"), id="print-title")
            yield Static("[bold underline]A[/]  ANSI Preview", classes="print-option")
            if self.highlight_profile != HighlightProfile.MARKDOWN:
                yield Static(
                    "[bold underline]M[/]  Export to Markdown (.md)",
                    classes="print-option",
                )
            yield Static(
                "[bold underline]P[/]  Export to PostScript (.ps)",
                classes="print-option",
            )
            yield Static(
                "[bold underline]D[/]  Export to PDF (.pdf)", classes="print-option"
            )
            yield Static(
                "[bold underline]H[/]  Export to HTML (.html)", classes="print-option"
            )
            yield Static(
                "[bold underline]S[/]  Export to Slides (.slides.md)",
                classes="print-option",
            )
            yield Static(
                "[bold underline]V[/]  Preview in Safari Slides",
                classes="print-option",
            )
            yield Static(
                "[bold underline]T[/]  Post to Mastodon (Toot)",
                classes="print-option",
            )
            yield Static(
                "[bold underline]G[/]  Git Publish (commit & push)",
                classes="print-option",
            )
            yield Static("R=Return  Esc=Cancel", id="print-hint")

    def on_key(self, event: events.Key) -> None:
        if event.key == "a":
            self.dismiss("ansi")
        elif event.key == "m" and self.highlight_profile != HighlightProfile.MARKDOWN:
            self.dismiss("markdown")
        elif event.key == "p":
            self.dismiss("postscript")
        elif event.key == "d":
            self.dismiss("pdf")
        elif event.key == "h":
            self.dismiss("html")
        elif event.key == "s":
            self.dismiss("slides")
        elif event.key == "v":
            self.dismiss("slides_preview")
        elif event.key == "t":
            self.dismiss("mastodon")
        elif event.key == "g":
            self.dismiss("git")
        elif event.key in ("escape", "r"):
            self.dismiss(None)
        event.stop()


# -----------------------------------------------------------------------
# ANSI Print Preview
# -----------------------------------------------------------------------

PREVIEW_CSS = """
PrintPreviewScreen {
    background: $surface;
}

#preview-header {
    dock: top;
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}

#preview-footer {
    dock: bottom;
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}

#preview-body {
    height: 1fr;
    overflow-y: auto;
}
"""


class PrintPreviewScreen(Screen):
    """Full-screen read-only ANSI preview of the document."""

    CSS = PREVIEW_CSS

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._rendered_lines: list[Text] = []
        self._scroll_offset = 0
        self._total_pages = 1

    def compose(self) -> ComposeResult:
        yield Static("", id="preview-header")
        yield Static("", id="preview-body")
        yield Static(
            " PgUp/PgDn  Up/Down  Home/End  Esc=Close",
            id="preview-footer",
        )

    def on_mount(self) -> None:
        self._rendered_lines = render_preview_lines(
            self.state.buffer,
            self.state.fmt,
            self.state.mail_merge_db,
            self.state.highlight_profile,
        )
        self._total_pages = _count_pages(self._rendered_lines)
        self._update_view()

    def _update_view(self) -> None:
        height = max(1, self.size.height - 2)  # minus header + footer
        visible = self._rendered_lines[
            self._scroll_offset : self._scroll_offset + height
        ]
        self.query_one("#preview-body", Static).update(Text("\n").join(visible))

        page = _page_at_line(self._rendered_lines, self._scroll_offset)
        self.query_one("#preview-header", Static).update(
            f" PRINT PREVIEW — Page {page}/{self._total_pages}"
            f"   Line {self._scroll_offset + 1}/{len(self._rendered_lines)}"
        )

    def on_key(self, event: events.Key) -> None:
        height = max(1, self.size.height - 2)
        max_offset = max(0, len(self._rendered_lines) - height)

        if event.key in ("escape", "r"):
            self.app.pop_screen()
        elif event.key == "up":
            self._scroll_offset = max(0, self._scroll_offset - 1)
            self._update_view()
        elif event.key == "down":
            self._scroll_offset = min(max_offset, self._scroll_offset + 1)
            self._update_view()
        elif event.key == "pageup":
            self._scroll_offset = max(0, self._scroll_offset - height)
            self._update_view()
        elif event.key == "pagedown":
            self._scroll_offset = min(max_offset, self._scroll_offset + height)
            self._update_view()
        elif event.key == "home":
            self._scroll_offset = 0
            self._update_view()
        elif event.key == "end":
            self._scroll_offset = max_offset
            self._update_view()

        event.stop()

    def on_resize(self) -> None:
        self._update_view()


# -----------------------------------------------------------------------
# Toot / Mastodon preview + confirm screen
# -----------------------------------------------------------------------

TOOT_PREVIEW_CSS = """
TootPreviewScreen {
    background: $surface;
}

#toot-header {
    dock: top;
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}

#toot-footer {
    dock: bottom;
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}

#toot-top {
    height: 2fr;
    border-bottom: solid $accent;
    overflow-y: auto;
    padding: 1 4;
    max-width: 80;
}

#toot-bottom {
    height: 1fr;
    overflow-y: auto;
    padding: 1 4;
}
"""

_TOOT_CHAR_LIMIT = 500


class TootPreviewScreen(ModalScreen[bool]):
    """Full-screen preview of the toot before sending.

    Top half: the toot text with character count and active account.
    Bottom half: spell-check results.
    Enter or O to send; Esc or Q to cancel.
    """

    CSS = TOOT_PREVIEW_CSS

    def __init__(
        self,
        text: str,
        account_label: str,
        doc_language: str | None,
        doc_name: str = "",
    ) -> None:
        super().__init__()
        self._text = text
        self._account_label = account_label
        self._doc_language = doc_language
        self._doc_name = doc_name

    def compose(self) -> ComposeResult:
        char_count = len(self._text)
        over = char_count - _TOOT_CHAR_LIMIT
        count_label = (
            f"[bold red]{char_count}/{_TOOT_CHAR_LIMIT} OVER {over}[/]"
            if over > 0
            else f"{char_count}/{_TOOT_CHAR_LIMIT}"
        )
        doc_part = f"  Doc: {self._doc_name}" if self._doc_name else ""
        yield Static(
            f" POSTING AS: {escape(self._account_label)}{escape(doc_part)}"
            f"  |  {count_label}",
            id="toot-header",
        )
        yield Container(
            Static(self._text, id="toot-text", markup=False),
            id="toot-top",
        )
        yield Container(
            Static("Checking spelling...", id="toot-spell"),
            id="toot-bottom",
        )
        yield Static(
            f" Posting as: {self._account_label}  |  Enter/O=Send  Esc/Q=Cancel",
            id="toot-footer",
        )

    def on_mount(self) -> None:
        self._run_spellcheck()

    def _run_spellcheck(self) -> None:
        from safari_writer.proofing import check_word, extract_words, make_checker

        checker = make_checker(self._doc_language)
        lines = self._text.splitlines()
        words = extract_words(lines)
        bad: list[str] = []
        for _row, _col, word in words:
            if not check_word(word, checker, set(), set()):
                bad.append(word)

        spell_widget = self.query_one("#toot-spell", Static)
        if checker is None:
            spell_widget.update(
                "[dim]Spell checker not available (install pyenchant)[/dim]"
            )
            return
        if not bad:
            spell_widget.update("[green]No spelling errors found.[/green]")
            return

        # Deduplicate preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for w in bad:
            if w.lower() not in seen:
                seen.add(w.lower())
                unique.append(w)

        lines_out = ["[bold]Possible spelling errors:[/bold]", ""]
        for word in unique:
            lines_out.append(f"  [red]{escape(word)}[/red]")
        spell_widget.update("\n".join(lines_out))

    def on_key(self, event: events.Key) -> None:
        if event.key in ("enter", "o"):
            self.dismiss(True)
        elif event.key in ("escape", "q"):
            self.dismiss(False)
        event.stop()


# -----------------------------------------------------------------------
# Document rendering engine
# -----------------------------------------------------------------------

# The engine lives in safari_writer.preview_render and builds rich Text
# lines. The string functions below are kept for the CLI ("export ansi") and
# older callers: they return Rich markup.


def render_preview_lines(
    buffer: list[str],
    fmt: GlobalFormat,
    db: MailMergeDB | None,
    highlight_profile: HighlightProfile = HighlightProfile.SAFARI_WRITER,
) -> list[Text]:
    """Preview lines as styled Text, with mail merge applied when applicable.

    If the buffer has merge markers and a database with records is loaded,
    renders one copy per record, separated by a record rule.
    """
    if highlight_profile == HighlightProfile.MARKDOWN:
        return _render_markdown_text(buffer, fmt)
    if not _buffer_has_merge_markers(buffer) or db is None or not db.records:
        return render_document(buffer, fmt)
    all_lines: list[Text] = []
    for rec_idx, record in enumerate(db.records):
        if rec_idx > 0:
            rule_width = max(fmt.right_margin, 40)
            all_lines.append(
                Text(f"{'═' * rule_width}  Record {rec_idx + 1}", style="bold cyan")
            )
        all_lines.extend(render_document(_apply_record(buffer, record), fmt))
    return all_lines


def _render_document(buffer: list[str], fmt: GlobalFormat) -> list[str]:
    """Preview lines as Rich markup strings (see ``render_document``)."""
    return [line.markup for line in render_document(buffer, fmt)]


def _render_inline(
    text: str, fmt_state: dict[str, bool]
) -> tuple[str, dict[str, bool]]:
    """One line's inline formatting as Rich markup (see ``render_inline``)."""
    styled, fmt_state = render_inline(text, fmt_state)
    return styled.markup, fmt_state


def _strip_inline(text: str) -> str:
    return strip_inline(text)


def _render_with_mail_merge(
    buffer: list[str],
    fmt: GlobalFormat,
    db: MailMergeDB | None,
    highlight_profile: HighlightProfile = HighlightProfile.SAFARI_WRITER,
) -> list[str]:
    """Like ``render_preview_lines`` but returns Rich markup strings."""
    return [
        line.markup
        for line in render_preview_lines(buffer, fmt, db, highlight_profile)
    ]


def _buffer_has_merge_markers(buffer: list[str]) -> bool:
    """Return True if any line contains a mail merge marker."""
    return any(CTRL_MERGE in line for line in buffer)


def _render_markdown_text(buffer: list[str], fmt: GlobalFormat) -> list[Text]:
    """Render a Markdown buffer with Rich's Markdown renderer, paginated."""
    from rich.console import Console
    from rich.markdown import Markdown

    from safari_writer.preview_render import _paginate

    left = fmt.left_margin
    width = max(fmt.right_margin - left, 10)
    console = Console(
        width=width, force_terminal=True, color_system="standard", no_color=False
    )
    with console.capture() as capture:
        console.print(Markdown("\n".join(buffer)))
    lines = [
        Text(" " * left) + Text.from_ansi(line)
        for line in capture.get().splitlines()
    ]
    # Markdown files have no AtariWriter headers/footers, but still paginate.
    return _paginate(lines, fmt, "", "")


def _apply_record(buffer: list[str], record: list[str]) -> list[str]:
    """Substitute merge markers in buffer with values from one record."""
    merged: list[str] = []
    for line in buffer:
        out: list[str] = []
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == CTRL_MERGE:
                i += 1
                digits: list[str] = []
                while i < len(line) and line[i].isdigit():
                    digits.append(line[i])
                    i += 1
                if digits:
                    field_num = int("".join(digits))
                    if 1 <= field_num <= len(record):
                        out.append(record[field_num - 1])
                    else:
                        out.append(f"<<@{field_num}>>")
                else:
                    out.append("<<@?>>")
                continue
            out.append(ch)
            i += 1
        merged.append("".join(out))
    return merged


def _count_pages(rendered: Sequence[Text | str]) -> int:
    """Count pages by looking for page separator rules."""
    return 1 + sum(1 for line in rendered if is_page_rule(line))


def _page_at_line(rendered: Sequence[Text | str], offset: int) -> int:
    """Determine which page a given scroll offset falls on."""
    return 1 + sum(1 for line in rendered[:offset] if is_page_rule(line))
