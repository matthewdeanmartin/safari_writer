"""Tests for the Google Contacts CSV importer (synthetic fixture, invented people)."""

from __future__ import annotations

from pathlib import Path

import pytest

from safari_base.contacts_import import CONTACT_FIELDS, import_google_contacts
from safari_core.dbf_table import DbfTable

SAMPLE = Path(__file__).parent / "fixtures" / "google_contacts_sample.csv"


@pytest.fixture
def imported(tmp_path: Path):
    report = import_google_contacts(SAMPLE, tmp_path / "contacts.dbf")
    table = DbfTable.open(report.table)
    rows = {row.text("LASTNAME") or row.text("COMPANY"): row for row in table.rows}
    yield report, rows
    table.close()


def test_schema_fits_dbase3_limits() -> None:
    assert len(CONTACT_FIELDS) <= 128
    assert all(len(f.name) <= 10 for f in CONTACT_FIELDS)
    record_bytes = 1 + sum(
        10 if f.type == "M" else (f.width or 0) for f in CONTACT_FIELDS
    )
    assert record_bytes <= 4000


def test_report_counts(imported) -> None:
    report, rows = imported
    assert report.rows == 4
    assert report.skipped_empty == 1
    assert report.truncated == 1
    assert report.replaced_chars >= 1
    assert report.unknown_columns == []
    assert set(rows) == {"Lovelace", "Müller", "Petrov", "Acme Plumbing"}


def test_simple_contact_maps_to_fields(imported) -> None:
    _report, rows = imported
    ada = rows["Lovelace"]
    assert ada.text("FIRSTNAME") == "Ada"
    assert ada.text("EMAIL1") == "ada@example.com"
    assert ada.text("PHONE1") == "+44 20 7946 0001"
    assert ada.text("PHONE1TYPE") == "Mobile"
    assert (ada.text("STREET"), ada.text("CITY"), ada.text("POSTCODE")) == (
        "12 St James's Square",
        "London",
        "SW1Y 4JH",
    )
    assert ada.text("BIRTHDAY") == "1815-12-10"
    assert ada.text("LABELS") == ""  # only Google's system label
    assert ada.text("EXTRA") == ""


def test_multiple_values_fill_slots_then_overflow(imported) -> None:
    _report, rows = imported
    zoe = rows["Müller"]
    assert zoe.text("FIRSTNAME") == "Zoë"
    assert zoe.text("EMAIL1") == "zoe@example.org"
    assert zoe.text("EMAIL2") == "zoe.m@example.net"
    assert (zoe.text("PHONE1"), zoe.text("PHONE2")) == ("555-0101", "555-0102")
    assert zoe.text("LABELS") == "Family, Book club"
    assert zoe.text("BIRTHDAY") == "--03-14"
    assert zoe.text("NOTES") == "Met at the conference.\nLikes chess."
    extra = zoe.text("EXTRA")
    assert "E-mail (Work): zmueller@example.com" in extra
    assert "Phone (Mobile): 555-0103" in extra
    assert "Website (Blog): https://example.org/zoe" in extra
    assert "Address (Work): 1 Main St, Springfield" in extra


@pytest.mark.parametrize("line_end", [b"\r\n", b"\n", b"\r"])
def test_line_breaks_in_cells_become_plain_newlines(tmp_path: Path, line_end) -> None:
    # Same file, every line break (between rows and inside quoted cells)
    # spelled one way: as Excel, a Windows git checkout or an old Mac writes it.
    raw = SAMPLE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", line_end)
    csv_file = tmp_path / "contacts.csv"
    csv_file.write_bytes(raw)
    report = import_google_contacts(csv_file, tmp_path / "contacts.dbf")
    table = DbfTable.open(report.table)
    try:
        notes = {row.text("LASTNAME"): row.text("NOTES") for row in table.rows}
    finally:
        table.close()
    assert notes["Müller"] == "Met at the conference.\nLikes chess."


def test_unstorable_and_overlong_values_are_kept_in_extra(imported) -> None:
    _report, rows = imported
    ivan = rows["Petrov"]
    assert ivan.text("FIRSTNAME") == "????"
    assert len(ivan.text("COMPANY")) == 40
    extra = ivan.text("EXTRA")
    assert "Company (full): A company name that is far too long" in extra
    assert "Nickname: Vanya" in extra


def test_import_refuses_to_overwrite_unless_asked(tmp_path: Path) -> None:
    target = tmp_path / "contacts.dbf"
    import_google_contacts(SAMPLE, target)
    with pytest.raises(FileExistsError):
        import_google_contacts(SAMPLE, target)
    report = import_google_contacts(SAMPLE, target, replace=True)
    assert report.rows == 4


class TestCommandLine:
    def test_import_contacts_command(self, tmp_path: Path, capsys) -> None:
        from safari_base.main import main

        table = tmp_path / "people.dbf"
        assert main(["import-contacts", str(SAMPLE), "--table", str(table)]) == 0
        assert "Imported 4 contact(s)" in capsys.readouterr().out
        assert table.exists()

    def test_existing_table_needs_replace(self, tmp_path: Path, capsys) -> None:
        from safari_base.main import main

        table = tmp_path / "people.dbf"
        main(["import-contacts", str(SAMPLE), "--table", str(table)])
        assert main(["import-contacts", str(SAMPLE), "--table", str(table)]) == 1
        assert "--replace" in capsys.readouterr().err
        assert (
            main(["import-contacts", str(SAMPLE), "--table", str(table), "--replace"])
            == 0
        )
