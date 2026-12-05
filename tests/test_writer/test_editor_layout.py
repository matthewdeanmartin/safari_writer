"""Tests for mapping buffer lines to screen rows (safari_writer.editor.layout)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from safari_writer.editor.codes import CTRL_BOLD, CTRL_GLYPHS, CTRL_RIGHT
from safari_writer.editor.layout import layout_line


def rows_text(text: str, width: int | None) -> list[str]:
    lay = layout_line(text, width, CTRL_GLYPHS)
    return [text[r.start : r.end] for r in lay.rows]


class TestWrapping:
    def test_no_width_means_one_row(self) -> None:
        assert rows_text("a b c " * 50, None) == ["a b c " * 50]

    def test_breaks_after_spaces(self) -> None:
        assert rows_text("hello world again", 12) == ["hello world ", "again"]

    def test_long_word_breaks_mid_word(self) -> None:
        assert rows_text("abcdefghij", 4) == ["abcd", "efgh", "ij"]

    def test_trailing_spaces_hang_instead_of_starting_a_row(self) -> None:
        assert rows_text("abcd   efg", 4) == ["abcd   ", "efg"]

    def test_full_last_row_gets_room_for_cursor(self) -> None:
        lay = layout_line("abcd", 4, CTRL_GLYPHS)
        assert len(lay.rows) == 2
        assert lay.row_of(4) == 1
        assert lay.x_of(4) == 0

    def test_empty_line_is_one_empty_row(self) -> None:
        lay = layout_line("", 10, CTRL_GLYPHS)
        assert [(r.start, r.end) for r in lay.rows] == [(0, 0)]


class TestCellWidths:
    def test_tab_expands_to_next_stop(self) -> None:
        lay = layout_line("a\tb", None, CTRL_GLYPHS, tab_size=8)
        assert lay.xs == (0, 1, 8)
        assert lay.glyphs[1] == " " * 7

    def test_wide_characters_take_two_cells(self) -> None:
        lay = layout_line("日本x", None, CTRL_GLYPHS)
        assert lay.xs == (0, 2, 4)
        assert lay.x_of(3) == 5

    def test_formatting_codes_use_glyph_width(self) -> None:
        lay = layout_line(CTRL_RIGHT + "x" + CTRL_BOLD, None, CTRL_GLYPHS)
        assert lay.glyphs == ("→→", "x", "←")
        assert lay.xs == (0, 2, 3)

    def test_other_control_characters_are_shown_as_placeholder(self) -> None:
        lay = layout_line("a\x1bb", None, CTRL_GLYPHS)
        assert lay.glyphs == ("a", "?", "b")


class TestCursorMapping:
    def test_boundary_column_belongs_to_next_row(self) -> None:
        lay = layout_line("hello world", 6, CTRL_GLYPHS)
        assert [(r.start, r.end) for r in lay.rows] == [(0, 6), (6, 11)]
        assert lay.row_of(6) == 1
        assert lay.x_of(6) == 0

    def test_col_at_past_end_of_wrapped_row_stays_on_row(self) -> None:
        lay = layout_line("ab cdefgh", 4, CTRL_GLYPHS)
        first = lay.rows[0]
        col = lay.col_at(0, 99)
        assert first.start <= col < first.end

    def test_col_at_past_end_of_last_row_is_line_end(self) -> None:
        lay = layout_line("abc", None, CTRL_GLYPHS)
        assert lay.col_at(0, 99) == 3

    def test_col_at_inside_wide_character(self) -> None:
        lay = layout_line("日本", None, CTRL_GLYPHS)
        assert lay.col_at(0, 3) == 1


_TEXT = st.text(alphabet="ab \t日" + CTRL_BOLD + CTRL_RIGHT, max_size=40)


@settings(max_examples=300, deadline=None)
@given(text=_TEXT, width=st.one_of(st.none(), st.integers(min_value=2, max_value=12)))
def test_rows_cover_the_line_and_cursor_round_trips(
    text: str, width: int | None
) -> None:
    lay = layout_line(text, width, CTRL_GLYPHS)
    # Rows are contiguous and cover every character exactly once.
    assert lay.rows[0].start == 0
    assert lay.rows[-1].end == len(text)
    for a, b in zip(lay.rows, lay.rows[1:], strict=False):
        assert a.end == b.start
    # Every cursor position maps to a row and back to itself.
    for col in range(len(text) + 1):
        row = lay.row_of(col)
        assert lay.col_at(row, lay.x_of(col)) == col
