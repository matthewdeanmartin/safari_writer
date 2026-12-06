"""Sprint 09: the Mastodon timeline (read marker, paging, CW, links, notices)."""

from __future__ import annotations

import asyncio
from typing import Any

from textual.app import App
from textual.widgets import Static

from safari_fed import app as fed_app
from safari_fed import screens
from safari_fed.client import SafariFedClient
from safari_fed.config import load_default_identity
from safari_fed.screens import SafariFedMainScreen
from safari_fed.state import FedPost, SafariFedState, _id_after, build_demo_state


def _account(acct: str) -> dict[str, str]:
    return {"display_name": acct.title(), "username": acct, "acct": acct}


def _status(
    status_id: str, content: str = "<p>hello</p>", **extra: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": status_id,
        "content": content,
        "created_at": "2026-12-01T10:00:00+00:00",
        "account": _account("alice"),
        "tags": [],
        "reblogs_count": 0,
        "favourites_count": 0,
        "replies_count": 0,
        "visibility": "public",
        "media_attachments": [],
        "spoiler_text": "",
        "url": f"https://example.social/@alice/{status_id}",
    }
    row.update(extra)
    return row


class FakeMastodon:
    """Just enough of Mastodon.py for the timeline code paths."""

    home: list[dict[str, Any]] = []
    older: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    marker: str | None = "200"
    markers_fail = False

    def __init__(self, **kwargs: Any) -> None:
        self.calls: list[tuple[str, Any]] = []

    def account_verify_credentials(self) -> dict[str, str]:
        return {"acct": "me@example.social"}

    def timeline_home(
        self, limit: int, max_id: str | None = None
    ) -> list[dict[str, Any]]:
        self.calls.append(("timeline_home", max_id))
        return list(self.older if max_id else self.home)

    def bookmarks(self, limit: int) -> list[dict[str, Any]]:
        return []

    def notifications(self, limit: int) -> list[dict[str, Any]]:
        return list(self.notes)

    def markers_get(self, timelines: list[str]) -> dict[str, Any]:
        if self.markers_fail:
            raise RuntimeError("markers not supported")
        return {"home": {"last_read_id": self.marker}} if self.marker else {}

    def markers_set(self, timelines: list[str], last_read_ids: list[str]) -> None:
        self.calls.append(("markers_set", last_read_ids[0]))

    def status_favourite(self, post_id: str) -> None:
        self.calls.append(("favourite", post_id))

    def status_unfavourite(self, post_id: str) -> None:
        self.calls.append(("unfavourite", post_id))

    def status_reblog(self, post_id: str) -> None:
        self.calls.append(("reblog", post_id))

    def status_unreblog(self, post_id: str) -> None:
        self.calls.append(("unreblog", post_id))


def _client(**overrides: Any) -> tuple[SafariFedClient, FakeMastodon]:
    attrs = {
        "home": [],
        "older": [],
        "notes": [],
        "marker": "200",
        "markers_fail": False,
    }
    attrs.update(overrides)
    fake_type = type("Fake", (FakeMastodon,), attrs)
    identity = load_default_identity(
        {
            "MASTODON_ID_MAIN_BASE_URL": "https://example.social",
            "MASTODON_ID_MAIN_ACCESS_TOKEN": "token",
        }
    )
    assert identity is not None
    client = SafariFedClient(identity=identity, mastodon_factory=fake_type)
    return client, client.client  # type: ignore[return-value]


def _synced_state(**overrides: Any) -> tuple[SafariFedState, FakeMastodon]:
    client, fake = _client(**overrides)
    state = build_demo_state()
    state.posts = []
    state.client = client
    state.sync_from_api()
    return state, fake


# --- client: converting statuses ---------------------------------------------


def test_status_conversion_keeps_links_media_poll_cw_and_flags() -> None:
    client, _fake = _client()
    row = _status(
        "300",
        content=(
            '<p>Read <a href="https://example.org/a?x=1&amp;y=2">this</a> '
            '<a href="https://example.social/@bob" class="mention">@bob</a> '
            '<a href="https://example.social/tags/retro">#retro</a></p>'
        ),
        spoiler_text="spoilers",
        favourited=True,
        reblogged=False,
        bookmarked=True,
        media_attachments=[
            {"type": "image", "description": "a cat", "url": "https://cdn/cat.png"},
            {"type": "video", "description": "", "url": "https://cdn/v.mp4"},
        ],
        poll={
            "expired": True,
            "options": [
                {"title": "Yes", "votes_count": 3},
                {"title": "No", "votes_count": 1},
            ],
        },
    )
    post = client._status_to_post(row)

    assert post.links == ("https://example.org/a?x=1&y=2",)
    assert post.media == ("image: a cat", "video: no description")
    assert post.media_urls == ("https://cdn/cat.png", "https://cdn/v.mp4")
    assert post.references[0] == (
        "https://example.org/a?x=1&y=2",
        "https://example.org/a?x=1&y=2",
    )
    assert post.references[1] == ("image: a cat", "https://cdn/cat.png")
    assert post.poll_lines[0] == "Poll (closed): 4 votes"
    assert "75%" in post.poll_lines[1]
    assert post.cw_text == "spoilers"
    assert not any("spoilers" in line for line in post.content_lines)
    assert post.favourited and post.bookmarked and not post.boosted
    assert post.url == "https://example.social/@alice/300"


def test_boost_keeps_original_body_and_records_booster() -> None:
    client, _fake = _client()
    row = _status("301", content="<p>outer</p>", account=_account("carol"))
    row["reblog"] = _status("150", content="<p>the original</p>")
    post = client._status_to_post(row)
    assert post.boosted_by == "@carol"
    assert post.content_lines == ["the original"]


def test_notifications_split_into_mentions_and_grouped_notices() -> None:
    target = _status("120", content="<p>my post</p>")
    notes = [
        {"type": "mention", "account": _account("bob"), "status": _status("130")},
        {"type": "favourite", "account": _account("dan"), "status": target},
        {"type": "favourite", "account": _account("eve"), "status": target},
        {"type": "follow", "account": _account("fay"), "status": None},
    ]
    state, _fake = _synced_state(home=[_status("201")], notes=notes)

    state.set_folder("Notices")
    notices = state.visible_posts()
    assert [post.notice for post in notices] == [
        "★ favourited by @dan, @eve",
        "+ new follower @fay",
    ]
    assert notices[0].post_id == "notice-favourite-120"
    state.set_folder("Mentions")
    assert [post.post_id for post in state.visible_posts()] == ["130"]
    state.set_folder("Home")
    assert all(not post.notice for post in state.visible_posts())


def test_marker_lookup_is_tolerant() -> None:
    client, _fake = _client(markers_fail=True)
    assert client.get_home_marker() == ""
    client, _fake = _client(marker=None)
    assert client.get_home_marker() == ""
    client, _fake = _client(marker="555")
    assert client.get_home_marker() == "555"


# --- state: read marker, paging, toggles --------------------------------------


def test_id_after_compares_numerically() -> None:
    assert _id_after("1000", "999")
    assert not _id_after("999", "1000")
    assert _id_after("5", "")


def test_sync_marks_posts_past_the_marker_unread() -> None:
    home = [_status("202"), _status("201"), _status("200"), _status("199")]
    state, _fake = _synced_state(home=home, marker="200")

    assert state.home_marker == "200"
    assert [post.unread for post in state.visible_posts()] == [True, True, False, False]
    assert state.folder_unread("Home") == 2
    assert state.first_read_index() == 2


def test_reading_moves_the_marker_forward_only_and_pushes_once() -> None:
    home = [_status("202"), _status("201"), _status("200")]
    state, fake = _synced_state(home=home, marker="200")
    state.selected_index = 2

    state.move_selection(-1)  # onto 201
    assert state.home_marker == "201"
    assert state.marker_dirty
    state.move_selection(1)  # back onto 200: older, marker stays
    assert state.home_marker == "201"

    assert state.push_marker() == ""
    assert ("markers_set", "201") in fake.calls
    fake.calls.clear()
    assert state.push_marker() == ""
    assert not fake.calls  # nothing moved, nothing sent


def test_load_older_appends_after_the_oldest_home_post() -> None:
    state, fake = _synced_state(
        home=[_status("202"), _status("201")],
        older=[_status("201"), _status("150"), _status("149")],
        marker="300",
    )
    message = state.load_older()

    assert message == "Loaded 2 older posts"
    assert ("timeline_home", "201") in fake.calls
    assert [post.post_id for post in state.visible_posts()] == [
        "202",
        "201",
        "150",
        "149",
    ]
    assert not state.posts[-1].unread


def test_favourite_and_boost_toggle() -> None:
    state, fake = _synced_state(home=[_status("202")])
    post = state.visible_posts()[0]

    state.favourite_current()
    state.favourite_current()
    state.boost_current()
    state.boost_current()

    assert [call for call in fake.calls if call[0] != "timeline_home"] == [
        ("favourite", "202"),
        ("unfavourite", "202"),
        ("reblog", "202"),
        ("unreblog", "202"),
    ]
    assert not post.favourited and not post.boosted


def test_cache_round_trip_keeps_new_fields_and_ignores_unknown_keys() -> None:
    post = FedPost(
        post_id="9",
        author="A",
        handle="@a",
        posted_at="",
        age="",
        content_lines=["x"],
        preview_text="x",
        thread_title="x",
        thread_lines=("t",),
        links=("https://l",),
        media=("image: m",),
        media_urls=("https://m",),
        poll_lines=("Poll: 0 votes",),
        cw_text="cw",
        boosted_by="@b",
    )
    data = fed_app._posts_to_cache([post])
    data[0]["from_the_future"] = True
    del data[0]["notice"]  # an older cache without the field

    (restored,) = fed_app._posts_from_cache(data)
    assert restored.links == ("https://l",)
    assert restored.thread_lines == ("t",)
    assert restored.cw_text == "cw" and restored.boosted_by == "@b"
    assert restored.notice == ""


# --- screen -------------------------------------------------------------------


class _Host(App[None]):
    def __init__(self, state: SafariFedState) -> None:
        super().__init__()
        self.state = state

    def on_mount(self) -> None:
        self.push_screen(SafariFedMainScreen(self.state))


def _text(app: App[None], widget_id: str) -> str:
    return str(app.screen.query_one(widget_id, Static).content)


def test_screen_cw_links_browser_and_divider(monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(
        screens.webbrowser, "open", lambda url: opened.append(url) or True
    )
    home = [
        _status(
            "202",
            content=(
                '<p>secret <a href="https://one.example/">one</a> '
                '<a href="https://two.example/">two</a></p>'
            ),
            spoiler_text="food",
        ),
        _status("201"),
        _status("200"),
    ]
    state, _fake = _synced_state(home=home, marker="201")

    async def run() -> None:
        app = _Host(state)
        async with app.run_test() as pilot:
            await pilot.pause()
            assert "last read" in _text(app, "#fed-index")
            assert "1 new" in _text(app, "#fed-folders")

            await pilot.press("enter")
            detail = _text(app, "#fed-detail")
            assert "CW: food" in detail
            assert "secret" not in detail
            await pilot.press("v")
            detail = _text(app, "#fed-detail")
            assert "secret" in detail
            assert "[1] https://one.example/" in detail

            await pilot.press("l", "2")
            await pilot.press("p")
            assert opened == [
                "https://two.example/",
                "https://example.social/@alice/202",
            ]

    asyncio.run(run())


def test_screen_loads_older_posts_at_the_bottom() -> None:
    state, fake = _synced_state(
        home=[_status("202"), _status("201")],
        older=[_status("150")],
        marker="300",
    )

    async def run() -> None:
        app = _Host(state)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("j")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert ("timeline_home", "201") in fake.calls
            assert "Loaded 1 older posts" in _text(app, "#fed-status")

    asyncio.run(run())
