"""Safari Base admin screen, in the style of dBase III Plus.

One screen, four states, exactly one active at a time and named in the status
bar (see spec/sprints/sprint_06_base_admin_dbase3.md):

- COMMAND: the dot prompt. Commands go to the interpreter in
  ``safari_base.lang``; full-screen commands (BROWSE, APPEND, EDIT, ASSIST,
  HELP, CLEAR, QUIT) are handled here.
- ASSIST: menu bar + pull-downs. Picking an item runs its command, or puts a
  partly built command on the dot prompt for you to finish (that's how the
  original taught the language).
- BROWSE: full-screen grid of the current table.
- FORM: APPEND / EDIT, one record as a form.

Esc never quits: it backs out one level (or clears the command line). QUIT
quits.
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Static

from safari_base.dbf_table import CODEPAGE, Field, coerce_value, data_dir
from safari_base.file.screens import MemoScreen, YesNoScreen
from safari_base.lang.dbf_adapter import TableHandle
from safari_base.lang.environment import Environment
from safari_base.lang.errors import DBaseError
from safari_base.lang.interpreter import Interpreter

__all__ = ["ASSIST_MENUS", "BaseAdminScreen"]

COMMAND, ASSIST, BROWSE, FORM = "COMMAND", "ASSIST", "BROWSE", "FORM"

BANNER = [
    "SAFARI BASE",
    "A dBase III Plus-style command line over your .dbf tables.",
    "Type a command (USE contacts, LIST, BROWSE, HELP) or press F2 for the menus.",
    "",
]

HELP_TEXT = """\
COMMANDS (abbreviate to 4 letters, like dBase)
  USE name           Open a table (name.dbf in the data folder)
  LIST [fields] [FOR cond]   List records      DISPLAY [fields]  Current record
  LIST STRUCTURE     Fields and widths         GO n | GO TOP | GO BOTTOM
  SKIP [n]           Move the record pointer   LOCATE FOR cond / CONTINUE
  REPLACE f WITH x   Change the current record DELETE / RECALL / PACK
  APPEND             Add records (form)        APPEND BLANK  Add an empty record
  EDIT [n]           Change records (form)     BROWSE        Grid of all records
  COUNT [FOR cond]   ? expression              CLEAR         Clear the screen
  CREATE TABLE name (FIELD C(20), AGE N(3,0), ...)   Make a new table
  ASSIST             Menus (also F2)           QUIT          Leave Safari Base
KEYS
  Up/Down recall earlier commands; PgUp/PgDn scroll; Esc clears the line.
  In BROWSE and forms: arrows move, type to edit, F10 saves, Ctrl+U deletes/recalls,
  Esc goes back (asks if something changed). Enter on a memo opens the editor."""

# (menu, [(item, command)]). A command ending in a space is put on the command
# line for you to finish; otherwise it runs at once.
ASSIST_MENUS: list[tuple[str, list[tuple[str, str]]]] = [
    ("Set Up", [("Database file", "USE "), ("Quit Safari Base", "QUIT")]),
    ("Create", [("Database file", "CREATE TABLE ")]),
    (
        "Update",
        [
            ("Append", "APPEND"),
            ("Edit", "EDIT"),
            ("Browse", "BROWSE"),
            ("Replace", "REPLACE "),
            ("Delete", "DELETE"),
            ("Recall", "RECALL"),
            ("Pack", "PACK"),
        ],
    ),
    (
        "Position",
        [
            ("Locate", "LOCATE FOR "),
            ("Continue", "CONTINUE"),
            ("Skip", "SKIP"),
            ("Goto Record", "GO "),
        ],
    ),
    (
        "Retrieve",
        [
            ("List", "LIST"),
            ("Display", "DISPLAY"),
            ("Count", "COUNT"),
            ("Sum", "SUM "),
            ("Average", "AVERAGE "),
        ],
    ),
    ("Organize", [("Index", "INDEX ON "), ("Copy", "COPY TO ")]),
    ("Modify", [("Database file (structure)", "LIST STRUCTURE")]),
    ("Tools", [("Directory", "DIR"), ("List structure", "LIST STRUCTURE")]),
]

# Commands the screen handles itself (first word, dBase 4-letter abbreviations).
_SCREEN_VERBS = (
    "BROWSE",
    "APPEND",
    "EDIT",
    "CHANGE",
    "ASSIST",
    "HELP",
    "CLEAR",
    "QUIT",
)

ADMIN_CSS = """
BaseAdminScreen {
    background: $surface;
}
#main {
    height: 1fr;
    padding: 0 1;
}
#prompt {
    height: 1;
    padding: 0 1;
}
#status {
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}
#keys {
    height: 1;
    padding: 0 1;
}
"""


def _verb(command: str) -> str:
    """The full verb for a typed command word ("BROW" -> "BROWSE"), or ""."""
    word = command.strip().split(" ", 1)[0].upper()
    if len(word) < 4:
        return word if word in _SCREEN_VERBS else ""
    for verb in _SCREEN_VERBS:
        if verb.startswith(word):
            return verb
    return ""


def _display(value: Any, ftype: str) -> str:
    if ftype == "M":
        return "Memo" if value else "memo"
    if value is None:
        return ""
    if isinstance(value, bool):
        return "T" if value else "F"
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).rstrip()


class BaseAdminScreen(Screen[None]):
    """dBase III Plus-style admin screen over the Safari data folder."""

    CSS = ADMIN_CSS

    def __init__(self, work_dir: Path | None = None, use: str | None = None) -> None:
        super().__init__()
        self.env = Environment(work_dir=work_dir or data_dir())
        self.interp = Interpreter(self.env)
        self.state = COMMAND
        self.output: list[str] = list(BANNER)
        self.scroll = 0  # lines scrolled back from the bottom
        self.line = ""
        self.col = 0
        self.history: list[str] = []
        self.history_pos: int | None = None
        self.message = ""
        # ASSIST
        self.menu = 0
        self.item = 0
        # BROWSE
        self.b_field = 0
        self.b_top = 0
        self.b_left = 0
        self.b_edit: str | None = None
        self.b_col = 0
        # FORM (APPEND / EDIT)
        self.f_new = False
        self.f_values: dict[str, str] = {}
        self.f_index = 0
        self.f_col = 0
        self.f_dirty = False
        if use:
            self.run(f"USE {use}")

    # ------------------------------------------------------------------
    # Table helpers
    # ------------------------------------------------------------------

    @property
    def area(self) -> TableHandle | None:
        return self.env.current_work_area()

    def fields(self) -> list[Field]:
        area = self.area
        if area is None:
            return []
        out = []
        for name, type_char, width, decimals in area.field_info():
            out.append(Field(name.upper(), type_char, width or 10, decimals))
        return out

    def record_value(self, recno0: int, name: str) -> Any:
        """Value of a field in 0-based record ``recno0`` without moving the pointer."""
        area = self.area
        assert area is not None
        return area.table[recno0][name]

    def _is_deleted(self, recno0: int) -> bool:
        import dbf  # type: ignore[import-untyped]

        area = self.area
        assert area is not None
        return bool(dbf.is_deleted(area.table[recno0]))

    def _write(self, recno0: int, values: dict[str, str]) -> None:
        """Write edited text values into a record, converting per field type."""
        area = self.area
        assert area is not None
        by_name = {f.name: f for f in self.fields()}
        area.go_record(recno0 + 1)
        for name, text in values.items():
            area.set_field(name, coerce_value(by_name[name], text))

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Static("", id="main")
        yield Static("", id="prompt", markup=False)
        yield Static("", id="status", markup=False)
        yield Static("", id="keys", markup=False)

    def on_mount(self) -> None:
        self.draw()

    def on_resize(self, _event: events.Resize) -> None:
        self.draw()

    def on_unmount(self) -> None:
        self.env.close_all()

    def _main_size(self) -> tuple[int, int]:
        try:
            region = self.query_one("#main", Static).content_region
            width, height = region.width, region.height
        except Exception:
            width, height = 0, 0
        return (width if width > 0 else 78, height if height > 0 else 20)

    def _status_text(self) -> str:
        area = self.area
        label = {COMMAND: "Command Line", ASSIST: "ASSIST", BROWSE: "BROWSE"}.get(
            self.state, "APPEND" if self.f_new else "EDIT"
        )
        drive = (self.env.work_dir.drive or "C:").upper()
        alias = area.alias.upper() if area else ""
        if area is None:
            rec = ""
        elif self.state == FORM and self.f_new:
            rec = f"Rec None/{area.record_count}"
        elif area.eof:
            rec = f"Rec EOF/{area.record_count}"
        else:
            rec = f"Rec {area.recno}/{area.record_count}"
        deleted = (
            "Del"
            if area and not area.eof and self.state != COMMAND and area.is_deleted()
            else ""
        )
        return f" {label:<13}|<{drive}>|{alias:<12}|{rec:<14}|{deleted:<4}| Ins"

    def _keys_text(self) -> str:
        if self.state == COMMAND:
            return "Enter a command.  F1 Help  F2 Assist  Up/Down Recall  PgUp/PgDn Scroll  QUIT leaves"
        if self.state == ASSIST:
            return "Left/Right Menu  Up/Down Choose  Enter Select  Esc Command line"
        if self.state == BROWSE:
            if self.b_edit is not None:
                return "Editing cell: Enter keeps  Esc cancels"
            return "Arrows Move  Type to edit  Ctrl+U Delete/Recall  F10/Esc Back"
        return "Up/Down Field  PgUp/PgDn Record  F10 Save  Ctrl+U Delete  Esc Back"

    def draw(self) -> None:
        if not self.is_mounted:
            return
        width, height = self._main_size()
        main = self.query_one("#main", Static)
        if self.state == COMMAND:
            main.update(self._render_output(height))
        elif self.state == ASSIST:
            main.update(self._render_assist(width, height))
        elif self.state == BROWSE:
            main.update(self._render_browse(width, height))
        else:
            main.update(self._render_form(width, height))
        prompt = self.query_one("#prompt", Static)
        if self.state == COMMAND:
            prompt.update(Text(". ") + self._edit_text(self.line, self.col))
        else:
            prompt.update(self.message)
        self.query_one("#status", Static).update(self._status_text())
        keys = self._keys_text()
        if self.state == COMMAND and self.message:
            keys = self.message
        self.query_one("#keys", Static).update(keys)

    @staticmethod
    def _edit_text(value: str, col: int) -> Text:
        text = Text(value[:col])
        text.append(value[col : col + 1] or " ", style="reverse")
        text.append(value[col + 1 :])
        return text

    # ------------------------------------------------------------------
    # COMMAND state
    # ------------------------------------------------------------------

    def _render_output(self, height: int) -> Text:
        end = len(self.output) - self.scroll
        lines = self.output[max(0, end - height) : end]
        return Text("\n".join(lines))

    def emit(self, text: str) -> None:
        self.output.extend(text.splitlines() or [""])
        self.output = self.output[-2000:]
        self.scroll = 0

    def run(self, command: str) -> None:
        """Run one dot-prompt command."""
        command = command.strip()
        if not command:
            return
        self.message = ""
        verb = _verb(command)
        rest = command.split(" ", 1)[1].strip() if " " in command else ""
        if verb == "QUIT":
            self.dismiss(None)
            return
        if verb == "CLEAR":
            self.output = []
            return
        if verb == "HELP":
            self.emit(HELP_TEXT)
            return
        if verb == "ASSIST":
            self.state = ASSIST
            return
        if verb == "BROWSE":
            self._start_browse()
            return
        if verb == "APPEND" and not rest:
            self._start_form(new=True)
            return
        if verb in ("EDIT", "CHANGE"):
            self._start_form(new=False, record=rest)
            return
        try:
            result = self.interp.execute(command)
        except Exception as exc:  # noqa: BLE001 - any library error must not kill the screen
            self.env.flush_output()
            self.emit(f"*** {type(exc).__name__}: {exc}")
            return
        printed = self.env.flush_output().rstrip("\n")
        if printed:
            self.emit(printed)
        if result.message == "QUIT":
            self.dismiss(None)
            return
        if not result.success:
            self.emit(f"*** {result.message}")
        elif not printed and result.message:
            self.emit(result.message)

    def _command_key(self, event: events.Key) -> None:
        key = event.key
        if key == "enter":
            command = self.line
            self.line, self.col, self.history_pos = "", 0, None
            if command.strip():
                self.emit(". " + command)
                if not self.history or self.history[-1] != command:
                    self.history.append(command)
            self.run(command)
        elif key == "escape":
            self.line, self.col, self.history_pos = "", 0, None
        elif key == "f1":
            self.emit(HELP_TEXT)
        elif key == "f2":
            self.state = ASSIST
        elif key in ("up", "down") and self.history:
            if self.history_pos is None:
                self.history_pos = len(self.history)
            self.history_pos += -1 if key == "up" else 1
            self.history_pos = max(0, min(len(self.history), self.history_pos))
            self.line = (
                self.history[self.history_pos]
                if self.history_pos < len(self.history)
                else ""
            )
            self.col = len(self.line)
        elif key in ("pageup", "pagedown"):
            _width, height = self._main_size()
            step = height - 1 if key == "pageup" else -(height - 1)
            self.scroll = max(
                0, min(max(0, len(self.output) - height), self.scroll + step)
            )
        elif key == "left":
            self.col = max(0, self.col - 1)
        elif key == "right":
            self.col = min(len(self.line), self.col + 1)
        elif key == "home":
            self.col = 0
        elif key == "end":
            self.col = len(self.line)
        elif key == "backspace":
            if self.col:
                self.line = self.line[: self.col - 1] + self.line[self.col :]
                self.col -= 1
        elif key == "delete":
            self.line = self.line[: self.col] + self.line[self.col + 1 :]
        elif event.character and event.character.isprintable():
            self.line = self.line[: self.col] + event.character + self.line[self.col :]
            self.col += 1

    # ------------------------------------------------------------------
    # ASSIST state
    # ------------------------------------------------------------------

    def _render_assist(self, width: int, height: int) -> Text:
        text = Text()
        positions = []
        for i, (title, _items) in enumerate(ASSIST_MENUS):
            positions.append(text.cell_len)
            text.append(f" {title} ", style="reverse" if i == self.menu else "bold")
        text.append("\n")
        indent = " " * positions[self.menu]
        items = ASSIST_MENUS[self.menu][1]
        box = max(len(name) for name, _cmd in items) + 2
        for i, (name, _cmd) in enumerate(items):
            text.append(indent)
            text.append(f" {name:<{box}}", style="reverse" if i == self.item else None)
            text.append("\n")
        text.append("\n" + indent + "Command: " + items[self.item][1].strip())
        return text

    def _assist_key(self, key: str) -> None:
        items = ASSIST_MENUS[self.menu][1]
        if key == "escape":
            self.state = COMMAND
        elif key == "left":
            self.menu = (self.menu - 1) % len(ASSIST_MENUS)
            self.item = 0
        elif key == "right":
            self.menu = (self.menu + 1) % len(ASSIST_MENUS)
            self.item = 0
        elif key == "up":
            self.item = (self.item - 1) % len(items)
        elif key == "down":
            self.item = (self.item + 1) % len(items)
        elif key == "enter":
            command = items[self.item][1]
            self.state = COMMAND
            if command.endswith(" "):
                self.line, self.col = command, len(command)
                self.message = "Finish the command and press Enter."
            else:
                self.emit(". " + command)
                self.run(command)

    # ------------------------------------------------------------------
    # BROWSE state
    # ------------------------------------------------------------------

    def _need_table(self) -> TableHandle | None:
        area = self.area
        if area is None:
            self.emit("*** No database is in use. Enter USE name first.")
        return area

    def _start_browse(self) -> None:
        area = self._need_table()
        if area is None:
            return
        if area.record_count == 0:
            self.emit("*** The table is empty. Use APPEND to add records.")
            return
        if area.eof:
            area.go_bottom()
        self.state = BROWSE
        self.b_edit = None
        self.b_field = min(self.b_field, len(self.fields()) - 1)

    @staticmethod
    def _col_width(f: Field) -> int:
        if f.type == "M":
            return max(len(f.name), 4)
        if f.type == "D":
            return max(len(f.name), 10)
        return max(len(f.name), min(f.length, 24))

    def _visible_fields(self, width: int) -> list[int]:
        fields = self.fields()
        self.b_left = min(self.b_left, self.b_field)
        while True:
            shown: list[int] = []
            used = 0
            for i in range(self.b_left, len(fields)):
                w = self._col_width(fields[i]) + 1
                if used + w > width and shown:
                    break
                shown.append(i)
                used += w
            if self.b_field in shown or self.b_left >= self.b_field:
                return shown
            self.b_left += 1

    def _render_browse(self, width: int, height: int) -> Text:
        area = self.area
        assert area is not None
        fields = self.fields()
        shown = self._visible_fields(width - 1)
        rows = height - 1
        current = area.recno - 1
        if current < self.b_top:
            self.b_top = current
        elif current >= self.b_top + rows:
            self.b_top = current - rows + 1
        text = Text(" ")
        for i in shown:
            f = fields[i]
            text.append(f"{f.name:<{self._col_width(f)}} ", style="bold")
        text.append("\n")
        for r in range(self.b_top, min(area.record_count, self.b_top + rows)):
            text.append("*" if self._is_deleted(r) else " ")
            for i in shown:
                f = fields[i]
                w = self._col_width(f)
                is_cell = r == current and i == self.b_field
                if is_cell and self.b_edit is not None:
                    edit = self._edit_text(self.b_edit, self.b_col)
                    edit.truncate(w, pad=True)
                    text.append_text(edit)
                    text.append(" ")
                    continue
                value = _display(self.record_value(r, f.name), f.type)
                cell = f"{value.replace(chr(10), ' ')[:w]:<{w}}"
                text.append(cell, style="reverse" if is_cell else None)
                text.append(" ")
            text.append("\n")
        return text

    def _browse_key(self, event: events.Key) -> None:
        area = self.area
        assert area is not None
        key = event.key
        fields = self.fields()
        f = fields[self.b_field]
        self.message = ""
        if self.b_edit is not None:
            if key == "escape":
                self.b_edit = None
            elif key in ("enter", "up", "down", "tab"):
                self._commit_cell(f)
                if key != "enter":
                    self._browse_move(key, fields)
            elif key == "left":
                self.b_col = max(0, self.b_col - 1)
            elif key == "right":
                self.b_col = min(len(self.b_edit), self.b_col + 1)
            elif key == "home":
                self.b_col = 0
            elif key == "end":
                self.b_col = len(self.b_edit)
            elif key == "backspace" and self.b_col:
                self.b_edit = self.b_edit[: self.b_col - 1] + self.b_edit[self.b_col :]
                self.b_col -= 1
            elif key == "delete":
                self.b_edit = self.b_edit[: self.b_col] + self.b_edit[self.b_col + 1 :]
            elif event.character and event.character.isprintable():
                self._type_into_cell(f, event.character)
            return
        if key in ("escape", "f10"):
            self.state = COMMAND
        elif key == "ctrl+u":
            if area.is_deleted():
                area.recall_current()
            else:
                area.delete_current()
        elif key == "enter" and f.type == "M":
            self._edit_memo(area.recno - 1, f)
        elif key in (
            "up",
            "down",
            "left",
            "right",
            "tab",
            "shift+tab",
            "pageup",
            "pagedown",
            "home",
            "end",
        ):
            self._browse_move(key, fields)
        elif event.character and event.character.isprintable() and f.type != "M":
            self.b_edit = ""
            self.b_col = 0
            self._type_into_cell(f, event.character)

    def _browse_move(self, key: str, fields: list[Field]) -> None:
        area = self.area
        assert area is not None
        _width, height = self._main_size()
        if key in ("left", "shift+tab"):
            self.b_field = max(0, self.b_field - 1)
        elif key in ("right", "tab"):
            self.b_field = min(len(fields) - 1, self.b_field + 1)
        elif key == "home":
            self.b_field = 0
        elif key == "end":
            self.b_field = len(fields) - 1
        else:
            step = {
                "up": -1,
                "down": 1,
                "pageup": -(height - 1),
                "pagedown": height - 1,
            }[key]
            target = max(1, min(area.record_count, area.recno + step))
            area.go_record(target)

    def _type_into_cell(self, f: Field, ch: str) -> None:
        assert self.b_edit is not None
        problem = self._refuse(f, self.b_edit, ch)
        if problem:
            self.message = problem
            return
        self.b_edit = self.b_edit[: self.b_col] + ch + self.b_edit[self.b_col :]
        self.b_col += 1

    def _commit_cell(self, f: Field) -> None:
        area = self.area
        assert area is not None and self.b_edit is not None
        try:
            self._write(area.recno - 1, {f.name: self.b_edit})
        except (ValueError, DBaseError) as exc:
            self.message = f"Not saved: {exc}"
        self.b_edit = None

    @staticmethod
    def _refuse(f: Field, value: str, ch: str) -> str:
        """Why ``ch`` can't be typed into ``value`` for field ``f`` ("" if it can)."""
        try:
            ch.encode(CODEPAGE)
        except UnicodeEncodeError:
            return f"'{ch}' can't be stored in a dBase file."
        if f.width is not None and len(value) >= f.width:
            return f"{f.name} is full ({f.width} characters)."
        if f.type == "N" and not (ch.isdigit() or ch in ".-"):
            return "Numbers only."
        if f.type == "D" and not (ch.isdigit() or ch == "-"):
            return "Dates look like 2024-12-31."
        if f.type == "L" and ch.upper() not in "TFYN":
            return "T or F."
        return ""

    def _edit_memo(self, recno0: int | None, f: Field) -> None:
        if self.state == FORM:
            current = self.f_values.get(f.name, "")
        elif recno0 is not None:
            current = str(self.record_value(recno0, f.name) or "")
        else:
            current = ""

        def done(text: str | None) -> None:
            if text is None or text == current:
                self.draw()
                return
            cleaned = text.encode(CODEPAGE, errors="replace").decode(CODEPAGE)
            if self.state == FORM:
                self.f_values[f.name] = cleaned
                self.f_dirty = True
            elif recno0 is not None:
                self._write(recno0, {f.name: cleaned})
            self.draw()

        self.app.push_screen(MemoScreen(f.name, current), callback=done)

    # ------------------------------------------------------------------
    # FORM state (APPEND / EDIT)
    # ------------------------------------------------------------------

    def _start_form(self, new: bool, record: str = "") -> None:
        area = self._need_table()
        if area is None:
            return
        if not new:
            if record:
                try:
                    area.go_record(int(record))
                except ValueError, DBaseError:
                    self.emit(f"*** No record {record}.")
                    return
            if area.record_count == 0:
                self.emit("*** The table is empty. Use APPEND to add records.")
                return
            if area.eof:
                area.go_bottom()
        self.state = FORM
        self.f_new = new
        self._load_form()

    def _load_form(self) -> None:
        area = self.area
        assert area is not None
        fields = self.fields()
        if self.f_new:
            self.f_values = {f.name: "" for f in fields}
        else:
            recno0 = area.recno - 1
            self.f_values = {
                f.name: str(self.record_value(recno0, f.name) or "").rstrip()
                if f.type == "M"
                else _display(self.record_value(recno0, f.name), f.type)
                for f in fields
            }
        self.f_index = 0
        self.f_col = len(self.f_values[fields[0].name]) if fields else 0
        self.f_dirty = False

    def _render_form(self, width: int, height: int) -> Text:
        fields = self.fields()
        label_width = max(len(f.name) for f in fields)
        top = max(0, self.f_index - height + 1)
        text = Text()
        for i, f in enumerate(fields[top : top + height], start=top):
            text.append(f"{f.name:<{label_width}}  ", style="bold")
            value = self.f_values[f.name]
            if f.type == "M":
                shown = "Memo" if value else "memo"
                text.append(shown, style="reverse" if i == self.f_index else None)
            else:
                w = f.width or 10
                if i == self.f_index:
                    edit = self._edit_text(value, self.f_col)
                    edit.truncate(w, pad=True)
                    text.append_text(edit)
                else:
                    text.append(f"{value:<{w}}", style="underline")
            text.append("\n")
        return text

    def _form_key(self, event: events.Key) -> None:
        area = self.area
        assert area is not None
        fields = self.fields()
        f = fields[self.f_index]
        value = self.f_values[f.name]
        key = event.key
        self.message = ""
        if key == "escape":
            self._leave_form(lambda: setattr(self, "state", COMMAND))
            return
        if key in ("f10", "ctrl+s", "ctrl+end", "ctrl+w"):
            if self._save_form() and self.f_new:
                self._load_form()  # APPEND keeps going with another blank record
                self.message = "Record added. Fill in the next one, or Esc to stop."
            return
        if key in ("up", "shift+tab"):
            self.f_index = max(0, self.f_index - 1)
            self.f_col = len(self.f_values[fields[self.f_index].name])
        elif key in ("down", "tab", "enter"):
            if key == "enter" and f.type == "M":
                self._edit_memo(None if self.f_new else area.recno - 1, f)
                return
            self.f_index = min(len(fields) - 1, self.f_index + 1)
            self.f_col = len(self.f_values[fields[self.f_index].name])
        elif key in ("pageup", "pagedown") and not self.f_new:
            step = -1 if key == "pageup" else 1

            def move() -> None:
                target = area.recno + step
                if 1 <= target <= area.record_count:
                    area.go_record(target)
                    self._load_form()
                else:
                    self.message = (
                        "No more records." if step > 0 else "This is the first record."
                    )

            self._leave_form(move)
            return
        elif key == "ctrl+u" and not self.f_new:
            if area.is_deleted():
                area.recall_current()
            else:
                area.delete_current()
        elif f.type == "M":
            pass
        elif key == "left":
            self.f_col = max(0, self.f_col - 1)
        elif key == "right":
            self.f_col = min(len(value), self.f_col + 1)
        elif key == "home":
            self.f_col = 0
        elif key == "end":
            self.f_col = len(value)
        elif key == "backspace" and self.f_col:
            self.f_values[f.name] = value[: self.f_col - 1] + value[self.f_col :]
            self.f_col -= 1
            self.f_dirty = True
        elif key == "delete" and self.f_col < len(value):
            self.f_values[f.name] = value[: self.f_col] + value[self.f_col + 1 :]
            self.f_dirty = True
        elif event.character and event.character.isprintable():
            problem = self._refuse(f, value, event.character)
            if problem:
                self.message = problem
            else:
                self.f_values[f.name] = (
                    value[: self.f_col] + event.character + value[self.f_col :]
                )
                self.f_col += 1
                self.f_dirty = True

    def _save_form(self) -> bool:
        area = self.area
        assert area is not None
        if not self.f_dirty:
            self.message = "No changes."
            return False
        try:
            if self.f_new:
                area.append_blank()
            self._write(area.recno - 1, self.f_values)
        except (ValueError, DBaseError) as exc:
            self.message = f"Not saved: {exc}"
            return False
        self.f_dirty = False
        self.message = "Saved."
        return True

    def _leave_form(self, then: Callable[[], object]) -> None:
        if not self.f_dirty:
            then()
            self.draw()
            return

        def answer(yes: bool | None) -> None:
            if yes is None:
                self.draw()
                return
            if yes and not self._save_form():
                self.draw()
                return
            self.f_dirty = False
            then()
            self.draw()

        self.app.push_screen(
            YesNoScreen("Save changes to this record?"), callback=answer
        )

    # ------------------------------------------------------------------
    # Key dispatch
    # ------------------------------------------------------------------

    def on_key(self, event: events.Key) -> None:
        event.stop()
        if self.state == COMMAND:
            self._command_key(event)
        elif self.state == ASSIST:
            self._assist_key(event.key)
        elif self.state == BROWSE:
            self._browse_key(event)
        else:
            self._form_key(event)
        if self.is_attached:
            self.draw()
