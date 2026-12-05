"""Standalone Safari Base app (``safari-base``): the dBase III Plus-style admin screen."""

from __future__ import annotations

import os
from pathlib import Path

from textual.app import App

from safari_base.admin.screen import BaseAdminScreen
from safari_core.themes import DEFAULT_THEME, THEMES, load_settings

__all__ = ["SafariBaseApp"]


class SafariBaseApp(App[None]):
    """Safari Base on its own; QUIT on the command line exits."""

    TITLE = "Safari Base"

    def __init__(self, work_dir: Path | None = None, use: str | None = None) -> None:
        super().__init__()
        self._work_dir = work_dir
        self._use = use

    def on_mount(self) -> None:
        if os.environ.get("SAFARI_HEADLESS") == "1":
            self.exit()
            return
        for theme in THEMES.values():
            self.register_theme(theme)
        try:
            self.theme = load_settings().get("theme", DEFAULT_THEME)
        except Exception:
            self.theme = DEFAULT_THEME
        self.push_screen(
            BaseAdminScreen(self._work_dir, self._use), callback=lambda _: self.exit()
        )
