"""Shared typing helpers for Safari Writer."""

from __future__ import annotations

from typing import Protocol

__all__ = [
    "SpellChecker",
    "WordMatch",
]


type WordMatch = tuple[int, int, str]


class SpellChecker(Protocol):
    """Protocol for spell-check engines used by the proofing helpers."""

    def check(self, word: str) -> bool: ...

    def suggest(self, word: str) -> list[str]: ...
