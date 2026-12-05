"""Tests for the dBase III table layer (safari_core.dbf_table)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from safari_core.dbf_table import DbfTable, Field, data_dir, fit_text


@pytest.fixture
def table(tmp_path: Path):
    t = DbfTable.create(
        tmp_path / "people.dbf",
        [
            Field("NAME", "C", 10),
            Field("AGE", "N", 3),
            Field("JOINED", "D"),
            Field("ACTIVE", "L"),
            Field("NOTES", "M"),
        ],
    )
    yield t
    t.close()


class TestFitText:
    def test_plain_text_is_unchanged(self) -> None:
        assert fit_text("hello", 10) == ("hello", False, False)

    def test_accented_latin_fits_cp1252(self) -> None:
        assert fit_text("Zoë Müller") == ("Zoë Müller", False, False)

    def test_unencodable_characters_become_question_marks(self) -> None:
        assert fit_text("Иван") == ("????", False, True)

    def test_truncates_to_width(self) -> None:
        assert fit_text("abcdef", 3) == ("abc", True, False)


class TestFields:
    def test_names_longer_than_ten_characters_are_refused(self) -> None:
        with pytest.raises(ValueError, match="1-10"):
            Field("ELEVENCHARS", "C", 5)

    def test_character_fields_are_limited_to_254(self) -> None:
        with pytest.raises(ValueError):
            Field("TOO_WIDE", "C", 300)


class TestTable:
    def test_create_refuses_to_overwrite(self, table: DbfTable) -> None:
        with pytest.raises(FileExistsError):
            DbfTable.create(table.path, table.fields)

    def test_values_round_trip_through_the_file(self, table: DbfTable) -> None:
        table.append(
            {
                "NAME": "Zoë",
                "AGE": 42,
                "JOINED": "2024-02-29",
                "ACTIVE": True,
                "NOTES": "line one\nline two",
            }
        )
        table.close()
        with DbfTable.open(table.path) as reopened:
            row = reopened.rows[0]
            assert row.text("NAME") == "Zoë"
            assert row.values["AGE"] == 42
            assert row.values["JOINED"] == dt.date(2024, 2, 29)
            assert row.values["ACTIVE"] is True
            assert row.text("NOTES") == "line one\nline two"
            assert [f.name for f in reopened.fields] == [
                "NAME",
                "AGE",
                "JOINED",
                "ACTIVE",
                "NOTES",
            ]
            assert reopened.path.with_suffix(".dbt").exists()

    def test_long_and_unstorable_text_never_fails(self, table: DbfTable) -> None:
        row = table.append({"NAME": "Иван Petrovich-Smirnov"})
        assert row.text("NAME") == "???? Petro"

    def test_update_changes_only_given_fields(self, table: DbfTable) -> None:
        table.append({"NAME": "Ada", "AGE": 36})
        table.update(0, {"AGE": 37})
        assert table.rows[0].text("NAME") == "Ada"
        assert table.rows[0].values["AGE"] == 37

    def test_delete_marks_and_pack_removes(self, table: DbfTable) -> None:
        for name in ("A", "B", "C"):
            table.append({"NAME": name})
        table.delete(1)
        assert [r.text("NAME") for r in table.live_rows()] == ["A", "C"]
        table.recall(1)
        assert len(table.live_rows()) == 3
        table.delete(1)
        assert table.pack() == 1
        assert [r.text("NAME") for r in table.rows] == ["A", "C"]
        assert [r.recno for r in table.rows] == [0, 1]

    def test_unknown_field_is_an_error(self, table: DbfTable) -> None:
        with pytest.raises(KeyError):
            table.append({"NOPE": "x"})


def test_data_dir_honours_override(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path / "base"))
    assert data_dir() == tmp_path / "base"
    assert data_dir().is_dir()
