"""The REPL screen: INPUT and programs without an end must not take the app with them."""

from __future__ import annotations

import asyncio
from pathlib import Path

from safari_repl.app import SafariReplApp
from safari_repl.screens import ReplEditorScreen
from safari_repl.state import ReplState


async def _type(pilot, *lines: str) -> None:  # type: ignore[no-untyped-def]
    for line in lines:
        await pilot.press(*("space" if c == " " else c for c in line), "enter")


def _session(tmp_path: Path, *lines: str, source: str = "") -> list[str]:
    state = ReplState()
    if source:
        state.loaded_path = tmp_path / "x.bas"
        state.loaded_path.write_text(source, encoding="utf-8")

    async def go() -> None:
        app = SafariReplApp()
        async with app.run_test() as pilot:
            screen = ReplEditorScreen(state)
            screen._repl.interpreter.patience = 0.1
            await app.push_screen(screen)
            await _type(pilot, *lines)

    asyncio.run(go())
    return state.output_lines


def test_input_is_answered_on_the_next_line(tmp_path: Path) -> None:
    source = 'INPUT "WHO"; N$\nPRINT "HI "; N$\n'
    shown = _session(tmp_path, "RUN", "Bo", source=source)
    assert shown[-1] == "HI Bo"


def test_a_program_without_an_end_gives_the_screen_back(tmp_path: Path) -> None:
    shown = _session(tmp_path, "RUN", "?5", source="10 GOTO 10\n")
    assert any("Still running" in line for line in shown)
    assert shown[-1] == "5"
