"""Key map and command dispatch tests (safari_writer.editor.commands)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from safari_writer.editor.commands import KEYMAP, TYPE_COMMAND
from safari_writer.editor.view import EditorArea
from safari_writer.screens.editor import HelpScreen
from tests.test_writer.editor_helpers import make_editor, press


def with_app(ed: EditorArea) -> tuple[MagicMock, object]:
    """Give ``ed`` a mock app; returns (app, patcher context)."""
    app = MagicMock()
    app._fed_compose_active = False
    return app, patch.object(type(ed), "app", new_callable=lambda: property(lambda self: app))


class TestKeymapIntegrity:
    @pytest.mark.parametrize("key", sorted(KEYMAP))
    def test_every_key_names_a_real_method(self, key: str) -> None:
        assert callable(getattr(EditorArea, KEYMAP[key].method, None)), key

    def test_type_command_exists(self) -> None:
        assert callable(getattr(EditorArea, TYPE_COMMAND.method))

    @pytest.mark.parametrize(
        "dead_key", ["ctrl+m", "ctrl+left_square_bracket", "ctrl+h", "caps_lock"]
    )
    def test_keys_terminals_swallow_are_not_bound(self, dead_key: str) -> None:
        # See spec/learnings/02_terminal_shortcuts_and_footer.md
        assert dead_key not in KEYMAP


class TestMovement:
    def test_word_jump_right_and_left(self) -> None:
        ed = make_editor("alpha beta\ngamma")
        press(ed, "ctrl+right")
        assert ed.doc.cursor == (0, 6)
        press(ed, "ctrl+right")
        assert ed.doc.cursor == (1, 0)
        press(ed, "ctrl+left")
        assert ed.doc.cursor == (0, 6)
        press(ed, "ctrl+left")
        assert ed.doc.cursor == (0, 0)

    def test_doc_home_and_end(self) -> None:
        ed = make_editor("one\ntwo\nthree")
        press(ed, "ctrl+end")
        assert ed.doc.cursor == (2, 5)
        press(ed, "ctrl+home")
        assert ed.doc.cursor == (0, 0)

    def test_page_down_and_up(self) -> None:
        ed = make_editor("\n".join(str(i) for i in range(100)))
        press(ed, "pagedown")
        assert ed.state.cursor_row > 0
        press(ed, "pageup")
        assert ed.state.cursor_row == 0

    def test_plain_movement_clears_selection(self) -> None:
        ed = make_editor("hello")
        press(ed, "shift+right")
        assert ed.doc.has_selection()
        press(ed, "right")
        assert not ed.doc.has_selection()


class TestEditing:
    def test_delete_to_end_of_file(self) -> None:
        ed = make_editor("keep this\ndrop\ndrop")
        ed.state.cursor_col = 4
        press(ed, "ctrl+shift+delete")
        assert ed.state.buffer == ["keep"]

    def test_insert_toggles_type_over(self) -> None:
        ed = make_editor("abc")
        press(ed, "x", "x")
        assert ed.state.buffer == ["xabc"]
        press(ed, "insert")
        press(ed, "y", "y")
        assert ed.state.buffer == ["xybc"]

    def test_title_prompt_sets_document_title(self) -> None:
        ed = make_editor("")
        press(ed, "ctrl+shift+n")
        for ch in "Memo":
            press(ed, ch, ch)
        press(ed, "enter")
        assert ed.state.doc_title == "Memo"
        assert ed.state.buffer == [""]

    def test_paste_event_uses_internal_clipboard(self) -> None:
        ed = make_editor("")
        ed.state.clipboard = "inside"
        event = MagicMock()
        event.text = "terminal junk"
        ed.on_paste(event)
        assert ed.state.buffer == ["inside"]
        event.stop.assert_called_once()

    def test_read_only_blocks_macro_runner(self) -> None:
        ed = make_editor("")
        ed.state.read_only = True
        app, patcher = with_app(ed)
        with patcher:  # type: ignore[attr-defined]
            press(ed, "ctrl+backslash")
        app.push_screen.assert_not_called()
        assert "Read-only" in ed.last_message


class TestAppCommands:
    @pytest.mark.parametrize(
        ("key", "action"),
        [
            ("ctrl+s", "_action_save_via_safari_dos"),
            ("ctrl+p", "_action_print"),
            ("f7", "_action_preview_slides"),
        ],
    )
    def test_keys_call_app_actions(self, key: str, action: str) -> None:
        ed = make_editor("")
        app, patcher = with_app(ed)
        with patcher:  # type: ignore[attr-defined]
            press(ed, key)
        getattr(app, action).assert_called_once()

    def test_f1_opens_help(self) -> None:
        ed = make_editor("")
        app, patcher = with_app(ed)
        with patcher:  # type: ignore[attr-defined]
            press(ed, "f1")
        assert isinstance(app.push_screen.call_args.args[0], HelpScreen)

    def test_escape_returns_to_menu(self) -> None:
        ed = make_editor("")
        app, patcher = with_app(ed)
        with patcher:  # type: ignore[attr-defined]
            press(ed, "escape")
        app.pop_screen.assert_called_once()

    def test_escape_finishes_fed_compose(self) -> None:
        ed = make_editor("")
        app, patcher = with_app(ed)
        app._fed_compose_active = True
        with patcher:  # type: ignore[attr-defined]
            press(ed, "escape")
        app.finish_fed_compose.assert_called_once()
        app.pop_screen.assert_not_called()
