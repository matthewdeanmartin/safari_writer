"""Standalone Safari File app (``safari-base file [TABLE]``)."""

from __future__ import annotations

import os
from pathlib import Path

from textual.app import App

from safari_base.file.screens import FileListScreen
from safari_core.themes import DEFAULT_THEME, THEMES, load_settings

__all__ = ["SafariFileApp"]


class SafariFileApp(App[None]):
    """Safari File on its own; leaving the list quits."""

    TITLE = "Safari File"

    def __init__(self, path: Path | None = None) -> None:
        super().__init__()
        self._path = path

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
        self.push_screen(FileListScreen(self._path), callback=lambda _: self.exit())
