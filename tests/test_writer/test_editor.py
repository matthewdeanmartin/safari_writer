"""Unit tests for EditorArea buffer manipulation logic.

These tests instantiate EditorArea directly (no running TUI) by monkey-patching
the Widget.__init__ so Textual's app context isn't required.
"""

from unittest.mock import MagicMock, patch

from safari_core.file_types import resolve_file_profile
from safari_core.program_runner import ProgramExecutionResult
from safari_core.screens.output_screen import OutputScreen
from safari_writer.screens.editor import (
    CTRL_BOLD,
    CTRL_CENTER,
    EditorScreen,
)
from safari_writer.state import AppState
from tests.test_writer.editor_helpers import make_editor

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------




# ---------------------------------------------------------------------------
# Typing
# ---------------------------------------------------------------------------


class TestTypeChar:
    def test_basic_insert(self):
        ed = make_editor("")
        ed.doc.type_char("a")
        assert ed.state.buffer[0] == "a"
        assert ed.state.cursor_col == 1

    def test_insert_mode_inserts(self):
        ed = make_editor("bc")
        ed.state.insert_mode = True
        ed.doc.type_char("a")
        assert ed.state.buffer[0] == "abc"

    def test_typeover_mode_replaces(self):
        ed = make_editor("bc")
        ed.state.insert_mode = False
        ed.doc.type_char("a")
        assert ed.state.buffer[0] == "ac"

    def test_caps_mode(self):
        ed = make_editor("")
        ed.state.caps_mode = True
        ed.doc.type_char("a")
        assert ed.state.buffer[0] == "A"

    def test_marks_modified(self):
        ed = make_editor("")
        ed.state.modified = False
        ed.doc.type_char("x")
        assert ed.state.modified


# ---------------------------------------------------------------------------
# Word wrap
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Newline insertion
# ---------------------------------------------------------------------------


class TestInsertNewline:
    def test_splits_line(self):
        ed = make_editor("hello world")
        ed.state.cursor_col = 5
        ed.doc.insert_newline()
        assert ed.state.buffer == ["hello", " world"]
        assert ed.state.cursor_row == 1
        assert ed.state.cursor_col == 0

    def test_enter_at_start(self):
        ed = make_editor("hello")
        ed.state.cursor_col = 0
        ed.doc.insert_newline()
        assert ed.state.buffer == ["", "hello"]

    def test_enter_at_end(self):
        ed = make_editor("hello")
        ed.state.cursor_col = 5
        ed.doc.insert_newline()
        assert ed.state.buffer == ["hello", ""]


# ---------------------------------------------------------------------------
# Backspace
# ---------------------------------------------------------------------------


class TestBackspace:
    def test_delete_char_before_cursor(self):
        ed = make_editor("ab")
        ed.state.cursor_col = 2
        ed.doc.backspace()
        assert ed.state.buffer[0] == "a"
        assert ed.state.cursor_col == 1

    def test_merge_with_prev_line(self):
        ed = make_editor("hello\nworld")
        ed.state.cursor_row = 1
        ed.state.cursor_col = 0
        ed.doc.backspace()
        assert ed.state.buffer == ["helloworld"]
        assert ed.state.cursor_row == 0
        assert ed.state.cursor_col == 5

    def test_noop_at_doc_start(self):
        ed = make_editor("hi")
        ed.state.cursor_row = 0
        ed.state.cursor_col = 0
        ed.doc.backspace()
        assert ed.state.buffer == ["hi"]


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


class TestDeleteChar:
    def test_delete_at_cursor(self):
        ed = make_editor("abc")
        ed.state.cursor_col = 1
        ed.doc.delete_char()
        assert ed.state.buffer[0] == "ac"

    def test_merge_next_line_at_eol(self):
        ed = make_editor("hello\nworld")
        ed.state.cursor_col = 5
        ed.doc.delete_char()
        assert ed.state.buffer == ["helloworld"]

    def test_noop_at_doc_end(self):
        ed = make_editor("hi")
        ed.state.cursor_col = 2
        ed.doc.delete_char()
        assert ed.state.buffer == ["hi"]


# ---------------------------------------------------------------------------
# Cut / Copy / Paste
# ---------------------------------------------------------------------------


class TestClipboard:
    def test_cut_removes_line(self):
        ed = make_editor("line1\nline2")
        ed.state.cursor_row = 0
        ed.doc.cut()
        assert ed.state.buffer == ["line2"]
        assert ed.state.clipboard == "line1"

    def test_cut_single_line_clears(self):
        ed = make_editor("only")
        ed.doc.cut()
        assert ed.state.buffer == [""]

    def test_copy_does_not_modify(self):
        ed = make_editor("hello\nworld")
        ed.state.cursor_row = 0
        ed.doc.copy()
        assert ed.state.clipboard == "hello"
        assert ed.state.buffer == ["hello", "world"]

    def test_paste_inline_at_cursor(self):
        ed = make_editor("hello\nworld")
        ed.state.clipboard = "middle"
        ed.state.cursor_row = 0
        ed.state.cursor_col = 5  # end of "hello"
        ed.doc.paste()
        assert ed.state.buffer[0] == "hellomiddle"
        assert ed.state.cursor_col == 5 + len("middle")


# ---------------------------------------------------------------------------
# Delete to EOL / undelete
# ---------------------------------------------------------------------------


class TestDeleteToEol:
    def test_deletes_rest_of_line(self):
        ed = make_editor("hello world")
        ed.state.cursor_col = 5
        ed.doc.delete_to_eol()
        assert ed.state.buffer[0] == "hello"
        assert ed.state.last_deleted_line == " world"

    def test_undelete_restores(self):
        ed = make_editor("hello")
        ed.state.cursor_col = 5
        ed.state.last_deleted_line = " world"
        ed.doc.undelete()
        assert ed.state.buffer[0] == "hello world"


# ---------------------------------------------------------------------------
# Control character insertion
# ---------------------------------------------------------------------------


class TestControlChars:
    def test_insert_bold_marker(self):
        ed = make_editor("hi")
        ed.state.cursor_col = 0
        ed._insert_control(CTRL_BOLD)
        assert ed.state.buffer[0][0] == CTRL_BOLD
        assert ed.state.cursor_col == 1

    def test_insert_center_marker(self):
        ed = make_editor("text")
        ed.state.cursor_col = 2
        ed._insert_control(CTRL_CENTER)
        assert ed.state.buffer[0] == "te\x03xt"


# ---------------------------------------------------------------------------
# Word count
# ---------------------------------------------------------------------------


class TestWordCount:
    def test_word_count_message(self):
        ed = make_editor("one two three")
        mock_screen = MagicMock()
        with patch.object(
            type(ed), "screen", new_callable=lambda: property(lambda self: mock_screen)
        ):
            ed._word_count()
        mock_screen.set_message.assert_called_once_with("Word count (Document): 3")

    def test_word_count_multiline(self):
        ed = make_editor("one two\nthree four")
        mock_screen = MagicMock()
        with patch.object(
            type(ed), "screen", new_callable=lambda: property(lambda self: mock_screen)
        ):
            ed._word_count()
        mock_screen.set_message.assert_called_once_with("Word count (Document): 4")


# ---------------------------------------------------------------------------
# Alphabetize
# ---------------------------------------------------------------------------


class TestAlphabetize:
    def test_sorts_lines(self):
        ed = make_editor("banana\napple\ncherry")
        ed.doc.alphabetize()
        assert ed.state.buffer == ["apple", "banana", "cherry"]
        assert ed.state.cursor_row == 0
        assert ed.state.cursor_col == 0


# ---------------------------------------------------------------------------
# Case toggle
# ---------------------------------------------------------------------------


class TestCaseToggle:
    def test_lower_to_upper(self):
        ed = make_editor("hello")
        ed.state.cursor_col = 0
        ed.doc.toggle_case_at_cursor()
        assert ed.state.buffer[0][0] == "H"

    def test_upper_to_lower(self):
        ed = make_editor("Hello")
        ed.state.cursor_col = 0
        ed.doc.toggle_case_at_cursor()
        assert ed.state.buffer[0][0] == "h"

    def test_noop_at_eol(self):
        ed = make_editor("hi")
        ed.state.cursor_col = 2
        ed.doc.toggle_case_at_cursor()
        assert ed.state.buffer[0] == "hi"


# ---------------------------------------------------------------------------
# Editor footer
# ---------------------------------------------------------------------------


class TestEditorFooter:
    def test_status_bar_shows_full_editor_status(self, monkeypatch):
        import safari_writer.screens.editor as editor_screen

        # Caps Lock state comes from the OS, not from a key event.
        monkeypatch.setattr(editor_screen, "caps_lock_on", lambda: True)
        state = AppState(filename="draft.sfw", insert_mode=False)
        screen = EditorScreen(state)
        text = screen._status_text()

        assert "[draft.sfw]" in text
        assert "[Type-over]" in text
        assert "[Uppercase]" in text
        assert "[SFW]" in text

    def test_status_bar_defaults_to_sfw_and_insert_mode(self, monkeypatch):
        import safari_writer.screens.editor as editor_screen

        monkeypatch.setattr(editor_screen, "caps_lock_on", lambda: False)
        screen = EditorScreen(AppState())
        text = screen._status_text()

        assert "[Insert]" in text
        assert "[Lowercase]" in text
        assert "[SFW]" in text
        assert "[Safari Writer]" in text

    def test_status_bar_shows_plain_for_txt(self):
        state = AppState()
        state.filename = "notes.txt"
        state.file_profile = resolve_file_profile("notes.txt")
        screen = EditorScreen(state)
        text = screen._status_text()

        assert "[PLAIN]" in text
        assert "[Plain Text]" in text

    def test_help_bar_shows_run_for_basic_programs(self):
        state = AppState(filename="demo.bas")
        state.file_profile = resolve_file_profile("demo.bas")
        screen = EditorScreen(state)
        fake_app = MagicMock()
        fake_app._fed_compose_active = False

        with patch.object(
            type(screen),
            "app",
            new_callable=lambda: property(lambda self: fake_app),
        ):
            assert "F5 Run" in screen._help_bar_text()


class TestProgramExecution:
    def test_run_program_pushes_output_screen(self, monkeypatch):
        screen = make_editor('10 PRINT "HI"')
        screen.state.filename = "demo.bas"
        screen.state.file_profile = resolve_file_profile("demo.bas")
        pushed: list[OutputScreen] = []
        fake_app = MagicMock()
        fake_app.push_screen.side_effect = pushed.append
        monkeypatch.setattr(
            "safari_writer.editor.view.run_program_source",
            lambda source, *, profile, filename, working_path, stdin_text: (
                ProgramExecutionResult(
                    title="SAFARI BASIC OUTPUT",
                    output="HI",
                    success=True,
                )
            ),
        )

        with patch.object(
            type(screen),
            "app",
            new_callable=lambda: property(lambda self: fake_app),
        ):
            screen._run_program()

        assert len(pushed) == 1
        assert pushed[0]._title == "SAFARI BASIC OUTPUT"
        assert pushed[0]._output_lines == ["HI"]


class TestReplacePromptShortcut:
    def test_alt_h_opens_replace_prompt(self):
        ed = make_editor("hello")
        ed.refresh = MagicMock()
        mock_screen = MagicMock()
        event = MagicMock()
        event.key = "alt+h"
        event.character = None

        with patch.object(
            type(ed), "screen", new_callable=lambda: property(lambda self: mock_screen)
        ):
            ed.on_key(event)

        assert ed._replace_active is True
        mock_screen.set_message.assert_called_with("Replace with: ")

    def test_backspace_deletes_prompt_input(self):
        ed = make_editor("hello")
        ed.refresh = MagicMock()
        mock_screen = MagicMock()
        ed._replace_active = True
        ed._input_buffer = "pear"

        event = MagicMock()
        event.key = "backspace"
        event.character = None

        with patch.object(
            type(ed), "screen", new_callable=lambda: property(lambda self: mock_screen)
        ):
            ed._handle_prompt_key(event)

        assert ed._input_buffer == "pea"
        mock_screen.set_message.assert_called_with("Replace with: pea█")

    def test_alt_n_replaces_current_and_finds_next(self):
        ed = make_editor("hello hello")
        ed.refresh = MagicMock()
        mock_screen = MagicMock()
        ed.state.search_string = "hello"
        ed.state.replace_string = "hi"
        event = MagicMock()
        event.key = "alt+n"
        event.character = "n"

        with patch.object(
            type(ed), "screen", new_callable=lambda: property(lambda self: mock_screen)
        ):
            ed.on_key(event)

        assert ed.state.buffer[0].startswith("hi ")
