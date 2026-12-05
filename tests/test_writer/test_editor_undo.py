"""Tests for grouped undo/redo (safari_writer.editor.undo)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from safari_writer.editor.document import Document
from safari_writer.editor.undo import UndoHistory
from safari_writer.state import AppState
from tests.test_writer.editor_helpers import make_editor, press


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_state(text: str = "") -> tuple[AppState, FakeClock]:
    state = AppState()
    state.buffer = text.split("\n") if text else [""]
    clock = FakeClock()
    state.undo = UndoHistory(clock=clock)
    return state, clock


def type_text(state: AppState, text: str) -> None:
    doc = Document(state)
    for ch in text:
        state.undo.begin(state, "type", ch)
        doc.type_char(ch)
        state.undo.note_cursor(state)


class TestCoalescing:
    def test_one_word_is_one_step(self) -> None:
        state, _ = make_state()
        type_text(state, "hello")
        assert state.undo.undo(state)
        assert state.buffer == [""]
        assert (state.cursor_row, state.cursor_col) == (0, 0)

    def test_each_word_is_its_own_step(self) -> None:
        state, _ = make_state()
        type_text(state, "hello world")
        state.undo.undo(state)
        assert state.buffer == ["hello"]
        state.undo.undo(state)
        assert state.buffer == [""]

    def test_pause_starts_new_step(self) -> None:
        state, clock = make_state()
        type_text(state, "ab")
        clock.now += 5
        type_text(state, "cd")
        state.undo.undo(state)
        assert state.buffer == ["ab"]

    def test_moving_the_cursor_starts_new_step(self) -> None:
        state, _ = make_state()
        type_text(state, "abc")
        state.cursor_col = 1
        type_text(state, "X")
        state.undo.undo(state)
        assert state.buffer == ["abc"]

    def test_other_commands_do_not_coalesce(self) -> None:
        state, _ = make_state("ab")
        doc = Document(state)
        state.cursor_col = 2
        for _ in range(2):
            state.undo.begin(state, "backspace")
            doc.backspace()
        state.undo.undo(state)
        assert state.buffer == ["a"]


class TestRedo:
    def test_redo_reapplies(self) -> None:
        state, _ = make_state()
        type_text(state, "hi")
        state.undo.undo(state)
        assert state.undo.redo(state)
        assert state.buffer == ["hi"]
        assert state.cursor_col == 2

    def test_new_edit_clears_redo(self) -> None:
        state, _ = make_state()
        type_text(state, "hi")
        state.undo.undo(state)
        type_text(state, "x")
        state.undo.close(state)
        assert not state.undo.redo(state)

    def test_nothing_to_undo(self) -> None:
        state, _ = make_state("text")
        assert not state.undo.undo(state)
        assert not state.undo.redo(state)


class TestStorage:
    def test_records_store_only_changed_lines(self) -> None:
        state, _ = make_state("\n".join(f"line {i}" for i in range(1000)))
        state.cursor_row, state.cursor_col = 500, 0
        type_text(state, "X")
        state.undo.close(state)
        record = state.undo._undo[-1]
        assert record.start == 500
        assert record.old == ("line 500",)
        assert record.new == ("Xline 500",)

    def test_cap_drops_oldest(self) -> None:
        state, _ = make_state()
        state.undo.cap = 3
        doc = Document(state)
        for _ in range(5):
            state.undo.begin(state, "enter")
            doc.insert_newline()
        state.undo.close(state)
        assert len(state.undo) == 3


class TestEditorIntegration:
    def test_ctrl_z_undoes_a_typed_word(self) -> None:
        ed = make_editor("", "notes.txt")
        for ch in "hello":
            press(ed, ch, ch)
        press(ed, "ctrl+z")
        assert ed.state.buffer == [""]

    def test_ctrl_y_redoes(self) -> None:
        ed = make_editor("", "notes.txt")
        for ch in "hi":
            press(ed, ch, ch)
        press(ed, "ctrl+z")
        press(ed, "ctrl+y")
        assert ed.state.buffer == ["hi"]

    def test_undo_restores_deleted_selection(self) -> None:
        ed = make_editor("hello world", "notes.txt")
        press(ed, "shift+end")
        press(ed, "delete")
        assert ed.state.buffer == [""]
        press(ed, "ctrl+z")
        assert ed.state.buffer == ["hello world"]

    def test_app_level_push_and_pop_still_work(self) -> None:
        state, _ = make_state("abc")
        state.push_undo("external")
        state.buffer[0] = "changed"
        assert state.pop_undo()
        assert state.buffer == ["abc"]


# ---------------------------------------------------------------------------
# Property: undoing everything restores the original buffer
# ---------------------------------------------------------------------------

_OPS = st.sampled_from(
    ["type", "space", "enter", "backspace", "delete", "left", "right", "paste"]
)


@settings(max_examples=150, deadline=None)
@given(
    start=st.lists(st.text(alphabet="ab ", max_size=6), min_size=1, max_size=4),
    ops=st.lists(_OPS, max_size=40),
)
def test_undo_all_restores_original(start: list[str], ops: list[str]) -> None:
    state, clock = make_state()
    state.buffer = list(start)
    state.clipboard = "x\ny"
    doc = Document(state)
    original = list(state.buffer)
    for op in ops:
        clock.now += 0.1
        if op in ("left", "right"):
            getattr(doc, f"move_{op}")()
            state.undo.note_cursor(state)
            continue
        char = {"type": "a", "space": " "}.get(op, "")
        state.undo.begin(state, "type" if char else op, char)
        if char:
            doc.type_char(char)
        elif op == "enter":
            doc.insert_newline()
        elif op == "backspace":
            doc.backspace()
        elif op == "delete":
            doc.delete_char()
        elif op == "paste":
            doc.paste()
        state.undo.note_cursor(state)
        assert 0 <= state.cursor_row < len(state.buffer)
        assert 0 <= state.cursor_col <= len(state.buffer[state.cursor_row])
    while state.undo.undo(state):
        pass
    assert state.buffer == original
