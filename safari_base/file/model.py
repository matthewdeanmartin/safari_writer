"""What Safari File shows: columns, sort order and find. No Textual.

Safari File is the end-user card file over a ``.dbf`` table (see
``spec/sprints/sprint_05_safari_file.md``). This module keeps the list logic
pure so it can be tested and stays instant on hundreds of records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from safari_base.contacts_import import CONTACT_FIELDS, FIELD_LABELS
from safari_base.dbf_table import DbfTable, Row, data_dir

__all__ = [
    "CONTACT_LIST_COLUMNS",
    "FileView",
    "available_tables",
    "default_table_path",
    "display_name",
    "field_label",
    "is_contacts_table",
    "list_columns",
]

CONTACT_LIST_COLUMNS = ["LASTNAME", "FIRSTNAME", "COMPANY", "PHONE1", "EMAIL1"]
MAX_GENERIC_COLUMNS = 5


def default_table_path() -> Path:
    return data_dir() / "contacts.dbf"


def available_tables() -> list[Path]:
    """All ``.dbf`` tables in the Safari data folder, by name."""
    return sorted(data_dir().glob("*.dbf"), key=lambda p: p.name.lower())


def is_contacts_table(table: DbfTable) -> bool:
    return table.field_names == [f.name for f in CONTACT_FIELDS]


def field_label(name: str) -> str:
    """Plain-words label for a field (``LASTNAME`` -> ``Last name``)."""
    return FIELD_LABELS.get(name, name.capitalize())


def list_columns(table: DbfTable) -> list[str]:
    """Fields shown in the list: a contact summary, or the first text-like fields."""
    if is_contacts_table(table):
        return list(CONTACT_LIST_COLUMNS)
    shown = [f.name for f in table.fields if f.type != "M"]
    return shown[:MAX_GENERIC_COLUMNS]


def display_name(table: DbfTable, row: Row) -> str:
    """A short human name for a record, for prompts like ``Delete ...?``."""
    if is_contacts_table(table):
        person = " ".join(
            part for part in (row.text("FIRSTNAME"), row.text("LASTNAME")) if part
        )
        return person or row.text("COMPANY") or f"record {row.recno + 1}"
    for name in list_columns(table):
        if row.text(name):
            return row.text(name)
    return f"record {row.recno + 1}"


def _sort_key(table: DbfTable, row: Row) -> tuple[str, ...]:
    if is_contacts_table(table):
        # People by last name; companies (no last name) by company name.
        primary = row.text("LASTNAME") or row.text("COMPANY") or row.text("FIRSTNAME")
        return (primary.lower(), row.text("FIRSTNAME").lower(), str(row.recno))
    return tuple(row.text(name).lower() for name in list_columns(table)) + (
        str(row.recno),
    )


@dataclass
class FileView:
    """An open table plus the list's sort order and find text."""

    table: DbfTable
    find: str = ""
    order: list[int] = field(default_factory=list)  # recnos, sorted, not deleted
    visible: list[int] = field(default_factory=list)  # order filtered by find
    _search_text: dict[int, str] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        """Re-sort and re-filter after the table changed."""
        rows = self.table.live_rows()
        self._search_text = {
            row.recno: "\n".join(row.text(f.name) for f in self.table.fields).lower()
            for row in rows
        }
        self.order = [
            row.recno for row in sorted(rows, key=lambda r: _sort_key(self.table, r))
        ]
        self.apply_find()

    def set_find(self, text: str) -> None:
        self.find = text
        self.apply_find()

    def apply_find(self) -> None:
        needle = self.find.lower()
        if not needle:
            self.visible = list(self.order)
        else:
            self.visible = [r for r in self.order if needle in self._search_text[r]]

    def row(self, recno: int) -> Row:
        return self.table.rows[recno]
