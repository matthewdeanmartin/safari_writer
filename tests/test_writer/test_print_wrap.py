"""Paragraph wrapping for line-by-line exporters (PDF, PostScript)."""

from __future__ import annotations

import re

from safari_writer.editor.codes import CTRL_BOLD, CTRL_CENTER, CTRL_HEADER, CTRL_PARA
from safari_writer.export_pdf import export_pdf
from safari_writer.export_ps import export_postscript
from safari_writer.format_codec import strip_controls, wrap_for_print
from safari_writer.state import GlobalFormat

PARAGRAPH = (
    "It was a bright cold day in April, and the clocks were striking "
    "thirteen. Winston hurried through the glass doors of Victory Mansions."
)


def visible(line: str) -> str:
    return strip_controls([line])[0]


class TestWrapForPrint:
    def test_short_lines_are_untouched(self) -> None:
        assert wrap_for_print(["short line"], 40) == ["short line"]

    def test_paragraph_wraps_to_width(self) -> None:
        lines = wrap_for_print([PARAGRAPH], 30)
        assert len(lines) > 1
        assert all(len(line) <= 30 for line in lines)
        assert " ".join(lines) == PARAGRAPH

    def test_indent_only_on_first_line(self) -> None:
        lines = wrap_for_print([CTRL_PARA + PARAGRAPH], 30, para_indent=5)
        assert lines[0].startswith(CTRL_PARA)
        assert len(visible(lines[0])) <= 25
        assert not any(line.startswith(CTRL_PARA) for line in lines[1:])

    def test_bold_is_closed_and_reopened_across_breaks(self) -> None:
        text = "plain " + CTRL_BOLD + "bold words that keep going for a while" + CTRL_BOLD
        lines = wrap_for_print([text], 16)
        for line in lines:
            assert line.count(CTRL_BOLD) % 2 == 0, line  # each line balanced
        assert "".join(visible(line) + " " for line in lines).strip() == visible(text)

    def test_centering_repeats_on_each_line(self) -> None:
        lines = wrap_for_print([CTRL_CENTER + PARAGRAPH], 30)
        assert all(line.startswith(CTRL_CENTER) for line in lines)

    def test_structure_lines_are_untouched(self) -> None:
        header = CTRL_HEADER + PARAGRAPH
        assert wrap_for_print([header], 30) == [header]


class TestExportsWrap:
    def test_postscript_lines_fit_the_margins(self) -> None:
        fmt = GlobalFormat()
        width = fmt.right_margin - fmt.left_margin
        ps = export_postscript([PARAGRAPH], fmt, is_markdown=False)
        shown = re.findall(r"\((.*?)\) [\d.]+ [\d.]+ S$", ps, flags=re.MULTILINE)
        assert len(shown) > 1
        assert all(len(text) <= width for text in shown)

    def test_pdf_exports_long_paragraph(self) -> None:
        assert export_pdf([PARAGRAPH * 3], GlobalFormat(), is_markdown=False).startswith(b"%PDF")
