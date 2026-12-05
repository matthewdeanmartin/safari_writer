"""Keyboard lock state that terminals don't report.

Terminals send the characters Caps Lock produces, but never the Caps Lock key
itself, so a TUI can't track it from key events. On Windows the OS can be
asked directly. Elsewhere (Linux, macOS, SSH sessions) there is no reliable
way, and callers should show nothing rather than a guess.
"""

from __future__ import annotations

import os

__all__ = ["caps_lock_on"]

_VK_CAPITAL = 0x14


def caps_lock_on() -> bool | None:
    """True/False for Caps Lock on Windows; None where it can't be known."""
    # os.name rather than sys.platform: mypy narrows sys.platform checks, so on
    # Linux it would call the Windows branch unreachable and fail the build.
    if os.name != "nt":
        return None
    try:
        import ctypes

        windll = getattr(ctypes, "windll")  # noqa: B009 - only exists on Windows
        state = windll.user32.GetKeyState(_VK_CAPITAL)
    except (AttributeError, OSError):
        return None
    return bool(state & 1)
