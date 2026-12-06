"""Standalone Textual app for Safari Fed."""

from __future__ import annotations

import dataclasses
import json
import os
import tempfile
from pathlib import Path

from textual.app import App

from safari_fed.client import SafariFedClient, load_clients_from_env
from safari_fed.screens import SafariFedMainScreen
from safari_fed.services import config_dir as _feed_config_dir
from safari_fed.state import (
    FedPost,
    SafariFedExitRequest,
    SafariFedState,
    build_demo_state,
)

__all__ = ["SafariFedApp", "fed_config_dir"]


def fed_config_dir() -> Path:
    """Return the Safari Fed config directory, creating it if needed."""

    return _feed_config_dir()


def _fed_cache_path() -> Path:
    return fed_config_dir() / "fed_cache.json"


def _load_fed_cache() -> dict:
    path = _fed_cache_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except OSError, json.JSONDecodeError:
        return {}


def _save_fed_cache(data: dict) -> None:
    _fed_cache_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def _posts_to_cache(posts: list[FedPost]) -> list[dict]:
    """Serialize posts to JSON-safe dicts (every FedPost field, tuples as lists)."""

    result = []
    for post in posts:
        item: dict = {}
        for f in dataclasses.fields(post):
            value = getattr(post, f.name)
            item[f.name] = list(value) if isinstance(value, tuple) else value
        result.append(item)
    return result


def _posts_from_cache(data: list) -> list[FedPost]:
    """Deserialize cached posts; unknown keys are ignored, missing ones take defaults."""

    names = {f.name: f for f in dataclasses.fields(FedPost)}
    tuple_fields = {
        name for name, f in names.items() if str(f.type).startswith("tuple")
    }
    posts = []
    for item in data:
        if not isinstance(item, dict):
            continue
        values = {k: v for k, v in item.items() if k in names}
        for name in tuple_fields & values.keys():
            values[name] = tuple(values[name] or ())
        try:
            posts.append(FedPost(**values))
        except TypeError, ValueError:
            continue  # an entry from an incompatible version: skip it
    return posts


class SafariFedApp(App[SafariFedExitRequest | None]):
    """Retro-fediverse shell with calm queue-oriented reading."""

    TITLE = "Safari Fed"
    CSS = ""

    def __init__(
        self,
        start_folder: str = "Home",
        client: SafariFedClient | None = None,
        clients: dict[str, SafariFedClient] | None = None,
        start_account: str | None = None,
    ) -> None:
        super().__init__()
        self.state = build_fed_state(
            start_folder=start_folder,
            client=client,
            clients=clients,
            start_account=start_account,
        )

    def on_mount(self) -> None:
        if os.environ.get("SAFARI_HEADLESS") == "1":
            self.exit()

        from safari_core.themes import DEFAULT_THEME, THEMES, load_settings

        for theme in THEMES.values():
            self.register_theme(theme)
        settings = load_settings()
        saved_theme = settings.get("theme", DEFAULT_THEME)
        if saved_theme not in THEMES:
            saved_theme = DEFAULT_THEME
        self.theme = saved_theme

        self.push_screen(SafariFedMainScreen(self.state))

    def quit_fed(self) -> None:
        """Exit the standalone app."""

        self.exit()

    def open_in_writer_from_text(self, title: str, text: str) -> None:
        """Persist exported text and request a Safari Writer handoff."""

        slug = "".join(
            character.lower() if character.isalnum() else "-"
            for character in title.strip()
        ).strip("-")
        slug = "-".join(part for part in slug.split("-") if part) or "post"
        fd, raw_path = tempfile.mkstemp(
            prefix="safari-fed-",
            suffix=f"-{slug}.txt",
        )
        path = Path(raw_path)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        self.exit(SafariFedExitRequest(action="open-in-writer", document_path=path))


def persist_fed_state(state: SafariFedState) -> None:
    """Save the current account selection and per-account post caches to disk."""
    cache = _load_fed_cache()
    cache["active_account_id"] = state.active_account_id
    # Save posts for each account session
    posts_by_account: dict[str, list[dict]] = {}
    for account_id, session in state.sessions.items():
        posts_by_account[account_id] = _posts_to_cache(session.posts)
    cache["posts_by_account"] = posts_by_account
    _save_fed_cache(cache)


def build_fed_state(
    start_folder: str = "Home",
    client: SafariFedClient | None = None,
    clients: dict[str, SafariFedClient] | None = None,
    start_account: str | None = None,
) -> SafariFedState:
    """Create a Safari Fed state object with optional live API client."""
    configured_clients: dict[str, SafariFedClient | None]
    # start_account=None means "use cache / env default"; explicit value overrides cache
    caller_specified_account = start_account
    active_account = start_account
    use_demo_state = False
    if clients is not None:
        if clients:
            configured_clients = {
                name: configured_client for name, configured_client in clients.items()
            }
        else:
            configured_clients = {"DEMO": None}
            active_account = "DEMO"
            use_demo_state = True
    elif client is not None:
        configured_clients = {"MAIN": client}
        active_account = active_account or "MAIN"
    else:
        loaded_clients, default_account = load_clients_from_env()
        if loaded_clients:
            configured_clients = {
                name: loaded_client for name, loaded_client in loaded_clients.items()
            }
            # Only use env default if caller didn't specify an account
            if active_account is None:
                active_account = default_account
        else:
            configured_clients = {"DEMO": None}
            active_account = "DEMO"
            use_demo_state = True

    # Load cache — restore last-selected account unless caller specified one explicitly
    cache = _load_fed_cache()
    if not use_demo_state and caller_specified_account is None:
        cached_account = cache.get("active_account_id")
        if cached_account and cached_account in configured_clients:
            active_account = cached_account

    state = (
        build_demo_state(start_folder=start_folder)
        if use_demo_state
        else SafariFedState(current_folder=start_folder)
    )
    state.configure_accounts(configured_clients, active_account_id=active_account)

    # Restore per-account cached posts (real accounts only, not demo)
    if not use_demo_state:
        posts_by_account = cache.get("posts_by_account", {})
        for account_id, session in state.sessions.items():
            if account_id in posts_by_account:
                cached_posts = _posts_from_cache(posts_by_account[account_id])
                if cached_posts:
                    session.posts = cached_posts
        # Sync active session state (posts may have been restored)
        state._restore_active_session()

    return state
