"""Mail merge using a dBase table (contacts.dbf) as the data source."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from textual.app import App
from textual.widgets import Static

from safari_base.contacts_import import import_google_contacts
from safari_core.dbf_table import DbfTable
from safari_core.mail_merge_db import load_mail_merge_db, mail_merge_from_dbf
from safari_writer.editor.codes import CTRL_MERGE
from safari_writer.screens.mail_merge import MailMergeScreen
from safari_writer.screens.print_screen import render_preview_lines
from safari_writer.state import AppState

SAMPLE = (
    Path(__file__).parents[1] / "test_base" / "fixtures" / "google_contacts_sample.csv"
)


@pytest.fixture
def table(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path))
    import_google_contacts(SAMPLE, tmp_path / "contacts.dbf")
    return tmp_path / "contacts.dbf"


class TestConversion:
    def test_fields_are_numbered_in_table_order_without_memos(
        self, table: Path
    ) -> None:
        db = mail_merge_from_dbf(table)
        names = [f.name for f in db.fields]
        assert names[:3] == ["FIRSTNAME", "MIDDLENAME", "LASTNAME"]
        assert "NOTES" not in names and "EXTRA" not in names
        assert db.source_table == str(table)

    def test_deleted_records_are_left_out(self, table: Path) -> None:
        with DbfTable.open(table) as t:
            t.delete(0)
        assert len(mail_merge_from_dbf(table).records) == 3

    def test_load_mail_merge_db_accepts_dbf(self, table: Path) -> None:
        db = load_mail_merge_db(table)
        assert db.source_table and len(db.records) == 4

    def test_json_databases_are_not_table_backed(self, tmp_path: Path) -> None:
        from safari_core.mail_merge_db import MailMergeDB, save_mail_merge_db

        path = tmp_path / "db.json"
        save_mail_merge_db(MailMergeDB(), path)
        assert load_mail_merge_db(path).source_table == ""


class TestPrinting:
    def test_preview_prints_one_letter_per_contact(self, table: Path) -> None:
        state = AppState()
        state.buffer = [f"Dear {CTRL_MERGE}1 {CTRL_MERGE}3,"]
        state.mail_merge_db = load_mail_merge_db(table)
        lines = render_preview_lines(state.buffer, state.fmt, state.mail_merge_db)
        text = "\n".join(line.plain for line in lines)
        assert "Dear Ada Lovelace," in text
        assert "Dear Zoë Müller," in text
        assert text.count("Dear ") == 4

    def test_cli_export_with_a_dbf_merge_db(self, table: Path, tmp_path: Path) -> None:
        from safari_shell.cli import main
        from safari_writer.format_codec import encode_sfw

        doc = tmp_path / "letter.sfw"
        doc.write_text(encode_sfw([f"Dear {CTRL_MERGE}1,"]), encoding="utf-8")
        out = tmp_path / "letter.md"
        assert (
            main(
                [
                    "export",
                    "markdown",
                    str(doc),
                    "-o",
                    str(out),
                    "--merge-db",
                    str(table),
                ]
            )
            == 0
        )
        assert "Dear" in out.read_text(encoding="utf-8")


class TestScreen:
    def run(self, state: AppState, keys: list[str]) -> tuple[MailMergeScreen, str]:
        result: dict[str, object] = {}

        class Host(App[None]):
            def on_mount(self) -> None:
                self.push_screen(MailMergeScreen(state))

        async def go() -> None:
            app = Host()
            async with app.run_test(size=(100, 34)) as pilot:
                await pilot.pause()
                for key in keys:
                    await pilot.press(key)
                screen = app.screen
                assert isinstance(screen, MailMergeScreen)
                body = str(screen.query_one("#mm-body", Static).render())
                message = str(screen.query_one("#mm-message", Static).render())
                result.update(screen=screen, text=body + "\n" + message)

        asyncio.run(go())
        return result["screen"], str(result["text"])  # type: ignore[return-value]

    def test_d_chooses_a_table_and_shows_merge_codes(self, table: Path) -> None:
        state = AppState()
        _screen, text = self.run(state, ["d", "enter"])
        assert state.mail_merge_db is not None
        assert state.mail_merge_db.source_table == str(table)
        assert "Table: CONTACTS (4 records" in text
        assert "@1 FIRSTNAME" in text and "@3 LASTNAME" in text

    def test_table_data_cannot_be_edited_here(self, table: Path) -> None:
        state = AppState()
        _screen, text = self.run(state, ["d", "enter", "e"])
        assert "edit it in Safari File" in text
        assert state.mail_merge_db is not None and len(state.mail_merge_db.records) == 4

    def test_no_tables_explains_how_to_get_one(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path))
        _screen, text = self.run(AppState(), ["d"])
        assert "No dBase tables yet" in text
