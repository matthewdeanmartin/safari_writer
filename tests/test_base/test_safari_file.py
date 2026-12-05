"""Safari File: model tests and pilot tests driving the real screens."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import Static

from safari_base.contacts_import import import_google_contacts
from safari_base.dbf_table import DbfTable
from safari_base.file.app import SafariFileApp
from safari_base.file.model import FileView, display_name, list_columns
from safari_base.file.screens import CardScreen, FileListScreen, MemoScreen, YesNoScreen

SAMPLE = Path(__file__).parent / "fixtures" / "google_contacts_sample.csv"


@pytest.fixture
def data(tmp_path: Path, monkeypatch) -> Path:
    """A data folder containing contacts.dbf imported from the synthetic sample."""
    monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path))
    monkeypatch.delenv("SAFARI_HEADLESS", raising=False)
    import_google_contacts(SAMPLE, tmp_path / "contacts.dbf")
    return tmp_path


def names(path: Path) -> list[str]:
    with DbfTable.open(path) as table:
        view = FileView(table)
        return [display_name(table, view.row(r)) for r in view.order]


def run(
    script: Callable[[Pilot[None]], Awaitable[None]], path: Path | None = None
) -> None:
    async def go() -> None:
        app = SafariFileApp(path)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await script(pilot)

    asyncio.run(go())


def text_of(pilot: Pilot[None], selector: str) -> str:
    return str(pilot.app.screen.query_one(selector, Static).render())


async def type_text(pilot: Pilot[None], text: str) -> None:
    await pilot.press(*["space" if ch == " " else ch for ch in text])


class TestModel:
    def test_contacts_sort_people_by_last_name_and_companies_by_name(
        self, data: Path
    ) -> None:
        assert names(data / "contacts.dbf") == [
            "Acme Plumbing",
            "Ada Lovelace",
            "Zoë Müller",
            "???? Petrov",
        ]

    def test_find_searches_every_field_case_insensitively(self, data: Path) -> None:
        with DbfTable.open(data / "contacts.dbf") as table:
            view = FileView(table)
            view.set_find("CHESS")  # in Zoë's notes
            assert [display_name(table, view.row(r)) for r in view.visible] == [
                "Zoë Müller"
            ]
            assert list_columns(table)[0] == "LASTNAME"


class TestListScreen:
    def test_opens_contacts_and_typing_finds(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            assert "4 RECORDS" in text_of(pilot, "#title")
            await type_text(pilot, "plumb")
            assert "1 OF 4 RECORDS" in text_of(pilot, "#title")
            assert "Acme Plumbing" in text_of(pilot, "#body")
            await pilot.press("escape")  # clears the find text, stays
            assert isinstance(pilot.app.screen, FileListScreen)
            assert "4 RECORDS" in text_of(pilot, "#title")

        run(script)

    def test_arrows_move_and_never_type(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            screen = pilot.app.screen
            assert isinstance(screen, FileListScreen)
            await pilot.press("down", "down", "right", "left")
            assert screen.cursor == 2
            assert screen.view is not None and screen.view.find == ""

        run(script)

    def test_delete_asks_first(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await pilot.press("delete")
            assert isinstance(pilot.app.screen, YesNoScreen)
            await pilot.press("n")
            assert isinstance(pilot.app.screen, FileListScreen)
            await pilot.press("delete", "y")
            assert "3 RECORDS" in text_of(pilot, "#title")

        run(script)
        assert names(data / "contacts.dbf") == [
            "Ada Lovelace",
            "Zoë Müller",
            "???? Petrov",
        ]

    def test_empty_folder_offers_import(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path))

        async def script(pilot: Pilot[None]) -> None:
            assert "No records yet" in str(
                pilot.app.screen.query_one("#body", Static).render()
            )
            await pilot.press("f9")
            await type_text(pilot, str(SAMPLE))
            await pilot.press("enter")
            await pilot.pause()
            assert "4 RECORDS" in text_of(pilot, "#title")
            assert "Imported 4 contact(s)" in text_of(pilot, "#message")

        run(script)


class TestCard:
    def test_edit_save_and_see_it_after_reopening(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await type_text(pilot, "lovelace")
            await pilot.press("enter")
            assert isinstance(pilot.app.screen, CardScreen)
            await pilot.press("down")  # Middle name
            await type_text(pilot, "King")
            await pilot.press("f10")
            assert "Saved." in text_of(pilot, "#card-message")
            await pilot.press("escape")
            assert isinstance(pilot.app.screen, FileListScreen)

        run(script)
        with DbfTable.open(data / "contacts.dbf") as table:
            ada = next(r for r in table.rows if r.text("LASTNAME") == "Lovelace")
            assert ada.text("MIDDLENAME") == "King"

    def test_leaving_unsaved_changes_asks(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await pilot.press("enter")
            await type_text(pilot, "X")
            await pilot.press("escape")
            assert isinstance(pilot.app.screen, YesNoScreen)
            await pilot.press("n")  # discard
            assert isinstance(pilot.app.screen, FileListScreen)

        run(script)
        assert names(data / "contacts.dbf")[0] == "Acme Plumbing"

    def test_unstorable_characters_are_refused(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await pilot.press("enter")
            await pilot.press("ж")
            assert "can't be stored" in text_of(pilot, "#card-message")

        run(script)

    def test_new_record_and_memo_editor(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await pilot.press("insert")
            assert isinstance(pilot.app.screen, CardScreen)
            await type_text(pilot, "Grace")
            await pilot.press("down", "down")  # Last name
            await type_text(pilot, "Hopper")
            screen = pilot.app.screen
            assert isinstance(screen, CardScreen)
            screen.index = [f.name for f in screen.fields].index("NOTES")
            await pilot.press("enter")
            assert isinstance(pilot.app.screen, MemoScreen)
            await type_text(pilot, "Found a moth")
            await pilot.press("escape")
            assert isinstance(pilot.app.screen, CardScreen)
            await pilot.press("f10", "escape")

        run(script)
        with DbfTable.open(data / "contacts.dbf") as table:
            grace = next(r for r in table.rows if r.text("LASTNAME") == "Hopper")
            assert grace.text("FIRSTNAME") == "Grace"
            assert grace.text("NOTES") == "Found a moth"

    def test_page_down_moves_to_next_record(self, data: Path) -> None:
        async def script(pilot: Pilot[None]) -> None:
            await pilot.press("enter")
            await pilot.press("pagedown")
            assert "Ada Lovelace" in text_of(pilot, "#card-title")
            assert "(2 of 4)" in text_of(pilot, "#card-title")

        run(script)


class TestFromTheSuite:
    def test_main_menu_y_opens_safari_file_and_esc_returns(self, data: Path) -> None:
        from safari_shell.app import SafariWriterApp
        from safari_writer.screens.main_menu import MainMenuScreen

        async def go() -> None:
            app = SafariWriterApp()
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                assert isinstance(app.screen, MainMenuScreen)
                assert "Safari File" in "\n".join(
                    str(w.render()) for w in app.screen.query(Static)
                )
                await pilot.press("y")
                await pilot.pause()
                assert isinstance(app.screen, FileListScreen)
                await pilot.press("escape")
                await pilot.pause()
                assert isinstance(app.screen, MainMenuScreen)

        asyncio.run(go())
