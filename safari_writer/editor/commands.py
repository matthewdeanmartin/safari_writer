"""Key map for the editor: which key runs which command, and how.

The view looks up ``KEYMAP[event.key]`` and runs the named ``EditorArea``
method through one dispatcher. The dispatcher applies the flags here, so
individual commands don't repeat read-only checks, selection handling or
undo bookkeeping.

Terminal traps (see ``spec/learnings/``): Ctrl+M is Enter, Ctrl+[ is Escape,
Ctrl+H is often Backspace, Ctrl+V arrives as a paste event, and Alt+F-keys
and Alt+arrows are unreliable. Don't bind those.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = ["KEYMAP", "TYPE_COMMAND", "Command"]

SelectionMode = Literal["keep", "clear", "extend"]


@dataclass(frozen=True)
class Command:
    """How to run one editor command.

    Attributes:
        method: ``EditorArea`` method to call (no arguments, except typing).
        writes: Blocked, with a message, when the document is read-only.
        undo: Undo step kind. ``None`` records no undo step. Only "type"
            steps coalesce with each other.
        selection: "clear" drops the selection first, "extend" anchors it
            (Shift+movement), "keep" leaves it for the command to use.
        vertical: Up/Down-style movement that keeps the remembered column.
    """

    method: str
    writes: bool = False
    undo: str | None = None
    selection: SelectionMode = "keep"
    vertical: bool = False


def _move(method: str, *, vertical: bool = False) -> Command:
    return Command(method, selection="clear", vertical=vertical)


def _extend(method: str, *, vertical: bool = False) -> Command:
    return Command(method, selection="extend", vertical=vertical)


def _edit(method: str, undo: str) -> Command:
    return Command(method, writes=True, undo=undo)


TYPE_COMMAND = Command("_cmd_type", writes=True, undo="type")

KEYMAP: dict[str, Command] = {
    "f1": Command("_cmd_help"),
    # -- movement ---------------------------------------------------------
    "up": _move("_cmd_up", vertical=True),
    "down": _move("_cmd_down", vertical=True),
    "left": _move("_cmd_left"),
    "right": _move("_cmd_right"),
    "ctrl+left": _move("_cmd_word_left"),
    "ctrl+right": _move("_cmd_word_right"),
    "home": _move("_cmd_home"),
    "end": _move("_cmd_end"),
    "ctrl+home": _move("_cmd_doc_home"),
    "ctrl+end": _move("_cmd_doc_end"),
    "pageup": _move("_cmd_page_up", vertical=True),
    "pagedown": _move("_cmd_page_down", vertical=True),
    # -- selection ----------------------------------------------------------
    "shift+up": _extend("_cmd_up", vertical=True),
    "shift+down": _extend("_cmd_down", vertical=True),
    "shift+left": _extend("_cmd_left"),
    "shift+right": _extend("_cmd_right"),
    "shift+home": _extend("_cmd_home"),
    "shift+end": _extend("_cmd_end"),
    "shift+ctrl+home": _extend("_cmd_doc_home"),
    "shift+ctrl+end": _extend("_cmd_doc_end"),
    # -- tabs -----------------------------------------------------------------
    # Tab writes only in Insert mode, so the command checks read-only itself.
    "tab": Command("_cmd_tab", undo="tab", selection="clear"),
    "ctrl+t": Command("_tab_toggle", selection="clear"),
    "ctrl+shift+t": Command("_tab_clear_all", selection="clear"),
    # -- modes ----------------------------------------------------------------
    "insert": Command("_cmd_toggle_insert"),
    # -- editing --------------------------------------------------------------
    "enter": _edit("_cmd_enter", "enter"),
    "backspace": _edit("_cmd_backspace", "backspace"),
    "delete": _edit("_cmd_delete", "delete"),
    "shift+delete": Command(
        "_cmd_delete_to_eol", writes=True, undo="delete_eol", selection="clear"
    ),
    "ctrl+shift+delete": Command(
        "_cmd_delete_to_eof", writes=True, undo="delete_eof", selection="clear"
    ),
    "shift+f3": Command(
        "_cmd_toggle_case", writes=True, undo="case", selection="clear"
    ),
    "ctrl+z": Command("_undo", writes=True, selection="clear"),
    "ctrl+y": Command("_redo", writes=True, selection="clear"),
    # -- block operations (Ctrl+X/C/V are priority bindings on the widget) ----
    "alt+w": Command("_word_count"),
    "alt+a": _edit("_cmd_alphabetize", "alphabetize"),
    # -- search & replace -----------------------------------------------------
    "ctrl+f": Command("_prompt_search"),
    "f3": Command("_cmd_find_next"),
    "alt+h": Command("_prompt_replace"),
    "alt+n": _edit("_replace_current_and_find_next", "replace"),
    "alt+r": _edit("_global_replace", "global_replace"),
    # -- inline formatting (.sfw only; the command explains otherwise) -------
    "ctrl+b": _edit("_cmd_bold", "format"),
    "ctrl+u": _edit("_cmd_underline", "format"),
    "ctrl+g": _edit("_cmd_elongate", "format"),
    "alt+u": _edit("_cmd_superscript", "format"),
    "alt+d": _edit("_cmd_subscript", "format"),
    "ctrl+e": _edit("_cmd_center", "format"),
    "ctrl+r": _edit("_cmd_flush_right", "format"),
    "alt+p": _edit("_cmd_paragraph_mark", "format"),
    "alt+m": _edit("_cmd_merge_field", "format"),
    "alt+f": _edit("_cmd_form_blank", "format"),
    # -- document structure ---------------------------------------------------
    "ctrl+shift+h": _edit("_cmd_header", "structure"),
    "ctrl+shift+f": _edit("_cmd_footer", "structure"),
    "ctrl+shift+s": Command("_prompt_heading", writes=True),
    "ctrl+shift+e": _edit("_cmd_eject", "structure"),
    "ctrl+shift+c": Command("_prompt_chain", writes=True),
    "ctrl+shift+n": Command("_prompt_title", writes=True),
    # -- app-level --------------------------------------------------------------
    "ctrl+s": Command("_cmd_save"),
    "ctrl+p": Command("_cmd_print"),
    "ctrl+backslash": Command("_run_macro", writes=True),
    "f5": Command("_run_program"),
    "f7": Command("_cmd_preview_slides"),
    "escape": Command("_cmd_escape", selection="clear"),
}
