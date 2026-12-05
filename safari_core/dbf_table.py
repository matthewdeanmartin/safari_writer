"""A small, fast layer over dBase III ``.dbf`` files.

Safari File, the Safari Base admin screen and importers all use this, so the
same files work everywhere (and in other dBase tools).

Design: the whole table is loaded into memory as :class:`Row` objects (tables
here are hundreds or thousands of records, which reads in milliseconds); every
change is written straight to the file. Text is stored in the Windows Western
character set (cp1252), as dBase III-era files were: :func:`fit_text` replaces
characters that can't be stored with ``?`` and cuts values to the field width,
so writing can never fail on odd input.
"""

from __future__ import annotations

import datetime as _dt
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

import dbf  # type: ignore[import-untyped]

__all__ = [
    "CODEPAGE",
    "DbfTable",
    "Field",
    "Row",
    "coerce_value",
    "data_dir",
    "fit_text",
]

CODEPAGE = "cp1252"
MAX_NAME = 10  # dBase III field-name limit
MAX_CHAR = 254  # dBase III character-field limit


def data_dir() -> Path:
    """Folder holding Safari's ``.dbf`` tables (``SAFARI_BASE_DIR`` overrides)."""
    override = os.environ.get("SAFARI_BASE_DIR")
    folder = Path(override) if override else Path.home() / ".safari" / "base"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def fit_text(value: str, width: int | None = None) -> tuple[str, bool, bool]:
    """Make ``value`` storable: (text, was_truncated, had_replacements).

    Characters outside cp1252 become ``?``; ``width`` (if given) cuts the text.
    """
    encoded = value.encode(CODEPAGE, errors="replace").decode(CODEPAGE)
    replaced = encoded != value
    truncated = width is not None and len(encoded) > width
    if truncated:
        encoded = encoded[:width]
    return encoded, truncated, replaced


@dataclass(frozen=True)
class Field:
    """One column: dBase type ``C`` (text), ``N``, ``D``, ``L`` or ``M`` (memo)."""

    name: str
    type: str = "C"
    length: int = 10
    decimals: int = 0

    def __post_init__(self) -> None:
        if not self.name or len(self.name) > MAX_NAME:
            raise ValueError(
                f"Field name must be 1-{MAX_NAME} characters: {self.name!r}"
            )
        if self.type not in {"C", "N", "D", "L", "M"}:
            raise ValueError(f"Unsupported field type {self.type!r} for {self.name}")
        if self.type == "C" and not 1 <= self.length <= MAX_CHAR:
            raise ValueError(f"Character field {self.name} must be 1-{MAX_CHAR} wide")

    @property
    def spec(self) -> str:
        """Field spec in the ``dbf`` library's syntax, e.g. ``NAME C(30)``."""
        if self.type == "C":
            return f"{self.name} C({self.length})"
        if self.type == "N":
            return f"{self.name} N({self.length},{self.decimals})"
        return f"{self.name} {self.type}"

    @property
    def width(self) -> int | None:
        """Maximum text length, or None for memos (unlimited)."""
        if self.type == "C":
            return self.length
        if self.type == "N":
            return self.length
        if self.type == "D":
            return 8
        if self.type == "L":
            return 1
        return None


def coerce_value(f: Field, value: Any) -> Any:
    """Convert user input to what a field stores; raises ValueError on bad input.

    Text is made cp1252-safe and cut to the field width (see :func:`fit_text`).
    """
    if f.type in {"C", "M"}:
        text, _trunc, _repl = fit_text("" if value is None else str(value), f.width)
        return text
    if f.type == "N":
        if value in (None, ""):
            return None
        number = float(value)
        return int(number) if f.decimals == 0 else number
    if f.type == "L":
        if isinstance(value, bool):
            return value
        return str(value).strip().upper() in {"T", "Y", "TRUE", "YES"}
    if f.type == "D":
        if value in (None, ""):
            return None
        if isinstance(value, _dt.date):
            return value
        return _dt.date.fromisoformat(str(value))
    return value


@dataclass
class Row:
    """One record: ``recno`` is 0-based position in the file."""

    recno: int
    values: dict[str, Any]
    deleted: bool = False

    def text(self, name: str) -> str:
        """Field value as display text."""
        return _to_text(self.values.get(name))


def _to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.rstrip()
    if isinstance(value, bool):
        return "T" if value else "F"
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d")
    return str(value)


@dataclass
class DbfTable:
    """An open ``.dbf`` table with all its rows in memory."""

    path: Path
    fields: list[Field]
    rows: list[Row] = field(default_factory=list)
    _table: Any = field(default=None, repr=False)

    # -- opening -------------------------------------------------------------

    @classmethod
    def create(
        cls, path: Path, fields: Iterable[Field], *, replace: bool = False
    ) -> DbfTable:
        """Create a new, empty table (refuses to overwrite unless ``replace``)."""
        path = Path(path)
        if path.exists() and not replace:
            raise FileExistsError(f"{path} already exists")
        fields = list(fields)
        if replace:
            for suffix in (".dbf", ".dbt"):
                path.with_suffix(suffix).unlink(missing_ok=True)
        table = dbf.Table(
            str(path),
            "; ".join(f.spec for f in fields),
            dbf_type="db3",
            codepage=CODEPAGE,
        )
        table.open(dbf.READ_WRITE)
        return cls(path=path, fields=fields, _table=table)

    @classmethod
    def open(cls, path: Path) -> DbfTable:
        """Open an existing table and load its rows."""
        path = Path(path)
        table = dbf.Table(str(path))
        table.open(dbf.READ_WRITE)
        fields = []
        for name in table.field_names:
            ftype, length, decimals, _cls = table.field_info(name)
            type_char = chr(ftype) if isinstance(ftype, int) else str(ftype)
            fields.append(Field(name.upper(), type_char, length, decimals))
        instance = cls(path=path, fields=fields, _table=table)
        instance.reload()
        return instance

    def reload(self) -> None:
        """Re-read every row from the file."""
        names = [f.name for f in self.fields]
        self.rows = [
            Row(i, dict(zip(names, tuple(record), strict=True)), dbf.is_deleted(record))
            for i, record in enumerate(self._table)
        ]

    def close(self) -> None:
        if self._table is not None:
            self._table.close()
            self._table = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- info ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return self.path.stem.upper()

    @property
    def field_names(self) -> list[str]:
        return [f.name for f in self.fields]

    def field_def(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)

    def live_rows(self) -> list[Row]:
        """Rows not marked for deletion."""
        return [r for r in self.rows if not r.deleted]

    # -- writing -----------------------------------------------------------------

    def _coerce(self, name: str, value: Any) -> Any:
        return coerce_value(self.field_def(name), value)

    def append(self, values: Mapping[str, Any]) -> Row:
        """Add a record; unknown field names raise ``KeyError``."""
        data = {name: self._coerce(name, values[name]) for name in values}
        self._table.append(data)
        recno = len(self._table) - 1
        stored = dict(zip(self.field_names, tuple(self._table[recno]), strict=True))
        row = Row(recno, stored)
        self.rows.append(row)
        return row

    def update(self, recno: int, values: Mapping[str, Any]) -> Row:
        """Change some fields of one record."""
        record = self._table[recno]
        with record:
            for name, value in values.items():
                setattr(record, name, self._coerce(name, value))
        row = self.rows[recno]
        row.values = dict(zip(self.field_names, tuple(record), strict=True))
        return row

    def delete(self, recno: int) -> None:
        """Mark a record for deletion (dBase semantics; see :meth:`pack`)."""
        dbf.delete(self._table[recno])
        self.rows[recno].deleted = True

    def recall(self, recno: int) -> None:
        """Remove the deletion mark."""
        dbf.undelete(self._table[recno])
        self.rows[recno].deleted = False

    def pack(self) -> int:
        """Remove marked records for good; returns how many were removed."""
        before = len(self._table)
        self._table.pack()
        self.reload()
        return before - len(self._table)
