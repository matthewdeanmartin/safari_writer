"""Basic Mastodon API support for Safari Fed."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from typing import Any, cast

from mastodon import Mastodon

from safari_fed.config import (
    MastodonIdentity,
    load_default_identity,
    load_mastodon_identities,
)
from safari_fed.state import FedPost

__all__ = [
    "FedSyncResult",
    "SafariFedClient",
    "load_client_from_env",
    "load_clients_from_env",
]

_TAG_RE = re.compile(r"<[^>]+>")
_BREAK_RE = re.compile(r"<br\s*/?>|</p>|</div>|</li>", re.IGNORECASE)
_LINE_RE = re.compile(r"\r\n?|\n")
_ANCHOR_RE = re.compile(
    r'<a\s[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)

# Notification kinds shown in the Notices folder (mentions have their own folder).
_NOTICE_LABELS = {
    "favourite": "★ favourited by",
    "reblog": "↻ boosted by",
    "follow": "+ new follower",
    "follow_request": "? follow request from",
    "poll": "poll ended",
    "update": "edited by",
    "status": "new post by",
}


@dataclass(frozen=True)
class FedSyncResult:
    """Normalized feed snapshot returned from Mastodon."""

    posts: list[FedPost]
    account_label: str
    last_sync_label: str
    status_message: str
    home_marker: str = ""  # the server's "last read" home post id, if known


class SafariFedClient:
    """Thin wrapper around mastodon-py for Safari Fed."""

    def __init__(
        self,
        identity: MastodonIdentity,
        mastodon_factory: Callable[..., Mastodon] = Mastodon,
    ) -> None:
        self.identity = identity
        self.client = mastodon_factory(
            client_id=identity.client_id,
            client_secret=identity.client_secret,
            access_token=identity.access_token,
            api_base_url=identity.base_url,
        )

    def fetch_sync_result(self, limit: int = 40) -> FedSyncResult:
        """Fetch the home timeline (newest first), bookmarks, mentions and notices."""

        account = self._as_mapping(self.client.account_verify_credentials())
        account_label = self._account_label(account)
        home_posts = self.fetch_home(limit=limit)
        bookmark_rows = self._as_list(self.client.bookmarks(limit=limit))
        notification_rows = self._as_list(self.client.notifications(limit=limit))

        posts_by_id: dict[str, FedPost] = {}
        ordered_ids: list[str] = []
        for post in home_posts:
            ordered_ids.append(self._merge_post(posts_by_id, post))
        for row in bookmark_rows:
            post = self._status_to_post(row, bookmarked=True)
            ordered_ids.append(self._merge_post(posts_by_id, post))

        mentions, notices = self._notification_posts(notification_rows)
        for post in mentions:
            ordered_ids.append(self._merge_post(posts_by_id, post))

        seen: set[str] = set()
        ordered_posts: list[FedPost] = []
        for post_id in ordered_ids:
            if post_id in seen:
                continue
            seen.add(post_id)
            ordered_posts.append(posts_by_id[post_id])
        ordered_posts += notices

        summary = (
            f"Synced {len(home_posts)} home, {len(mentions)} mentions, "
            f"{len(bookmark_rows)} bookmarks, {len(notices)} notices"
        )
        return FedSyncResult(
            posts=ordered_posts,
            account_label=account_label,
            last_sync_label=f"Last sync: {self.identity.label}",
            status_message=summary,
            home_marker=self.get_home_marker(),
        )

    def fetch_home(self, limit: int = 40, max_id: str | None = None) -> list[FedPost]:
        """One page of the home timeline, newest first (older than ``max_id`` if given)."""

        # Only send max_id when paging: the first page is a plain request.
        page = (
            self.client.timeline_home(limit=limit, max_id=max_id)
            if max_id
            else self.client.timeline_home(limit=limit)
        )
        rows = self._as_list(page)
        return [self._status_to_post(row) for row in rows]

    def get_home_marker(self) -> str:
        """The server's shared "last read" home post id ("" if unknown or unsupported)."""

        try:
            markers = self._as_mapping(self.client.markers_get(["home"]))
        except Exception:  # noqa: BLE001 - optional server feature; missing is fine
            return ""
        home = self._as_mapping(markers.get("home", {}))
        return str(home.get("last_read_id") or "")

    def set_home_marker(self, post_id: str) -> None:
        """Move the shared "last read" home marker (other clients see it too)."""

        self.client.markers_set(["home"], [post_id])

    def _notification_posts(
        self, rows: list[object]
    ) -> tuple[list[FedPost], list[FedPost]]:
        """Split notifications into mention posts and grouped notice items."""

        mentions: list[FedPost] = []
        groups: dict[tuple[str, str], list[str]] = {}
        statuses: dict[str, Mapping[str, Any]] = {}
        order: list[tuple[str, str]] = []
        for row in rows:
            note = self._as_mapping(row)
            kind = str(note.get("type", ""))
            status = note.get("status")
            who = "@" + str(
                self._as_mapping(note.get("account", {})).get("acct") or "someone"
            )
            if kind == "mention" and status is not None:
                mentions.append(self._status_to_post(status, mention=True))
                continue
            status_id = str(self._as_mapping(status).get("id", "")) if status else ""
            key = (kind, status_id)
            if key not in groups:
                groups[key] = []
                order.append(key)
                if status:
                    statuses[status_id] = self._as_mapping(status)
            groups[key].append(who)

        notices: list[FedPost] = []
        for kind, status_id in order:
            people = groups[(kind, status_id)]
            shown = ", ".join(people[:3]) + (
                f" (+{len(people) - 3})" if len(people) > 3 else ""
            )
            label = _NOTICE_LABELS.get(kind, kind.replace("_", " "))
            text = f"{label} {shown}" if kind != "poll" else label
            if status_id:
                post = self._status_to_post(statuses[status_id])
                post.post_id = f"notice-{kind}-{status_id}"
                post.content_lines = [text, "", *post.content_lines]
            else:
                post = FedPost(
                    post_id=f"notice-{kind}-{people[0]}",
                    author=text,
                    handle=people[0],
                    posted_at="",
                    age="",
                    content_lines=[text],
                    preview_text=text,
                    thread_title=text,
                    thread_lines=(),
                )
            post.notice = text
            post.preview_text = text
            notices.append(post)
        return mentions, notices

    def send_post(
        self,
        text: str,
        visibility: str = "public",
        reply_to_id: str | None = None,
        spoiler_text: str | None = None,
    ) -> FedPost:
        """Post a status and normalize the returned row."""

        result = self.client.status_post(
            status=text,
            visibility=visibility.lower(),
            in_reply_to_id=reply_to_id,
            spoiler_text=spoiler_text or None,
        )
        post = self._status_to_post(result)
        post.sent = True
        post.unread = False
        return post

    def favourite(self, post_id: str) -> None:
        """Favourite a status."""

        self.client.status_favourite(post_id)

    def unfavourite(self, post_id: str) -> None:
        """Remove a favourite."""

        self.client.status_unfavourite(post_id)

    def reblog(self, post_id: str) -> None:
        """Boost a status."""

        self.client.status_reblog(post_id)

    def unreblog(self, post_id: str) -> None:
        """Undo a boost."""

        self.client.status_unreblog(post_id)

    def bookmark(self, post_id: str) -> None:
        """Bookmark a status."""

        self.client.status_bookmark(post_id)

    def unbookmark(self, post_id: str) -> None:
        """Remove a bookmark from a status."""

        self.client.status_unbookmark(post_id)

    def _merge_post(self, posts_by_id: dict[str, FedPost], post: FedPost) -> str:
        post_id = post.post_id
        if post_id not in posts_by_id:
            posts_by_id[post_id] = post
            return post_id
        existing = posts_by_id[post_id]
        existing.bookmarked = existing.bookmarked or post.bookmarked
        existing.mention = existing.mention or post.mention
        existing.unread = existing.unread or post.unread
        if post.flags:
            merged_flags = tuple(dict.fromkeys(existing.flags + post.flags))
            existing.flags = merged_flags
        return post_id

    def _status_to_post(
        self,
        row: object,
        *,
        mention: bool = False,
        bookmarked: bool = False,
    ) -> FedPost:
        outer = self._as_mapping(row)
        boosted_by = ""
        if outer.get("reblog"):
            booster = self._as_mapping(outer.get("account", {}))
            boosted_by = "@" + str(booster.get("acct") or booster.get("username") or "")
        data = self._status_payload(row)
        post_id = str(data.get("id", ""))
        account = self._as_mapping(data.get("account", {}))
        display_name = str(account.get("display_name") or account.get("username") or "")
        acct = str(account.get("acct") or account.get("username") or "unknown")
        handle = f"@{acct}" if not acct.startswith("@") else acct
        text_lines = self._status_lines(data)
        preview = next((line for line in text_lines if line.strip()), "(media only)")
        tags = tuple(
            f"#{self._as_mapping(tag).get('name')}"
            for tag in self._as_list(data.get("tags", []))
        )
        attachments = tuple(self._attachment_lines(data))
        visibility = str(data.get("visibility", "public")).capitalize()
        cw_text = str(data.get("spoiler_text") or "").strip()
        cw = cw_text or "none"
        created_at = data.get("created_at")
        links = tuple(self._links(data))
        media, media_urls = self._media(data)
        bookmarked = bookmarked or bool(data.get("bookmarked"))
        flags = []
        if mention:
            flags.append("mention")
        if bookmarked:
            flags.append("bookmark")
        if visibility.lower() in {"direct", "private"}:
            flags.append("private")
        return FedPost(
            post_id=post_id,
            author=display_name or handle,
            handle=handle,
            posted_at=self._format_posted_at(created_at),
            age=self._format_age(created_at),
            content_lines=text_lines,
            preview_text=preview,
            thread_title=preview,
            thread_lines=(
                f"> {handle}",
                f"  {preview}",
            ),
            boosts=int(data.get("reblogs_count") or 0),
            favourites=int(data.get("favourites_count") or 0),
            replies=int(data.get("replies_count") or 0),
            tags=tags,
            flags=tuple(flags),
            attachments=attachments,
            visibility=visibility,
            cw=cw,
            unread=True,
            bookmarked=bookmarked,
            mention=mention,
            direct=visibility.lower() in {"direct", "private"},
            favourited=bool(data.get("favourited")),
            boosted=bool(data.get("reblogged")),
            boosted_by=boosted_by,
            cw_text=cw_text,
            links=links,
            media=media,
            media_urls=media_urls,
            poll_lines=tuple(self._poll_lines(data)),
            url=str(data.get("url") or data.get("uri") or ""),
        )

    def _links(self, status: Mapping[str, Any]) -> list[str]:
        """Web links in the post body (not @mentions or #hashtags), in order."""

        found: list[str] = []
        for href, label in _ANCHOR_RE.findall(str(status.get("content") or "")):
            text = _TAG_RE.sub("", label).strip()
            if text.startswith(("@", "#")) or href in found:
                continue
            found.append(unescape(href))
        return found

    def _media(
        self, status: Mapping[str, Any]
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        labels: list[str] = []
        urls: list[str] = []
        for attachment in self._as_list(status.get("media_attachments", [])):
            item = self._as_mapping(attachment)
            kind = str(item.get("type", "media")).lower()
            description = str(item.get("description") or "").strip() or "no description"
            labels.append(f"{kind}: {description}")
            urls.append(str(item.get("url") or item.get("remote_url") or ""))
        return tuple(labels), tuple(urls)

    def _poll_lines(self, status: Mapping[str, Any]) -> list[str]:
        poll = self._as_mapping(status.get("poll") or {})
        if not poll:
            return []
        options = [self._as_mapping(o) for o in self._as_list(poll.get("options", []))]
        total = sum(int(o.get("votes_count") or 0) for o in options) or 0
        lines = [
            "Poll" + (" (closed)" if poll.get("expired") else "") + f": {total} votes"
        ]
        for option in options:
            votes = int(option.get("votes_count") or 0)
            share = f"{round(100 * votes / total)}%" if total else "0%"
            lines.append(f"  {share:>4}  {option.get('title', '')}")
        return lines

    def _status_payload(self, row: object) -> Mapping[str, Any]:
        data = self._as_mapping(row)
        if data.get("reblog"):
            nested = self._as_mapping(data["reblog"])
            return nested
        return data

    def _attachment_lines(self, status: Mapping[str, Any]) -> list[str]:
        rendered: list[str] = []
        for attachment in self._as_list(status.get("media_attachments", [])):
            media = self._as_mapping(attachment)
            kind = str(media.get("type", "media")).upper()
            description = str(
                media.get("description") or media.get("text_url") or ""
            ).strip()
            label = f"[{kind}]"
            rendered.append(f"{label} {description}".strip())
        return rendered

    def _status_lines(self, status: Mapping[str, Any]) -> list[str]:
        text = self._plain_text(status.get("content", ""))
        lines = [line.rstrip() for line in _LINE_RE.split(text)]
        cleaned = [line for line in lines if line.strip()]
        return cleaned or ["(no text body)"]

    def _plain_text(self, value: object) -> str:
        text = str(value or "")
        text = _BREAK_RE.sub("\n", text)
        text = _TAG_RE.sub("", text)
        return unescape(text).strip()

    def _account_label(self, account: Mapping[str, Any]) -> str:
        acct = str(account.get("acct") or account.get("username") or self.identity.name)
        return f"@{acct}" if not acct.startswith("@") else acct

    def _format_posted_at(self, value: object) -> str:
        from safari_core.locale_info import format_datetime

        parsed = self._parse_datetime(value)
        if parsed is None:
            return "unknown"
        return format_datetime(parsed.astimezone(UTC), style="short") + " UTC"

    def _format_age(self, value: object) -> str:
        parsed = self._parse_datetime(value)
        if parsed is None:
            return "now"
        seconds = max(0, int((datetime.now(UTC) - parsed).total_seconds()))
        if seconds < 60:
            return f"{seconds}s"
        if seconds < 3600:
            return f"{seconds // 60}m"
        if seconds < 86400:
            return f"{seconds // 3600}h"
        return f"{seconds // 86400}d"

    def _parse_datetime(self, value: object) -> datetime | None:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=UTC)
            return value.astimezone(UTC)
        if not value:
            return None
        text = str(value).replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    def _as_list(self, value: object) -> list[object]:
        if value is None:
            return []
        if isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
            return list(cast(Iterable[object], value))
        raise ValueError(
            f"Expected iterable Mastodon row collection, got {type(value)!r}"
        )

    def _as_mapping(self, value: object) -> Mapping[str, Any]:
        if isinstance(value, Mapping):
            return value
        if hasattr(value, "items"):
            return dict(cast(Any, value).items())
        if hasattr(value, "__dict__"):
            return dict(vars(value))
        raise ValueError(
            f"Expected mapping-compatible Mastodon row, got {type(value)!r}"
        )


def load_client_from_env() -> SafariFedClient | None:
    """Build a Safari Fed client from the configured environment."""

    identity = load_default_identity()
    if identity is None:
        return None
    return SafariFedClient(identity)


def load_clients_from_env() -> tuple[dict[str, SafariFedClient], str | None]:
    """Build Safari Fed clients for every configured Mastodon identity."""

    identities = load_mastodon_identities()
    if not identities:
        return {}, None
    clients = {
        name: SafariFedClient(identity) for name, identity in sorted(identities.items())
    }
    default_identity = load_default_identity()
    default_name = default_identity.name if default_identity is not None else None
    if default_name not in clients:
        default_name = next(iter(clients))
    return clients, default_name
