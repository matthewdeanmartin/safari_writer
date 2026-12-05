"""Inline formatting codes stored in Safari Writer document buffers.

Each code is a single control character in the buffer. The editor shows it
as a visible glyph ("what you see is what you mean"); print and export
interpret it. On disk, ``.sfw`` files store each code as a backslash tag
(see ``safari_writer.format_codec``).
"""

from __future__ import annotations

__all__ = [
    "CTRL_BOLD",
    "CTRL_CENTER",
    "CTRL_CHAIN",
    "CTRL_EJECT",
    "CTRL_ELONGATE",
    "CTRL_FOOTER",
    "CTRL_FORM",
    "CTRL_GLYPHS",
    "CTRL_HEADER",
    "CTRL_HEADING",
    "CTRL_MERGE",
    "CTRL_PARA",
    "CTRL_RIGHT",
    "CTRL_SUB",
    "CTRL_SUPER",
    "CTRL_UNDERLINE",
    "TOGGLE_MARKERS",
]

CTRL_BOLD = "\x01"  # bold toggle marker
CTRL_UNDERLINE = "\x02"  # underline toggle
CTRL_CENTER = "\x03"  # center line
CTRL_RIGHT = "\x04"  # flush right
CTRL_ELONGATE = "\x05"  # elongated (double-width) toggle
CTRL_SUPER = "\x06"  # superscript
CTRL_SUB = "\x07"  # subscript
CTRL_PARA = "\x10"  # paragraph mark (non-printing indent)
CTRL_MERGE = "\x11"  # mail merge @ marker
CTRL_HEADER = "\x12"  # header line marker
CTRL_FOOTER = "\x13"  # footer line marker
CTRL_HEADING = "\x14"  # section heading marker (followed by level digit 1-9)
CTRL_EJECT = "\x15"  # hard page break / page eject
CTRL_CHAIN = "\x16"  # chain print file (followed by filename)
CTRL_FORM = "\x17"  # form printing blank

# Human-readable glyphs for control chars (shown in editor, not printed).
# Some glyphs are two cells wide; layout measures them, never assume 1.
CTRL_GLYPHS: dict[str, str] = {
    CTRL_BOLD: "←",
    CTRL_UNDERLINE: "▄",
    CTRL_CENTER: "↔",
    CTRL_RIGHT: "→→",
    CTRL_ELONGATE: "E",
    CTRL_SUPER: "↑",
    CTRL_SUB: "↓",
    CTRL_PARA: "¶",
    CTRL_MERGE: "@",
    CTRL_HEADER: "H:",
    CTRL_FOOTER: "F:",
    CTRL_HEADING: "H",  # followed by level digit in buffer
    CTRL_EJECT: "↡",
    CTRL_CHAIN: "»",
    CTRL_FORM: "_",
}

# These markers toggle a rendering state: text after them is styled differently.
TOGGLE_MARKERS: frozenset[str] = frozenset(
    {CTRL_BOLD, CTRL_UNDERLINE, CTRL_ELONGATE, CTRL_SUPER, CTRL_SUB}
)
