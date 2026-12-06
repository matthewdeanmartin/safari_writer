"""Where Safari Fed finds Mastodon credentials."""

from __future__ import annotations

import os
from pathlib import Path

from safari_fed import config


def test_credentials_in_home_safari_env_are_found(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / "home" / ".safari" / ".env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text(
        "MASTODON_ID_MAIN_BASE_URL=https://example.social\n"
        "MASTODON_ID_MAIN_ACCESS_TOKEN=secret-token\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "SAFARI_ENV_PATH", env_file)
    # Isolate the process environment: load_dotenv writes into os.environ.
    monkeypatch.setattr(
        os,
        "environ",
        {k: v for k, v in os.environ.items() if not k.startswith("MASTODON_")},
    )
    empty = tmp_path / "elsewhere"
    empty.mkdir()
    monkeypatch.chdir(empty)  # no .env here, and never the developer's real one

    identities = config.load_mastodon_identities()

    assert "MAIN" in identities
    assert identities["MAIN"].base_url == "https://example.social"
    assert identities["MAIN"].access_token == "secret-token"


def test_feed_read_state_save_failure_is_reported(tmp_path: Path, monkeypatch) -> None:
    from safari_fed import screens
    from safari_fed.feed_state import SafariFeedState

    def disk_full(_payload: dict) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(screens, "save_feed_preferences", disk_full)
    monkeypatch.setattr(screens, "load_feed_preferences", dict)
    state = SafariFeedState(config_dir=tmp_path)
    screens._save_item_state(state)
    assert state.status_message == "Could not save read state: disk full"
