"""Editor screen: the editing workspace around ``EditorArea``.

The widget itself lives in ``safari_writer.editor.view``; this module holds
the screen (tab bar, message/status/help bars), the F1 help overlay and the
help texts. Formatting-code constants are re-exported here for older imports;
new code should import them from ``safari_writer.editor.codes``.
"""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import ModalScreen, Screen
from textual.widgets import Static

import safari_core.locale_info as _locale_info
from safari_core.file_types import StorageMode
from safari_core.program_runner import is_runnable_profile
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
from safari_writer.editor.view import DEFAULT_TAB_STOPS, EditorArea
from safari_writer.keyboard_state import caps_lock_on
from safari_writer.state import AppState

__all__ = [
    "CTRL_BOLD",
    "CTRL_CENTER",
    "CTRL_CHAIN",
    "CTRL_EJECT",
    "CTRL_ELONGATE",
    "CTRL_FOOTER",
    "CTRL_FORM",
    "CTRL_GLYPHS",
    "CTRL_HEADER",
    "CTRL_HEADING",
    "CTRL_MERGE",
    "CTRL_PARA",
    "CTRL_RIGHT",
    "CTRL_SUB",
    "CTRL_SUPER",
    "CTRL_UNDERLINE",
    "DEFAULT_TAB_STOPS",
    "TOGGLE_MARKERS",
    "EditorArea",
    "EditorScreen",
    "HelpScreen",
]


def _(s: str) -> str:
    return _locale_info.get_translation().gettext(s)


# How often the status bar re-checks Caps Lock (it sends no key event).
CAPS_POLL_SECONDS = 0.5

# Lines scanned when deciding whether a document is a slide deck.
SLIDE_CHECK_LINES = 200

EDITOR_CSS = """
EditorScreen {
    background: $surface;
}

#tab-bar {
    dock: top;
    height: 1;
    background: $surface;
    color: $accent;
    padding: 0 1;
}

EditorArea {
    height: 1fr;
    background: $surface;
    overflow-y: auto;
}

#message-bar {
    height: 1;
    background: $accent;
    color: $text;
    text-style: bold;
    padding: 0 1;
}

#status-bar {
    height: 1;
    background: $secondary;
    color: $text;
    padding: 0 1;
}

#help-bar {
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}

#editor-footer {
    dock: bottom;
    height: 3;
    layout: vertical;
}

"""

HELP_CSS = """
HelpScreen {
    align: center middle;
}

#help-dialog {
    width: 80;
    height: auto;
    max-height: 90%;
    border: solid $primary;
    background: $surface;
    padding: 1 2;
}

#help-title {
    text-align: center;
    text-style: bold;
    color: $accent;
    margin-bottom: 1;
}

#help-content {
    height: 1fr;
    color: $foreground;
}

#help-footer {
    text-align: center;
    color: $text-muted;
    margin-top: 1;
}
"""

HELP_TEXT = (
    "^X Cut  ^C Copy  ^V Paste  ^F Find  ^S Save  ^B Bold  ^U Underline  "
    "^E Center  ^G Elongate  F1 Help  Esc Menu"
)
HELP_TEXT_PLAIN = (
    "^X Cut  ^C Copy  ^V Paste  ^F Find  ^Z Undo  "
    "^S Save  ^P Print/Export  F1 Help  Esc Menu"
)
HELP_TEXT_FED = (
    "^X Cut  ^C Copy  ^V Paste  ^F Find  ^Z Undo  "
    "^S Save  ^P Post/Export  F1 Help  Esc Cancel"
)
HELP_TEXT_RUNNABLE = (
    "F5 Run  ^P Print/Export  ^S Save  ^F Find  ^Z Undo  F1 Help  Esc Menu"
)
HELP_TEXT_SLIDES = (
    "F7 Preview Slides  ^P Print/Export  ^S Save  ^F Find  "
    "^Shift+E New Slide  ^Shift+N Deck Title  F1 Help  Esc Menu"
)
EDITOR_RESERVED_LINES = 4

# -----------------------------------------------------------------------
# Textual reserved keys (do not rebind without care):
#   Ctrl+Q   quit (App default, priority)
#   Ctrl+C   copy text / help-quit (App + Screen default)
#   Ctrl+P   command palette (App.COMMAND_PALETTE_BINDING)
#   Tab      focus next widget (Screen default)
#   Shift+Tab focus previous widget (Screen default)
#   Ctrl+I   alias for Tab (terminal limitation)
#   Ctrl+J   alias for Enter (terminal limitation)
#   Ctrl+M   alias for Enter (terminal limitation)
# -----------------------------------------------------------------------

HELP_CONTENT = """\
NAVIGATION
  Arrow keys              Move cursor (Up/Down follow wrapped lines)
  Shift+Arrow             Extend selection
  Shift+Home/End          Extend to line start/end
  Shift+Ctrl+Home/End     Extend to file start/end
  Ctrl+Left/Right         Jump word
  Home / End              Line start / end
  Ctrl+Home/End           Top / bottom of file
  Page Up/Down            Scroll page
  Tab                     Jump to next tab stop
  Ctrl+T                  Toggle tab stop at cursor column
  Ctrl+Shift+T            Clear all tab stops

EDITING
  Insert                  Toggle Insert / Type-over mode
  Shift+F3                Toggle case of character at cursor
  Alt+P                   Insert paragraph mark (¶)
  Enter                   New line (hard carriage return)

DELETION
  Backspace               Delete before cursor (or selection)
  Delete                  Delete at cursor (or selection)
  Shift+Delete            Delete to end of line
  Ctrl+Z                  Undo
  Ctrl+Y                  Redo
  Ctrl+Shift+Delete       Delete to end of file

BLOCK OPERATIONS
  Ctrl+X                  Cut selection (or line) to clipboard
  Ctrl+C                  Copy selection (or line) to clipboard
  Ctrl+V                  Paste clipboard (replaces selection)
  Alt+W                   Word count (selection or whole file)
  Alt+A                   Alphabetize selected lines (or all)

SEARCH & REPLACE
  Ctrl+F                  Find (prompt for search string)
  F3                      Find next occurrence
  Alt+H                   Set replacement string
  Alt+N                   Replace current, find next
  Alt+R                   Global replace to end of file

INLINE FORMATTING (SFW files only)
  Ctrl+B                  Bold toggle          ← marker
  Ctrl+U                  Underline toggle     ▄ marker
  Ctrl+G                  Elongated toggle     E marker
  Alt+U                   Superscript toggle   ↑ marker
  Alt+D                   Subscript toggle     ↓ marker
  Ctrl+E                  Center line          ↔ marker
  Ctrl+R                  Flush right          →→ marker
  Alt+P                   Paragraph indent     ¶ marker
  Alt+M                   Mail merge field     @ marker

DOCUMENT STRUCTURE (SFW files only)
  Ctrl+Shift+H            Insert header line
  Ctrl+Shift+F            Insert footer line
  Ctrl+Shift+S            Section heading (level 1-9)
  Ctrl+Shift+E            Page eject / hard break
  Ctrl+Shift+C            Chain print file
  Alt+F                   Form printing blank

OTHER
  Ctrl+P                  Print / Export menu
  Ctrl+Backslash          Run macro (.BAS file)
  F5                      Run program (.BAS, .ASM, .PRG, .PY)
  F1                      Show this help screen
  Escape                  Return to Main Menu

TEXTUAL FRAMEWORK (reserved)
  Ctrl+Q                  Quit application
  Ctrl+C                  Copy text (also editor copy)
  Ctrl+P                  Command palette (overridden)
  Tab/Shift+Tab           Focus widgets (overridden)\
"""

HELP_CONTENT_PLAIN = """\
NAVIGATION
  Arrow keys              Move cursor (Up/Down follow wrapped lines)
  Shift+Arrow             Extend selection
  Shift+Home/End          Extend to line start/end
  Shift+Ctrl+Home/End     Extend to file start/end
  Ctrl+Left/Right         Jump word
  Home / End              Line start / end
  Ctrl+Home/End           Top / bottom of file
  Page Up/Down            Scroll page
  Tab                     Jump to next tab stop
  Ctrl+T                  Toggle tab stop at cursor column
  Ctrl+Shift+T            Clear all tab stops

EDITING
  Insert                  Toggle Insert / Type-over mode
  Shift+F3                Toggle case of character at cursor
  Enter                   New line

DELETION
  Backspace               Delete before cursor (or selection)
  Delete                  Delete at cursor (or selection)
  Shift+Delete            Delete to end of line
  Ctrl+Z                  Undo
  Ctrl+Y                  Redo
  Ctrl+Shift+Delete       Delete to end of file

BLOCK OPERATIONS
  Ctrl+X                  Cut selection (or line) to clipboard
  Ctrl+C                  Copy selection (or line) to clipboard
  Ctrl+V                  Paste clipboard (replaces selection)
  Alt+W                   Word count (selection or whole file)
  Alt+A                   Alphabetize selected lines (or all)

SEARCH & REPLACE
  Ctrl+F                  Find (prompt for search string)
  F3                      Find next occurrence
  Alt+H                   Set replacement string
  Alt+N                   Replace current, find next
  Alt+R                   Global replace to end of file

OTHER
  Ctrl+P                  Print / Export menu
  Ctrl+Backslash          Run macro (.BAS file)
  F1                      Show this help screen
  Escape                  Return to previous screen

TEXTUAL FRAMEWORK (reserved)
  Ctrl+Q                  Quit application
  Ctrl+C                  Copy text (also editor copy)
  Ctrl+P                  Command palette (overridden)\
"""


class HelpScreen(ModalScreen):
    """Full key-command reference, shown as a modal overlay."""

    CSS = HELP_CSS

    def __init__(
        self,
        title: str = "=== SAFARI WRITER — KEY COMMANDS ===",
        content: str = "",
    ) -> None:
        super().__init__()
        self._title = title
        self._content = content or HELP_CONTENT

    def compose(self) -> ComposeResult:
        from textual.containers import Container

        with Container(id="help-dialog"):
            yield Static(self._title, id="help-title")
            yield Static(self._content, id="help-content")
            yield Static("Press any key to close", id="help-footer")

    def on_key(self, event: events.Key) -> None:
        self.dismiss()


class EditorScreen(Screen):
    CSS = EDITOR_CSS

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._message = ""
        self._slide_check: tuple[tuple[str, int], bool] | None = None
        self._last_caps: bool | None = None

    def compose(self) -> ComposeResult:
        yield Static(self._tab_bar_text(), id="tab-bar")
        yield EditorArea(self.state)
        with Container(id="editor-footer"):
            # markup=False: these show file names, search strings and
            # "[Insert]"-style labels that must not be parsed as markup.
            yield Static(
                self._message or _("Welcome to Safari Writer"),
                id="message-bar",
                markup=False,
            )
            yield Static(self._status_text(), id="status-bar", markup=False)
            yield Static(self._help_bar_text(), id="help-bar", markup=False)

    def on_mount(self) -> None:
        self.query_one(EditorArea).focus()
        self.update_status()
        if caps_lock_on() is not None:
            # Pressing Caps Lock sends no event, so check for changes.
            self._last_caps = caps_lock_on()
            self.set_interval(CAPS_POLL_SECONDS, self._poll_caps_lock)

    def _poll_caps_lock(self) -> None:
        caps = caps_lock_on()
        if caps != self._last_caps:
            self._last_caps = caps
            self.update_status()

    def _status_text(self) -> str:
        from safari_core.locale_info import LANGUAGE
        from safari_writer.path_utils import leaf_name

        s = self.state
        mode = "Insert" if s.insert_mode else "Type-over"
        # Terminals never send the Caps Lock key; ask the OS where we can.
        caps_on = caps_lock_on()
        caps = "" if caps_on is None else ("Uppercase" if caps_on else "Lowercase")
        storage = "SFW" if s.storage_mode == StorageMode.FORMATTED else "PLAIN"
        profile_name = s.file_profile.display_name
        lang = s.doc_language or LANGUAGE

        # Document name: title > filename leaf > "(new)"
        if s.doc_title:
            doc_name = s.doc_title
        elif s.filename:
            doc_name = leaf_name(s.filename)
        else:
            doc_name = "(new)"

        # Mastodon account from Safari Fed state
        try:
            fed_state = getattr(self.app, "fed_state", None)
        except Exception:
            fed_state = None
        acct_label = fed_state.account_label if fed_state is not None else ""

        parts = [
            f" [{doc_name}]",
            "[Read Only]" if s.read_only else "",
            f"[{mode}]",
            f"[{caps}]" if caps else "",
            f"[{storage}]",
            f"[{profile_name}]",
            f"[{lang}]",
        ]
        if acct_label:
            parts.append(f"[Masto: {acct_label}]")
        return " ".join(part for part in parts if part)

    def _tab_bar_text(self) -> str:
        try:
            stops = self.query_one(EditorArea).tab_stops
        except Exception:
            stops = DEFAULT_TAB_STOPS
        bar = ""
        for col in range(80):
            bar += "v" if col in stops else " "
        return bar

    def set_message(self, msg: str) -> None:
        self._message = msg
        if self.is_mounted:
            self.query_one("#message-bar", Static).update(msg)

    def update_status(self) -> None:
        if self.is_mounted:
            self.query_one("#status-bar", Static).update(self._status_text())
            self.query_one("#help-bar", Static).update(self._help_bar_text())

    def update_tab_bar(self) -> None:
        if self.is_mounted:
            self.query_one("#tab-bar", Static).update(self._tab_bar_text())

    def _help_bar_text(self) -> str:
        from safari_core.slide_detect import (
            is_slide_filename,
            looks_like_slide_markdown,
        )

        fed_active = (
            hasattr(self.app, "_fed_compose_active") and self.app._fed_compose_active
        )
        if fed_active:
            return HELP_TEXT_FED
        s = self.state
        # Re-check for a slide deck only when the file name or line count
        # changes, and only the first lines: scanning a whole long document on
        # every key costs tens of milliseconds, and a deck shows its slide
        # separators within its first few slides.
        key = (s.filename, len(s.buffer))
        if self._slide_check is None or self._slide_check[0] != key:
            head = "\n".join(s.buffer[:SLIDE_CHECK_LINES])
            is_deck = is_slide_filename(s.filename) or looks_like_slide_markdown(head)
            self._slide_check = (key, is_deck)
        if self._slide_check[1]:
            return HELP_TEXT_SLIDES
        if is_runnable_profile(s.file_profile):
            return HELP_TEXT_RUNNABLE
        if not s.allows_formatting:
            return HELP_TEXT_PLAIN
        return HELP_TEXT
