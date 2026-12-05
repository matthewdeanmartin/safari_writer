"""Safari Base admin screen (dBase III Plus style) and the interpreter fixes it relies on."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import Static

from safari_base.admin.screen import ASSIST, BROWSE, COMMAND, FORM, BaseAdminScreen
from safari_base.app import SafariBaseApp
from safari_base.contacts_import import import_google_contacts
from safari_base.file.screens import YesNoScreen
from safari_base.lang.environment import Environment
from safari_base.lang.interpreter import Interpreter
from safari_base.main import _resolve_target
from safari_core.dbf_table import DbfTable

SAMPLE = Path(__file__).parent / "fixtures" / "google_contacts_sample.csv"


@pytest.fixture
def data(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("SAFARI_BASE_DIR", str(tmp_path))
    monkeypatch.delenv("SAFARI_HEADLESS", raising=False)
    import_google_contacts(SAMPLE, tmp_path / "contacts.dbf")
    return tmp_path


def run(
    data: Path, script: Callable[[Pilot[None], BaseAdminScreen], Awaitable[None]]
) -> None:
    async def go() -> None:
        app = SafariBaseApp(data)
        async with app.run_test(size=(110, 32)) as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, BaseAdminScreen)
            await script(pilot, screen)

    asyncio.run(go())


async def command(pilot: Pilot[None], text: str) -> None:
    await pilot.press(*["space" if ch == " " else ch for ch in text], "enter")


def shown(pilot: Pilot[None], selector: str = "#main") -> str:
    return str(pilot.app.screen.query_one(selector, Static).render())


def contacts(data: Path) -> list[str]:
    with DbfTable.open(data / "contacts.dbf") as table:
        return [f"{r.text('FIRSTNAME')}|{r.text('CITY')}" for r in table.rows]


# ---------------------------------------------------------------------------
# Interpreter: commands the admin screen depends on
# ---------------------------------------------------------------------------


class TestInterpreterCommands:
    @pytest.fixture
    def interp(self, data: Path) -> Interpreter:
        it = Interpreter(Environment(work_dir=data))
        assert it.execute("USE contacts").success
        return it

    def out(self, it: Interpreter, cmd: str) -> str:
        result = it.execute(cmd)
        assert result.success, result.message
        return it.env.flush_output()

    def test_go_and_goto_move_the_pointer(self, interp: Interpreter) -> None:
        self.out(interp, "GO 2")
        assert interp.env.current_work_area().recno == 2  # type: ignore[union-attr]
        self.out(interp, "GOTO 3")
        assert interp.env.current_work_area().recno == 3  # type: ignore[union-attr]
        self.out(interp, "GO TOP")
        assert interp.env.current_work_area().recno == 1  # type: ignore[union-attr]

    def test_list_with_bare_field_list(self, interp: Interpreter) -> None:
        text = self.out(interp, "LIST FIRSTNAME, LASTNAME")
        header = text.splitlines()[0]
        assert (
            "FIRSTNAME" in header and "LASTNAME" in header and "COMPANY" not in header
        )
        assert "Lovelace" in text

    def test_display_shows_only_the_current_record(self, interp: Interpreter) -> None:
        self.out(interp, "GO 2")
        text = self.out(interp, "DISPLAY FIRSTNAME")
        assert "Zoë" in text and "Ada" not in text
        # The pointer stays put, so REPLACE works on the same record.
        self.out(interp, 'REPLACE CITY WITH "Paris"')
        assert "Paris" in self.out(interp, "DISPLAY CITY")

    def test_list_structure(self, interp: Interpreter) -> None:
        assert "FIRSTNAME    C" in self.out(interp, "LIST STRUCTURE")


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------


class TestCommandLine:
    def test_use_and_list(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "LIST LASTNAME")
            assert "Lovelace" in shown(pilot)
            status = shown(pilot, "#status")
            assert "Command Line" in status and "CONTACTS" in status

        run(data, script)

    def test_arrows_only_move_the_text_cursor(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await pilot.press("U", "S", "E", "left", "left", "right")
            assert screen.line == "USE" and screen.col == 2
            assert screen.state == COMMAND

        run(data, script)

    def test_up_recalls_history(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "COUNT")
            await pilot.press("up", "up")
            assert screen.line == "USE contacts"

        run(data, script)

    def test_escape_never_quits_but_quit_does(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await pilot.press("x", "escape", "escape")
            assert pilot.app.screen is screen and screen.line == ""
            await command(pilot, "QUIT")
            await pilot.pause()
            assert pilot.app.return_code is not None or not pilot.app.is_running

        run(data, script)

    def test_errors_are_shown_dbase_style(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "LIST")
            assert "*** No table is open in the current work area" in shown(pilot)

        run(data, script)


# ---------------------------------------------------------------------------
# ASSIST, BROWSE, APPEND/EDIT
# ---------------------------------------------------------------------------


class TestAssist:
    def test_menu_runs_or_prefills_commands(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await pilot.press("f2")
            assert screen.state == ASSIST
            await pilot.press("enter")  # Set Up > Database file -> "USE " prefilled
            assert screen.state == COMMAND and screen.line == "USE "
            await command(pilot, "contacts")
            await pilot.press(
                "f2", "right", "right", "right", "right", "enter"
            )  # Retrieve > List
            assert "Lovelace" in shown(pilot)

        run(data, script)


class TestBrowse:
    def test_arrows_move_and_typing_edits_a_cell(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "BROWSE")
            assert screen.state == BROWSE
            await pilot.press("down", "right")  # record 2, MIDDLENAME
            assert screen.area is not None and screen.area.recno == 2
            assert screen.b_field == 1
            await pilot.press("left")
            await pilot.press("Z", "o", "e", "enter")  # FIRSTNAME of record 2
            await pilot.press("escape")
            assert screen.state == COMMAND
            await command(pilot, "QUIT")

        run(data, script)
        assert contacts(data)[1].startswith("Zoe|")

    def test_ctrl_u_marks_for_deletion(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "BROWSE")
            await pilot.press("ctrl+u")
            assert "Del" in shown(pilot, "#status")
            await pilot.press("escape")
            await command(pilot, "PACK")
            await command(pilot, "QUIT")

        run(data, script)
        assert len(contacts(data)) == 3


class TestForms:
    def test_append_adds_records_until_escape(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "APPEND")
            assert screen.state == FORM and screen.f_new
            await pilot.press("G", "r", "a", "c", "e", "f10")
            assert (
                screen.f_new and screen.f_values["FIRSTNAME"] == ""
            )  # next blank record
            await pilot.press("escape")
            assert screen.state == COMMAND
            await command(pilot, "QUIT")

        run(data, script)
        assert contacts(data)[-1] == "Grace|"

    def test_edit_asks_before_leaving_changes(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            await command(pilot, "USE contacts")
            await command(pilot, "EDIT 1")
            for _ in range(13):  # down to CITY
                await pilot.press("down")
            await pilot.press(
                "backspace",
                "backspace",
                "backspace",
                "backspace",
                "backspace",
                "backspace",
            )
            await pilot.press("R", "o", "m", "e")
            await pilot.press("escape")
            assert isinstance(pilot.app.screen, YesNoScreen)
            await pilot.press("y")
            assert screen.state == COMMAND
            await command(pilot, "QUIT")

        run(data, script)
        assert contacts(data)[0] == "Ada|Rome"


class TestCommandLineArgument:
    def test_table_path_opens_its_folder_and_uses_it(self, data: Path) -> None:
        assert _resolve_target(str(data / "contacts.dbf")) == (data, "contacts")
        assert _resolve_target(str(data / "contacts")) == (data, "contacts")
        assert _resolve_target(str(data)) == (data, None)
        with pytest.raises(SystemExit):
            _resolve_target(str(data / "nope.dbf"))


class TestFromTheSuite:
    def test_main_menu_b_opens_base_and_quit_returns(self, data: Path) -> None:
        from safari_shell.app import SafariWriterApp
        from safari_writer.screens.main_menu import MainMenuScreen

        async def go() -> None:
            app = SafariWriterApp()
            async with app.run_test(size=(110, 32)) as pilot:
                await pilot.pause()
                await pilot.press("b")
                await pilot.pause()
                assert isinstance(app.screen, BaseAdminScreen)
                await pilot.press("escape")
                assert isinstance(app.screen, BaseAdminScreen)  # Esc doesn't leave
                await command(pilot, "QUIT")
                await pilot.pause()
                assert isinstance(app.screen, MainMenuScreen)

        asyncio.run(go())


class TestRobustness:
    def test_create_without_fields_explains_the_syntax(self, data: Path) -> None:
        it = Interpreter(Environment(work_dir=data))
        result = it.execute("CREATE pets")
        assert not result.success
        assert "CREATE TABLE name (" in result.message
        assert it.execute("CREATE TABLE pets (NAME C(10), AGE N(3,0))").success

    def test_unexpected_library_errors_do_not_kill_the_screen(self, data: Path) -> None:
        async def script(pilot: Pilot[None], screen: BaseAdminScreen) -> None:
            def boom(_command: str) -> None:
                raise RuntimeError("disk on fire")

            screen.interp.execute = boom  # type: ignore[method-assign,assignment]
            await command(pilot, "LIST")
            assert "*** RuntimeError: disk on fire" in shown(pilot)
            assert pilot.app.screen is screen

        run(data, script)
