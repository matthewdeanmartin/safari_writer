"""Safari File screens: the record list, the card, the memo editor, small dialogs.

House rules (see spec/sprints/sprint_05_safari_file.md):

- Arrows always move. Esc always goes back one level and never quits
  without asking. The bottom line lists the keys that work right now.
- Typing in the list finds; typing on a card edits the current field.
- Everything is drawn from in-memory rows, so every key is instant.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, Static, TextArea

from safari_base.contacts_import import CONTACT_FIELDS, import_google_contacts
from safari_base.file.model import (
    FileView,
    available_tables,
    default_table_path,
    display_name,
    field_label,
    list_columns,
)
from safari_core.dbf_table import CODEPAGE, DbfTable, Field

__all__ = [
    "CardScreen",
    "FileListScreen",
    "MemoScreen",
    "PromptScreen",
    "TableChooserScreen",
    "YesNoScreen",
]

FILE_CSS = """
FileListScreen, CardScreen, MemoScreen {
    background: $surface;
}
#title, #card-title, #memo-title {
    height: 1;
    background: $primary;
    color: $text;
    text-style: bold;
    padding: 0 1;
}
#header {
    height: 1;
    text-style: bold;
    padding: 0 1;
}
#body, #card-body {
    height: 1fr;
    padding: 0 1;
}
#find, #message, #card-message, #memo-message {
    height: 1;
    padding: 0 1;
}
#keys, #card-keys, #memo-keys {
    height: 1;
    background: $primary;
    color: $text;
    padding: 0 1;
}
#memo-editor {
    height: 1fr;
}
YesNoScreen, PromptScreen, TableChooserScreen {
    align: center middle;
}
#dialog {
    width: 64;
    height: auto;
    max-height: 80%;
    border: solid $primary;
    background: $surface;
    padding: 1 2;
}
"""

LIST_KEYS = (
    " Type to find  Enter Open  Ins New  Del Delete  F9 Import  F7 Tables  "
    "F1 Help  Esc Back"
)
CARD_KEYS = " Up/Down Field  PgUp/PgDn Record  Enter Next/Memo  F10 Save  Esc Back"
MEMO_KEYS = " Type freely  Esc Done (keeps changes)"

HELP_LINES = [
    "SAFARI FILE",
    "",
    "A card file for your contacts (or any dBase table).",
    "",
    "LIST",
    "  Type letters      Find: shows only records containing them",
    "  Backspace         Shorten the find text",
    "  Esc               Clear the find text; again: back to the menu",
    "  Up/Down PgUp/PgDn Move",
    "  Enter             Open the card",
    "  Ins               New record",
    "  Del               Delete the highlighted record (asks first)",
    "  F9                Import a Google Contacts CSV export",
    "  F7                Open another table",
    "",
    "CARD",
    "  Up/Down, Tab      Move between fields",
    "  Left/Right        Move within a field",
    "  Enter             Next field; on Notes: open the note editor",
    "  PgUp/PgDn         Previous/next record",
    "  F10 or Ctrl+S     Save",
    "  Esc               Back to the list (asks if you changed something)",
    "",
    "Press any key.",
]


def _storable(ch: str) -> bool:
    try:
        ch.encode(CODEPAGE)
    except UnicodeEncodeError:
        return False
    return True


def _fit(text: str, width: int) -> str:
    if width <= 0:
        return ""
    return text[:width].ljust(width)


# ---------------------------------------------------------------------------
# Small dialogs
# ---------------------------------------------------------------------------


class YesNoScreen(ModalScreen[bool | None]):
    """Y = True, N = False, Esc = None (cancel)."""

    CSS = FILE_CSS

    def __init__(self, question: str) -> None:
        super().__init__()
        self._question = question

    def compose(self) -> ComposeResult:
        with Container(id="dialog"):
            yield Static(self._question, markup=False)
            yield Static("Y  Yes    N  No    Esc  Cancel", markup=False)

    def on_key(self, event: events.Key) -> None:
        event.stop()
        key = event.key.lower()
        if key == "y":
            self.dismiss(True)
        elif key == "n":
            self.dismiss(False)
        elif key == "escape":
            self.dismiss(None)


class PromptScreen(ModalScreen[str | None]):
    """Ask for one line of text. Enter returns it; Esc cancels."""

    CSS = FILE_CSS

    def __init__(self, question: str, value: str = "") -> None:
        super().__init__()
        self._question = question
        self._value = value

    def compose(self) -> ComposeResult:
        with Container(id="dialog"):
            yield Static(self._question, markup=False)
            yield Input(value=self._value, id="prompt-input")
            yield Static("Enter  OK    Esc  Cancel", markup=False)

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip())

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            event.stop()
            self.dismiss(None)


class TableChooserScreen(ModalScreen[Path | None]):
    """Pick a ``.dbf`` table from the data folder."""

    CSS = FILE_CSS

    def __init__(self, tables: list[Path], current: Path | None = None) -> None:
        super().__init__()
        self._tables = tables
        self._index = tables.index(current) if current in tables else 0

    def compose(self) -> ComposeResult:
        with Container(id="dialog"):
            yield Static("OPEN WHICH TABLE?", markup=False)
            yield Static("", id="choices")
            yield Static("Up/Down  Move    Enter  Open    Esc  Cancel", markup=False)

    def on_mount(self) -> None:
        self._draw()

    def _draw(self) -> None:
        text = Text()
        for i, path in enumerate(self._tables):
            label = f" {path.stem.upper():<20} "
            text.append(label, style="reverse" if i == self._index else None)
            text.append("\n")
        if not self._tables:
            text.append("(no tables yet)")
        self.query_one("#choices", Static).update(text)

    def on_key(self, event: events.Key) -> None:
        event.stop()
        if event.key == "up":
            self._index = max(0, self._index - 1)
        elif event.key == "down":
            self._index = min(len(self._tables) - 1, self._index + 1)
        elif event.key == "enter" and self._tables:
            self.dismiss(self._tables[self._index])
            return
        elif event.key == "escape":
            self.dismiss(None)
            return
        self._draw()


class HelpScreen(ModalScreen[None]):
    CSS = FILE_CSS

    def compose(self) -> ComposeResult:
        with Container(id="dialog"):
            yield Static("\n".join(HELP_LINES), markup=False)

    def on_key(self, event: events.Key) -> None:
        event.stop()
        self.dismiss(None)


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------


class FileListScreen(Screen[None]):
    """The record list: find, open, add, delete, import."""

    CSS = FILE_CSS

    def __init__(self, path: Path | None = None) -> None:
        super().__init__()
        self.path = path or default_table_path()
        self.view: FileView | None = None
        self.cursor = 0
        self.top = 0
        self.message = ""

    # -- table handling ------------------------------------------------------

    def _open(self, path: Path) -> None:
        self._close()
        self.path = path
        if path.exists():
            self.view = FileView(DbfTable.open(path))
        self.cursor = self.top = 0

    def _close(self) -> None:
        if self.view is not None:
            self.view.table.close()
            self.view = None

    def on_unmount(self) -> None:
        self._close()

    # -- layout --------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Static("", id="title", markup=False)
        yield Static("", id="header", markup=False)
        yield Static("", id="body")
        yield Static("", id="find", markup=False)
        yield Static("", id="message", markup=False)
        yield Static(LIST_KEYS, id="keys", markup=False)

    def on_mount(self) -> None:
        self._open(self.path)
        self.draw()

    def on_resize(self, _event: events.Resize) -> None:
        self.draw()

    def _body_height(self) -> int:
        try:
            height = self.query_one("#body", Static).size.height
        except Exception:
            height = 0
        return height if height > 0 else 20

    def _column_widths(self, columns: list[str], total: int) -> list[int]:
        assert self.view is not None
        natural = [min(self.view.table.field_def(c).width or 12, 24) for c in columns]
        gaps = len(columns) - 1
        widths = list(natural)
        while sum(widths) + gaps > total and max(widths) > 6:
            widths[widths.index(max(widths))] -= 1
        if sum(widths) + gaps < total:
            widths[-1] += total - (sum(widths) + gaps)
        return widths

    def draw(self) -> None:
        if not self.is_mounted:
            return
        width = max(20, self.size.width - 2)
        title = self.query_one("#title", Static)
        header = self.query_one("#header", Static)
        body = self.query_one("#body", Static)
        if self.view is None:
            title.update(f"SAFARI FILE   {self.path.stem.upper()}   (empty)")
            header.update("")
            body.update(
                Text(
                    "\n  No records yet.\n\n"
                    "  F9   Import a Google Contacts CSV export\n"
                    "  Ins  Add a record by hand\n"
                    "  F7   Open another table"
                )
            )
        else:
            view = self.view
            count = len(view.order)
            shown = (
                f"{len(view.visible)} OF {count} RECORDS"
                if view.find
                else f"{count} RECORDS"
            )
            title.update(f"SAFARI FILE   {view.table.name}   {shown}")
            columns = list_columns(view.table)
            widths = self._column_widths(columns, width)
            header.update(
                " ".join(
                    _fit(field_label(c).upper(), w)
                    for c, w in zip(columns, widths, strict=True)
                )
            )
            height = self._body_height()
            self.cursor = max(0, min(self.cursor, len(view.visible) - 1))
            if self.cursor < self.top:
                self.top = self.cursor
            elif self.cursor >= self.top + height:
                self.top = self.cursor - height + 1
            lines = Text()
            for i, recno in enumerate(view.visible[self.top : self.top + height]):
                row = view.row(recno)
                cells = " ".join(
                    _fit(row.text(c).replace("\n", " "), w)
                    for c, w in zip(columns, widths, strict=True)
                )
                style = "reverse" if self.top + i == self.cursor else None
                lines.append(cells, style=style)
                lines.append("\n")
            if not view.visible:
                lines.append(
                    "  Nothing matches. Backspace or Esc to change the find text."
                )
            body.update(lines)
        find = self.view.find if self.view else ""
        self.query_one("#find", Static).update(f"Find: {find}" + ("_" if find else ""))
        self.query_one("#message", Static).update(self.message)

    # -- keys ----------------------------------------------------------------

    def on_key(self, event: events.Key) -> None:
        event.stop()
        key = event.key
        self.message = ""
        view = self.view
        if key == "escape":
            if view is not None and view.find:
                view.set_find("")
                self.cursor = 0
            else:
                self.dismiss(None)
                return
        elif key == "f1":
            self.app.push_screen(HelpScreen())
        elif key == "f9":
            self._start_import()
        elif key == "f7":
            self._choose_table()
        elif key == "insert":
            self._new_record()
        elif view is None:
            pass
        elif key in ("up", "down", "pageup", "pagedown", "home", "end"):
            page = self._body_height()
            moves = {"up": -1, "down": 1, "pageup": -page, "pagedown": page}
            if key == "home":
                self.cursor = 0
            elif key == "end":
                self.cursor = len(view.visible) - 1
            else:
                self.cursor += moves[key]
        elif key == "enter":
            if view.visible:
                self._open_card(view.visible[self.cursor])
        elif key == "delete":
            if view.visible:
                self._ask_delete(view.visible[self.cursor])
        elif key == "backspace":
            if view.find:
                view.set_find(view.find[:-1])
                self.cursor = 0
        elif event.character and event.character.isprintable():
            view.set_find(view.find + event.character)
            self.cursor = 0
        self.draw()

    # -- actions ---------------------------------------------------------------

    def _open_card(self, recno: int | None) -> None:
        assert self.view is not None
        self.app.push_screen(CardScreen(self.view, recno), callback=self._after_card)

    def _after_card(self, recno: int | None) -> None:
        if self.view is None:
            return
        self.view.refresh()
        if recno is not None and recno in self.view.visible:
            self.cursor = self.view.visible.index(recno)
        self.draw()

    def _new_record(self) -> None:
        if self.view is None:
            DbfTable.create(self.path, CONTACT_FIELDS).close()
            self._open(self.path)
        self._open_card(None)

    def _ask_delete(self, recno: int) -> None:
        assert self.view is not None
        name = display_name(self.view.table, self.view.row(recno))

        def answer(yes: bool | None) -> None:
            if yes and self.view is not None:
                self.view.table.delete(recno)
                self.view.table.pack()
                self.view.refresh()
                self.message = f"Deleted {name}."
            self.draw()

        self.app.push_screen(YesNoScreen(f"Delete {name}?"), callback=answer)

    def _choose_table(self) -> None:
        def chosen(path: Path | None) -> None:
            if path is not None:
                self._open(path)
                self.message = f"Opened {path.stem.upper()}."
            self.draw()

        self.app.push_screen(
            TableChooserScreen(available_tables(), self.path), callback=chosen
        )

    def _start_import(self) -> None:
        def got_path(text: str | None) -> None:
            if not text:
                self.draw()
                return
            csv_path = Path(text.strip('"')).expanduser()
            if not csv_path.is_file():
                self.message = f"File not found: {csv_path}"
                self.draw()
                return
            target = default_table_path()
            if target.exists():
                count = (
                    len(self.view.order) if self.view and self.path == target else None
                )
                question = (
                    f"Replace {target.stem.upper()}"
                    + (f" ({count} records)" if count is not None else "")
                    + " with this import?"
                )
                self.app.push_screen(
                    YesNoScreen(question),
                    callback=lambda yes: (
                        self._do_import(csv_path, target) if yes else self.draw()
                    ),
                )
            else:
                self._do_import(csv_path, target)

        self.app.push_screen(
            PromptScreen(
                "Google Contacts CSV file (from contacts.google.com, Export):"
            ),
            callback=got_path,
        )

    def _do_import(self, csv_path: Path, target: Path) -> None:
        self._close()  # Windows can't replace a file that is open
        try:
            report = import_google_contacts(csv_path, target, replace=True)
        except (OSError, ValueError) as exc:
            self.message = f"Import failed: {exc}"
            self._open(self.path)
        else:
            self._open(target)
            self.message = report.summary()
        self.draw()


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------


class CardScreen(Screen[int | None]):
    """One record as a form. Dismisses with the record's recno (or None)."""

    CSS = FILE_CSS
    LABEL_WIDTH = 15

    def __init__(self, view: FileView, recno: int | None) -> None:
        super().__init__()
        self.view = view
        self.recno = recno
        self.fields: list[Field] = list(view.table.fields)
        self.values: dict[str, str] = {}
        self.index = 0
        self.col = 0
        self.top = 0
        self.dirty = False
        self.message = ""
        self._load(recno)

    def _load(self, recno: int | None) -> None:
        self.recno = recno
        row = self.view.row(recno) if recno is not None else None
        self.values = {f.name: (row.text(f.name) if row else "") for f in self.fields}
        self.index = 0
        self.col = len(self.values[self.fields[0].name])
        self.top = 0
        self.dirty = False

    # -- layout --------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Static("", id="card-title", markup=False)
        yield Static("", id="card-body")
        yield Static("", id="card-message", markup=False)
        yield Static(CARD_KEYS, id="card-keys", markup=False)

    def on_mount(self) -> None:
        self.draw()

    def on_resize(self, _event: events.Resize) -> None:
        self.draw()

    @property
    def current(self) -> Field:
        return self.fields[self.index]

    def _title(self) -> str:
        table = self.view.table
        if self.recno is None:
            return f"SAFARI FILE   {table.name}   NEW RECORD"
        order = self.view.visible or self.view.order
        position = order.index(self.recno) + 1 if self.recno in order else 0
        name = display_name(table, self.view.row(self.recno))
        mark = " *" if self.dirty else ""
        return (
            f"SAFARI FILE   {table.name}   {name}   ({position} of {len(order)}){mark}"
        )

    def draw(self) -> None:
        if not self.is_mounted:
            return
        self.query_one("#card-title", Static).update(self._title())
        try:
            height = self.query_one("#card-body", Static).size.height
        except Exception:
            height = 0
        height = height if height > 0 else len(self.fields)
        if self.index < self.top:
            self.top = self.index
        elif self.index >= self.top + height:
            self.top = self.index - height + 1
        width = max(20, self.size.width - 2)
        value_width = max(10, width - self.LABEL_WIDTH - 2)
        body = Text()
        for i, f in enumerate(
            self.fields[self.top : self.top + height], start=self.top
        ):
            body.append(f"{field_label(f.name):>{self.LABEL_WIDTH}}: ", style="bold")
            value = self.values[f.name]
            if f.type == "M":
                lines = value.split("\n") if value else []
                shown = lines[0] if lines else ""
                more = f"  (+{len(lines) - 1} more lines)" if len(lines) > 1 else ""
                text = (shown + more)[:value_width]
                body.append(text, style="reverse" if i == self.index else "dim")
                if i == self.index and not text:
                    body.append(" ", style="reverse")
            else:
                if i == self.index:
                    body.append(value[: self.col])
                    under = value[self.col : self.col + 1] or " "
                    body.append(under, style="reverse")
                    body.append(value[self.col + 1 :])
                else:
                    body.append(value)
            body.append("\n")
        self.query_one("#card-body", Static).update(body)
        self.query_one("#card-message", Static).update(self.message)

    # -- keys ----------------------------------------------------------------

    def on_key(self, event: events.Key) -> None:
        event.stop()
        key = event.key
        self.message = ""
        f = self.current
        value = self.values[f.name]
        if key == "escape":
            self._leave(lambda: self.dismiss(self.recno))
            return
        if key in ("f10", "ctrl+s"):
            self._save()
        elif key in ("up", "shift+tab"):
            self._move_field(-1)
        elif key in ("down", "tab"):
            self._move_field(1)
        elif key == "enter":
            if f.type == "M":
                self._edit_memo()
                return
            self._move_field(1)
        elif key in ("pageup", "pagedown"):
            self._leave(lambda: self._step_record(-1 if key == "pageup" else 1))
            return
        elif f.type == "M":
            if event.character and event.character.isprintable():
                self._edit_memo()
                return
        elif key == "left":
            self.col = max(0, self.col - 1)
        elif key == "right":
            self.col = min(len(value), self.col + 1)
        elif key == "home":
            self.col = 0
        elif key == "end":
            self.col = len(value)
        elif key == "backspace":
            if self.col > 0:
                self._set(value[: self.col - 1] + value[self.col :])
                self.col -= 1
        elif key == "delete":
            if self.col < len(value):
                self._set(value[: self.col] + value[self.col + 1 :])
        elif event.character and event.character.isprintable():
            self._type(event.character)
        self.draw()

    def _set(self, value: str) -> None:
        self.values[self.current.name] = value
        self.dirty = True

    def _type(self, ch: str) -> None:
        f = self.current
        value = self.values[f.name]
        if not _storable(ch):
            self.message = f"'{ch}' can't be stored in a dBase file."
            return
        if f.width is not None and len(value) >= f.width:
            self.message = f"{field_label(f.name)} is full ({f.width} characters)."
            return
        if f.type == "N" and not (ch.isdigit() or ch in ".-"):
            self.message = "Numbers only."
            return
        if f.type == "D" and not (ch.isdigit() or ch == "-"):
            self.message = "Dates look like 2024-12-31."
            return
        self._set(value[: self.col] + ch + value[self.col :])
        self.col += 1

    def _move_field(self, delta: int) -> None:
        self.index = max(0, min(len(self.fields) - 1, self.index + delta))
        self.col = len(self.values[self.current.name])

    def _edit_memo(self) -> None:
        name = self.current.name

        def done(text: str | None) -> None:
            if text is not None and text != self.values[name]:
                cleaned = text.encode(CODEPAGE, errors="replace").decode(CODEPAGE)
                if cleaned != text:
                    self.message = (
                        "Some characters can't be stored in a dBase file (shown as ?)."
                    )
                self._set(cleaned)
            self.draw()

        self.app.push_screen(
            MemoScreen(field_label(name), self.values[name]), callback=done
        )

    # -- saving and leaving ------------------------------------------------------

    def _save(self) -> bool:
        table = self.view.table
        try:
            if self.recno is None:
                if not any(v.strip() for v in self.values.values()):
                    self.message = "Nothing to save."
                    return False
                row = table.append(self.values)
                self.recno = row.recno
            else:
                table.update(self.recno, self.values)
        except (ValueError, TypeError) as exc:
            self.message = f"Not saved: {exc}"
            return False
        self.view.refresh()
        self.dirty = False
        self.message = "Saved."
        return True

    def _leave(self, then: Callable[[], object]) -> None:
        if not self.dirty:
            then()
            return

        def answer(yes: bool | None) -> None:
            if yes is None:
                self.draw()
                return
            if yes and not self._save():
                self.draw()
                return
            self.dirty = False
            then()

        self.app.push_screen(YesNoScreen("Save changes?"), callback=answer)

    def _step_record(self, delta: int) -> None:
        order = self.view.visible or self.view.order
        if self.recno is None or self.recno not in order:
            self.dismiss(self.recno)
            return
        position = order.index(self.recno) + delta
        if 0 <= position < len(order):
            self._load(order[position])
        else:
            self.message = (
                "No more records." if delta > 0 else "This is the first record."
            )
        self.draw()


# ---------------------------------------------------------------------------
# Memo editor
# ---------------------------------------------------------------------------


class MemoScreen(Screen[str | None]):
    """Full-screen editor for a memo field. Esc returns the text (changes kept)."""

    CSS = FILE_CSS

    def __init__(self, label: str, text: str) -> None:
        super().__init__()
        self._label = label
        self._text = text

    def compose(self) -> ComposeResult:
        yield Static(
            f"SAFARI FILE   {self._label.upper()}", id="memo-title", markup=False
        )
        yield TextArea(self._text, id="memo-editor", soft_wrap=True)
        yield Static("", id="memo-message", markup=False)
        yield Static(MEMO_KEYS, id="memo-keys", markup=False)

    def on_mount(self) -> None:
        self.query_one(TextArea).focus()

    def on_key(self, event: events.Key) -> None:
        if event.key in ("escape", "f10"):
            event.stop()
            self.dismiss(self.query_one(TextArea).text)
