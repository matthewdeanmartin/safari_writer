"""Render a document into styled lines for the ANSI print preview.

Builds ``rich.text.Text`` lines directly, never markup strings, so document
text can't be misread as formatting (backslashes, ``[brackets]``).

Each buffer line is a *paragraph* (the editor wraps on screen only), so this
module wraps paragraphs to the Global Format width, applies paragraph indent,
centring, flush right and full justification, then paginates with headers,
footers and page rules.

Terminals can't raise or lower text by half a line, so superscript and
subscript use Unicode superscript/subscript characters where they exist
(x², H₂O) and a visible style for characters that have none.
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from typing import Literal

from rich.console import Console
from rich.style import Style
from rich.text import Text

from safari_writer.editor.codes import (
    CTRL_BOLD,
    CTRL_CENTER,
    CTRL_CHAIN,
    CTRL_EJECT,
    CTRL_ELONGATE,
    CTRL_FOOTER,
    CTRL_FORM,
    CTRL_HEADER,
    CTRL_HEADING,
    CTRL_MERGE,
    CTRL_PARA,
    CTRL_RIGHT,
    CTRL_SUB,
    CTRL_SUPER,
    CTRL_UNDERLINE,
    TOGGLE_MARKERS,
)
from safari_writer.format_codec import expand_paragraph_marks
from safari_writer.heading_numbering import next_heading_number
from safari_writer.state import GlobalFormat

__all__ = [
    "PAGE_RULE_CHAR",
    "is_page_rule",
    "render_document",
    "render_inline",
    "strip_inline",
]

PAGE_RULE_CHAR = "─"

SUPERSCRIPTS: dict[str, str] = dict(
    zip(
        "0123456789+-=()abcdefghijklmnoprstuvwxyzABDEGHIJKLMNOPRTUVW",
        "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ",
        strict=True,
    )
)
SUBSCRIPTS: dict[str, str] = dict(
    zip(
        "0123456789+-=()aehijklmnoprstuvx",
        "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ",
        strict=True,
    )
)
# For characters with no Unicode super/subscript form.
SUPER_FALLBACK = Style(italic=True, color="cyan")
SUB_FALLBACK = Style(italic=True, color="yellow")

_PAGE_BREAK = Text("\x00page-break\x00")  # identity sentinel, never displayed


def strip_inline(text: str) -> str:
    """Remove control characters, keeping plain content (and tabs)."""
    return "".join(ch for ch in text if ord(ch) >= 0x20 or ch == "\t")


def _toggle_style(fmt: dict[str, bool]) -> Style:
    style = Style()
    if fmt.get(CTRL_BOLD):
        style += Style(bold=True)
    if fmt.get(CTRL_UNDERLINE):
        style += Style(underline=True)
    if fmt.get(CTRL_ELONGATE):
        style += Style(dim=True)
    return style


def render_inline(
    text: str, fmt_state: dict[str, bool]
) -> tuple[Text, dict[str, bool]]:
    """Render one line's inline formatting codes; returns (text, updated state)."""
    out = Text()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in TOGGLE_MARKERS:
            fmt_state[ch] = not fmt_state[ch]
            i += 1
            continue  # markers are invisible in print
        if ch == CTRL_MERGE:
            i += 1
            start = i
            while i < len(text) and text[i].isdigit():
                i += 1
            field_num = text[start:i] or "?"
            out.append(f"<<@{field_num}>>", style="cyan")
            continue
        if ch == CTRL_FORM:
            out.append("[________]", style="dim")
            i += 1
            continue
        if ch == CTRL_PARA or (ord(ch) < 0x20 and ch != "\t"):
            i += 1  # paragraph marks are handled per line; other controls dropped
            continue
        style = _toggle_style(fmt_state)
        if fmt_state.get(CTRL_SUPER):
            mapped = SUPERSCRIPTS.get(ch)
            ch, style = (mapped, style) if mapped else (ch, style + SUPER_FALLBACK)
        elif fmt_state.get(CTRL_SUB):
            mapped = SUBSCRIPTS.get(ch)
            ch, style = (mapped, style) if mapped else (ch, style + SUB_FALLBACK)
        out.append(ch, style=style or None)
        i += 1
    return out, fmt_state


def _wrap(text: Text, width: int, align: str, console: Console) -> list[Text]:
    """Wrap ``text`` to ``width`` cells and align it (left/center/right/full)."""
    if not text.plain.strip():
        return [Text()]
    justify: Literal["full", "left"] = "full" if align == "full" else "left"
    lines = text.wrap(console, width, justify=justify, overflow="fold")
    out: list[Text] = []
    for line in lines:
        if align != "full":
            line.rstrip()
        pad = max(0, width - line.cell_len)
        if align == "center":
            line = Text(" " * (pad // 2)) + line
        elif align == "right":
            line = Text(" " * pad) + line
        out.append(line)
    return out


def _indent(text: Text, spaces: int) -> Text:
    return Text(" " * spaces) + text if spaces > 0 else text


def render_document(buffer: list[str], fmt: GlobalFormat) -> list[Text]:
    """Render ``buffer`` into preview lines (paginated, with margins)."""
    buffer = expand_paragraph_marks(buffer)
    left = fmt.left_margin
    width = max(fmt.right_margin - left, 10)
    spacing_lines = max(1, fmt.line_spacing // 2)  # half-lines → screen lines
    para_extra = max(0, fmt.para_spacing // 2 - spacing_lines)
    console = Console(width=width + 1, file=io.StringIO(), color_system=None)

    header_text = ""
    footer_text = ""
    rendered: list[Text] = []
    heading_counters: list[int] = []
    fmt_state = {m: False for m in TOGGLE_MARKERS}

    def emit(lines: Iterable[Text]) -> None:
        for line in lines:
            rendered.append(_indent(line, left))
            rendered.extend(Text() for _ in range(spacing_lines - 1))

    for raw_line in buffer:
        if not raw_line:
            rendered.append(Text())
            rendered.extend(Text() for _ in range(para_extra))
            continue
        first = raw_line[0]
        if first == CTRL_HEADER:
            header_text = strip_inline(raw_line[1:])
            continue
        if first == CTRL_FOOTER:
            footer_text = strip_inline(raw_line[1:])
            continue
        if first == CTRL_CHAIN:
            emit([Text(f">>> Chain: {strip_inline(raw_line[1:])}", style="dim")])
            continue
        if first == CTRL_EJECT:
            rendered.append(_PAGE_BREAK)
            continue
        if first == CTRL_HEADING:
            level = raw_line[1] if len(raw_line) > 1 and raw_line[1].isdigit() else "1"
            number = next_heading_number(heading_counters, int(level))
            title = strip_inline(raw_line[2:])
            heading = Text(f"{number} {title}", style="bold")
            emit(_wrap(heading, width, "left", console))
            rendered.extend(Text() for _ in range(1))
            continue

        is_para = raw_line.startswith(CTRL_PARA)
        content = raw_line[1:] if is_para else raw_line
        align = "full" if fmt.justification == 1 else "left"
        if content.startswith(CTRL_CENTER):
            align, content = "center", content[1:]
        elif content.startswith(CTRL_RIGHT):
            align, content = "right", content[1:]

        styled, fmt_state = render_inline(content, fmt_state)
        if is_para:
            styled = _indent(styled, fmt.para_indent)
        emit(_wrap(styled, width, align, console))

    return _paginate(rendered, fmt, header_text, footer_text)


def is_page_rule(line: Text | str) -> bool:
    """True for the rule line drawn between pages."""
    plain = line.plain if isinstance(line, Text) else line
    return PAGE_RULE_CHAR in plain and "Page " in plain


def _paginate(
    lines: list[Text], fmt: GlobalFormat, header_text: str, footer_text: str
) -> list[Text]:
    """Split lines into pages with headers, footers and page rules."""
    page_lines = max(fmt.page_length // 2, 10)  # half-lines → lines
    top_margin = max(fmt.top_margin // 2, 1)
    bottom_margin = max(fmt.bottom_margin // 2, 1)
    body_height = max(page_lines - top_margin - bottom_margin, 3)
    left = fmt.left_margin

    sections: list[list[Text]] = [[]]
    for line in lines:
        if line is _PAGE_BREAK:
            sections.append([])
        else:
            sections[-1].append(line)

    pages: list[list[Text]] = []
    for section in sections:
        if not section:
            pages.append([])
            continue
        for i in range(0, len(section), body_height):
            pages.append(section[i : i + body_height])

    output: list[Text] = []
    for page_idx, body in enumerate(pages):
        pn = fmt.page_number_start + page_idx
        output.extend(Text() for _ in range(top_margin - 1))
        hdr = header_text.replace("@", str(pn))
        output.append(_indent(Text(hdr, style="bold"), left) if hdr else Text())
        output.extend(body)
        output.extend(Text() for _ in range(body_height - len(body)))
        ftr = footer_text.replace("@", str(pn))
        output.append(_indent(Text(ftr, style="dim"), left) if ftr else Text())
        output.extend(Text() for _ in range(bottom_margin - 1))
        if page_idx < len(pages) - 1:
            rule_width = max(fmt.right_margin, 40)
            output.append(
                Text(f"{PAGE_RULE_CHAR * rule_width}  Page {pn}", style="dim")
            )
    return output
