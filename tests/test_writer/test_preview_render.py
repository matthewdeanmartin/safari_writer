"""Tests for the Text-based print preview (safari_writer.preview_render)."""

from __future__ import annotations

import pytest

from safari_writer.editor.codes import (
    CTRL_BOLD,
    CTRL_CENTER,
    CTRL_HEADER,
    CTRL_HEADING,
    CTRL_PARA,
    CTRL_RIGHT,
    CTRL_SUB,
    CTRL_SUPER,
    TOGGLE_MARKERS,
)
from safari_writer.format_codec import expand_paragraph_marks
from safari_writer.preview_render import (
    SUB_FALLBACK,
    SUPER_FALLBACK,
    render_document,
    render_inline,
)
from safari_writer.screens.print_screen import _render_document
from safari_writer.state import GlobalFormat

BACKSLASH = "\\"
PARAGRAPH = (
    "It was a bright cold day in April, and the clocks were striking "
    "thirteen. Winston hurried through the glass doors."
)


def fmt(**overrides: int) -> GlobalFormat:
    f = GlobalFormat()
    f.left_margin, f.right_margin = 0, 40
    for key, value in overrides.items():
        setattr(f, key, value)
    return f


def body(buffer: list[str], f: GlobalFormat | None = None) -> list[str]:
    """Non-blank preview lines as plain text, trailing spaces removed."""
    lines = render_document(buffer, f or fmt())
    return [line.plain.rstrip() for line in lines if line.plain.strip()]


def fresh_state() -> dict[str, bool]:
    return {m: False for m in TOGGLE_MARKERS}


class TestParagraphMarks:
    def test_mid_line_marks_start_new_paragraphs(self) -> None:
        P = CTRL_PARA
        assert expand_paragraph_marks([f"x{P}x{P}x"]) == ["x", f"{P}x", f"{P}x"]

    def test_leading_mark_is_kept(self) -> None:
        P = CTRL_PARA
        assert expand_paragraph_marks([f"{P}a{P}b"]) == [f"{P}a", f"{P}b"]

    def test_structure_lines_are_not_split(self) -> None:
        line = CTRL_HEADER + "Title" + CTRL_PARA + "x"
        assert expand_paragraph_marks([line]) == [line]

    def test_preview_shows_each_paragraph_indented(self) -> None:
        P = CTRL_PARA
        assert body([f"x{P}x{P}x"], fmt(para_indent=5)) == ["x", "     x", "     x"]


class TestSuperAndSubscript:
    def test_digits_use_unicode_forms(self) -> None:
        text = f"mc{CTRL_SUPER}2{CTRL_SUPER} H{CTRL_SUB}2{CTRL_SUB}O"
        assert body([text]) == ["mc² H₂O"]

    @pytest.mark.parametrize(
        ("marker", "fallback"), [(CTRL_SUPER, SUPER_FALLBACK), (CTRL_SUB, SUB_FALLBACK)]
    )
    def test_characters_without_a_form_get_a_visible_style(
        self, marker: str, fallback: object
    ) -> None:
        styled, _ = render_inline(f"x{marker}Q{marker}", fresh_state())
        assert styled.plain == "xQ"
        styles = [span.style for span in styled.spans if span.start <= 1 < span.end]
        assert fallback in styles


class TestWrapping:
    def test_long_paragraph_wraps_at_page_width(self) -> None:
        lines = body([PARAGRAPH])
        assert len(lines) >= 3
        assert all(len(line) <= 40 for line in lines)
        assert " ".join(lines) == PARAGRAPH

    def test_paragraph_indent_on_first_line_only(self) -> None:
        lines = body([CTRL_PARA + PARAGRAPH], fmt(para_indent=5))
        assert lines[0].startswith("     It")
        assert not lines[1].startswith(" ")

    def test_left_margin_on_every_line(self) -> None:
        lines = body([PARAGRAPH], fmt(left_margin=4, right_margin=44))
        assert all(line.startswith("    ") and line[4] != " " for line in lines)

    def test_center_and_flush_right(self) -> None:
        lines = body([CTRL_CENTER + "Title", CTRL_RIGHT + "end"], fmt())
        assert lines[0] == " " * 17 + "Title"
        assert lines[1] == " " * 37 + "end"

    def test_full_justification_fills_lines_except_last(self) -> None:
        lines = [
            line.plain
            for line in render_document([PARAGRAPH], fmt(justification=1))
            if line.plain.strip()
        ]
        assert all(len(line) == 40 for line in lines[:-1])
        assert any("  " in line for line in lines[:-1])  # spaces were stretched
        assert "  " not in lines[-1].strip()  # last line is not stretched


class TestMarkupSafety:
    @pytest.mark.parametrize(
        "text",
        [
            f"C:{BACKSLASH}temp{BACKSLASH}" + CTRL_BOLD + "x" + CTRL_BOLD,
            "list[0] and [bold] literal",
            f"{BACKSLASH}[bold]not markup",
        ],
    )
    def test_document_text_is_never_markup(self, text: str) -> None:
        expected = text.replace(CTRL_BOLD, "")
        assert body([text]) == [expected]

    def test_headings_keep_brackets_and_backslashes(self) -> None:
        lines = body([CTRL_HEADING + "1" + "Arrays [x]", CTRL_HEADING + "1" + f"Dir{BACKSLASH}"])
        assert lines == ["1.0 Arrays [x]", f"2.0 Dir{BACKSLASH}"]

    def test_markup_wrapper_still_returns_strings(self) -> None:
        lines = _render_document(["plain"], fmt())
        assert all(isinstance(line, str) for line in lines)
