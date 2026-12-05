"""Recognise SlideMD slide decks by file name or content.

Lives in core because the editor needs it (help bar, page-eject key) and
modules may not import each other; Safari Slides re-exports it.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

__all__ = ["is_slide_filename", "looks_like_slide_markdown"]

_SLIDE_SUFFIXES = {
    (".slides", ".md"),
    (".slide", ".md"),
}


def is_slide_filename(filename: str | Path | None) -> bool:
    """Return True when a file path strongly suggests SlideMD content."""

    if not filename:
        return False
    suffixes = tuple(s.lower() for s in PurePosixPath(str(filename)).suffixes)
    if suffixes and suffixes[-1] == ".slidemd":
        return True
    if len(suffixes) >= 2 and tuple(suffixes[-2:]) in _SLIDE_SUFFIXES:
        return True
    return False


def looks_like_slide_markdown(text: str) -> bool:
    """Heuristically detect whether text already looks like a slide deck."""

    normalized = text.replace("\r\n", "\n")
    signals = [
        bool(re.search(r"(?m)^---\s*$", normalized)),
        bool(re.search(r"(?m)^----\s*$", normalized)),
        "::: notes" in normalized.lower(),
        "<!-- fragment -->" in normalized,
        bool(re.search(r"(?m)^layout:\s+\w+", normalized)),
        bool(re.search(r"(?m)^aspect:\s+\d+:\d+", normalized)),
    ]
    return sum(1 for signal in signals if signal) >= 2
