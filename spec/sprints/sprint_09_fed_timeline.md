# Sprint 09: A timeline you can live in

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)

## Goal

Open Fed, see exactly what's new since you last read, read it in order at Atari speed, act on posts without leaving the list. Today it shows only the latest 20 posts with no sense of "where was I".

## Design

- **Know where you left off.** Mastodon keeps a per-account "last read" position for the home timeline (`markers_get(["home"])` / `markers_set`), shared with other clients. Fed shows newest first, marks posts newer than the marker as unread, draws a line where the old ones begin, and moves the marker forward as you read. So switching between Fed and the phone app doesn't lose your place.
- **Paging.** Load more as you scroll (`timeline_home(max_id=…)` / `min_id=…`), not a fixed 20. Keep a local cache so reopening is instant and works offline for what was already fetched.
- **Unread counts per folder** in the folder bar.
- **Post display, text-first:**
  - Boosts show `↻ boosted by NAME` above the original.
  - **Content warnings** collapse to the CW line; a key expands.
  - **Media** show as `[image: alt text]` lines (or `[image: no description]`), each with a number; a key opens the media URL or the post in the system browser.
  - Links are numbered; a key opens link N.
  - Polls show options and results as text.
- **Notifications folder** shows all kinds (mentions, replies, boosts, favourites, follows), grouped ("3 people favourited your post X"), not just mentions.
- **Actions from the list and reader:** favourite, boost, bookmark, with the post's current state shown (★ ↻ ⚑) and toggled correctly (unfavourite/unboost/unbookmark).
- **Refresh is manual** (a key), in keeping with the calm pillar; an optional auto-refresh interval can come later.

## Tasks

- [x] Client: read/write the home marker; paging with `max_id`/`min_id`; notifications of all types; state flags for favourited/boosted/bookmarked.
- [x] Local cache of fetched posts per account (JSON or `.dbf`? decide; JSON is simpler), loaded at startup.
- [x] Timeline list: newest first, unread marked, a "last read" divider, load-more on scroll, unread counts.
- [x] Post rendering: boosts, CW collapse, media as alt text, numbered links, polls.
- [x] Open link / media / post in the system browser (`webbrowser` module).
- [x] Tests against `mastodon_mock` (marker round trip, paging, notification grouping) and pilot tests for the list.
- [x] Changelog; status log.

## Decisions

- **Newest first** (maintainer, 2026-12-05), like the web client. The read marker still records the newest post you've seen, and posts newer than it are marked unread, so you can see where "new" ends.
- First sync without a marker: the latest page (40 posts); scrolling down loads older ones.
- **Cache: JSON**, the existing per-account Fed cache. Every `FedPost` field is saved; old caches still load (missing fields take defaults, unknown keys are ignored).
- **Keys:** V shows or hides CW text, L opens a link or media item (L then 1-9 when there are several), P opens the post's web page. The existing F/B/M keys now toggle.
- **Notices** is a new folder for favourites, boosts, follows, polls and edits, grouped per post ("★ favourited by @a, @b (+3)"). Mentions keep their own folder; replies arrive as mentions.

## As built

- `client.py`: `fetch_home(limit, max_id)`, `get_home_marker` (returns "" when the server lacks markers or fails), `set_home_marker`, `unfavourite`, `unreblog`. Status conversion fills `boosted_by`, `cw_text`, `links`, `media`/`media_urls`, `poll_lines`, `url` and the favourited/boosted/bookmarked flags. Boosts and CWs are no longer written into the body text.
- `state.py`: `note_seen` (moving onto a post or opening it marks it read and moves the marker forward, never back), `push_marker` (on sync and on quit, only if it moved), `first_read_index` (the divider), `folder_unread`, `load_older`.
- `screens.py`: the "last read" divider, "(N, M new)" folder counts, loading older posts when you move past the bottom of Home (background worker), and post bodies with boost line, CW, poll, numbered references and ★/↻/⚑ state.
- Speed: moving plus redrawing with 200 posts takes about 4.8 ms (4.3 ms before the unread counts).

### Not done (carry forward)

- **Gap filling with `min_id`.** Sync fetches the newest 40; if more than 40 arrived since the last sync, the posts between that page and the cached ones are only reachable by scrolling down (which loads by `max_id` from the oldest post shown, not from the gap). A real gap fill belongs with sprint 10 or 11.
- Notices are rebuilt from the latest 40 notifications each sync, with no paging.
- Polls are shown, not voted on.

## Status log

Newest first.

- 2026-12-05: Done. Read marker shared with other clients, newest-first timeline with a "last read" divider and unread counts, load older on scroll, Notices folder, CW/boost/media/link/poll display, V/L/P keys, toggling favourite and boost. 12 new tests (`tests/test_fed/test_fed_timeline.py`); the mock integration tests were updated for boosts and CWs no longer being in the body. Full `make check` and `make test-fed-integration` ran at the end of sprints 08-09 (see the sprint 08 log).
- 2026-12-05: Planned.
