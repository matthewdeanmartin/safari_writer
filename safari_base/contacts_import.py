"""Import a Google Contacts CSV export into a dBase III contacts table.

Google's export has ~55 columns (more e-mail/phone/address slots than most
people use, multiple values in one cell joined with ``" ::: "``). This maps
it onto a compact table that fits dBase III's limits (10-character field
names, fields up to 254 characters). Nothing is lost: anything that doesn't
fit a field is written, labelled, into the ``EXTRA`` memo.

One-time import: it creates a new table and refuses to overwrite one unless
asked. There is no sync.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from safari_core.dbf_table import DbfTable, Field, data_dir, fit_text

__all__ = [
    "CONTACT_FIELDS",
    "FIELD_LABELS",
    "ImportReport",
    "default_contacts_path",
    "import_google_contacts",
]

MULTI = " ::: "
SYSTEM_LABELS = {"* myContacts", "* starred"}

CONTACT_FIELDS: list[Field] = [
    Field("FIRSTNAME", "C", 30),
    Field("MIDDLENAME", "C", 20),
    Field("LASTNAME", "C", 40),
    Field("SUFFIX", "C", 15),
    Field("COMPANY", "C", 40),
    Field("JOBTITLE", "C", 30),
    Field("EMAIL1", "C", 60),
    Field("EMAIL2", "C", 60),
    Field("PHONE1", "C", 30),
    Field("PHONE1TYPE", "C", 10),
    Field("PHONE2", "C", 30),
    Field("PHONE2TYPE", "C", 10),
    Field("STREET", "C", 40),
    Field("CITY", "C", 25),
    Field("REGION", "C", 20),
    Field("POSTCODE", "C", 12),
    Field("COUNTRY", "C", 30),
    Field("BIRTHDAY", "C", 10),
    Field("LABELS", "C", 80),
    Field("NOTES", "M"),
    Field("EXTRA", "M"),
]

# Plain-words labels for forms (Safari File shows these instead of FIELDNAMES).
FIELD_LABELS: dict[str, str] = {
    "FIRSTNAME": "First name",
    "MIDDLENAME": "Middle name",
    "LASTNAME": "Last name",
    "SUFFIX": "Suffix",
    "COMPANY": "Company",
    "JOBTITLE": "Job title",
    "EMAIL1": "E-mail 1",
    "EMAIL2": "E-mail 2",
    "PHONE1": "Phone 1",
    "PHONE1TYPE": "Phone 1 type",
    "PHONE2": "Phone 2",
    "PHONE2TYPE": "Phone 2 type",
    "STREET": "Street",
    "CITY": "City",
    "REGION": "State/region",
    "POSTCODE": "Postcode",
    "COUNTRY": "Country",
    "BIRTHDAY": "Birthday",
    "LABELS": "Labels",
    "NOTES": "Notes",
    "EXTRA": "Other details",
}

# Google column -> table field, for single-valued columns.
_DIRECT = {
    "First Name": "FIRSTNAME",
    "Middle Name": "MIDDLENAME",
    "Last Name": "LASTNAME",
    "Name Suffix": "SUFFIX",
    "Organization Name": "COMPANY",
    "Organization Title": "JOBTITLE",
    "Birthday": "BIRTHDAY",
    "Notes": "NOTES",
}
# Address 1 parts -> fields.
_ADDRESS = {
    "Street": "STREET",
    "City": "CITY",
    "Region": "REGION",
    "Postal Code": "POSTCODE",
    "Country": "COUNTRY",
}


@dataclass
class ImportReport:
    """What happened during an import (no personal data in it)."""

    table: Path
    rows: int = 0
    truncated: int = 0
    replaced_chars: int = 0
    extra_used: int = 0
    skipped_empty: int = 0
    unknown_columns: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [f"Imported {self.rows} contact(s) into {self.table.name}."]
        if self.skipped_empty:
            parts.append(f"{self.skipped_empty} empty row(s) skipped.")
        if self.extra_used:
            parts.append(
                f"{self.extra_used} contact(s) have more details under 'Other details'."
            )
        if self.truncated:
            parts.append(
                f"{self.truncated} value(s) were too long; the full text is in 'Other details'."
            )
        if self.replaced_chars:
            parts.append(
                f"{self.replaced_chars} value(s) had characters that dBase files can't store (shown as ?)."
            )
        return " ".join(parts)


def default_contacts_path() -> Path:
    return data_dir() / "contacts.dbf"


def _unify_newlines(row: dict) -> dict:
    """Line breaks inside a cell become plain newlines, whatever the file used.

    A CSV saved on Windows (or by Excel) has CR LF inside multi-line cells
    such as Notes; dBase memos and the card file expect LF.
    """
    return {
        key: value.replace("\r\n", "\n").replace("\r", "\n")
        if isinstance(value, str)
        else value
        for key, value in row.items()
    }


def _values(cell: str) -> list[str]:
    return [v.strip() for v in cell.split(MULTI) if v.strip()]


def _slot_values(row: dict[str, str], kind: str) -> list[tuple[str, str]]:
    """All (label, value) pairs for 'E-mail', 'Phone' or 'Website' columns, in order."""
    pairs: list[tuple[str, str]] = []
    n = 1
    while f"{kind} {n} - Value" in row:
        label = row.get(f"{kind} {n} - Label", "").strip()
        for value in _values(row.get(f"{kind} {n} - Value", "")):
            pairs.append((label, value))
        n += 1
    return pairs


def _convert(row: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Map one CSV row to (field values, extra lines)."""
    out: dict[str, str] = {}
    extra: list[str] = []

    for column, name in _DIRECT.items():
        values = _values(row.get(column, ""))
        if not values:
            continue
        joiner = "\n" if name == "NOTES" else ", "
        out[name] = joiner.join(values)

    emails = _slot_values(row, "E-mail")
    for i, (_label, value) in enumerate(emails[:2], start=1):
        out[f"EMAIL{i}"] = value
    extra += [f"E-mail ({label or 'other'}): {value}" for label, value in emails[2:]]

    phones = _slot_values(row, "Phone")
    for i, (label, value) in enumerate(phones[:2], start=1):
        out[f"PHONE{i}"] = value
        out[f"PHONE{i}TYPE"] = label
    extra += [f"Phone ({label or 'other'}): {value}" for label, value in phones[2:]]

    for part, name in _ADDRESS.items():
        values = _values(row.get(f"Address 1 - {part}", ""))
        if values:
            out[name] = values[0]
            extra += [f"Address 1 {part.lower()} (also): {v}" for v in values[1:]]
    for part in ("PO Box", "Extended Address"):
        for value in _values(row.get(f"Address 1 - {part}", "")):
            extra.append(f"Address 1 {part}: {value}")
    n = 2
    while f"Address {n} - Formatted" in row:
        formatted = row.get(f"Address {n} - Formatted", "").strip()
        if formatted:
            label = row.get(f"Address {n} - Label", "").strip() or "other"
            extra.append(f"Address ({label}): " + formatted.replace("\n", ", "))
        n += 1

    labels = [v for v in _values(row.get("Labels", "")) if v not in SYSTEM_LABELS]
    if labels:
        out["LABELS"] = ", ".join(label.lstrip("* ") for label in labels)

    for label, value in _slot_values(row, "Website"):
        extra.append(f"Website ({label or 'other'}): {value}")
    for column in (
        "Name Prefix",
        "Nickname",
        "Phonetic First Name",
        "Phonetic Middle Name",
        "Phonetic Last Name",
        "File As",
        "Organization Department",
        "Photo",
    ):
        for value in _values(row.get(column, "")):
            extra.append(f"{column}: {value}")
    return out, extra


def import_google_contacts(
    csv_path: Path, table_path: Path | None = None, *, replace: bool = False
) -> ImportReport:
    """Create a contacts table from a Google Contacts CSV export."""
    table_path = Path(table_path) if table_path else default_contacts_path()
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [_unify_newlines(row) for row in reader]
        columns = reader.fieldnames or []
    report = ImportReport(table=table_path)
    known_prefixes = ("E-mail ", "Phone ", "Address ", "Website ")
    known = set(_DIRECT) | {
        "Labels",
        "Name Prefix",
        "Nickname",
        "File As",
        "Organization Department",
        "Photo",
        "Phonetic First Name",
        "Phonetic Middle Name",
        "Phonetic Last Name",
    }
    report.unknown_columns = [
        c for c in columns if c not in known and not c.startswith(known_prefixes)
    ]

    widths = {f.name: f.width for f in CONTACT_FIELDS}
    with DbfTable.create(table_path, CONTACT_FIELDS, replace=replace) as table:
        for raw in rows:
            values, extra = _convert(raw)
            for column in report.unknown_columns:
                for value in _values(raw.get(column, "")):
                    extra.append(f"{column}: {value}")
            if not values and not extra:
                report.skipped_empty += 1
                continue
            stored: dict[str, str] = {}
            for name, value in values.items():
                text, truncated, replaced = fit_text(value, widths[name])
                if truncated:
                    report.truncated += 1
                    extra.append(f"{FIELD_LABELS[name]} (full): {value}")
                if replaced:
                    report.replaced_chars += 1
                stored[name] = text
            if extra:
                report.extra_used += 1
                text, _t, replaced = fit_text("\n".join(extra))
                report.replaced_chars += int(replaced)
                stored["EXTRA"] = text
            table.append(stored)
            report.rows += 1
    return report
