# Sprint 09: A timeline you can live in

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Not started (after sprint 08)

## Goal

Open Fed, see exactly what's new since you last read, read it in order at Atari speed, act on posts without leaving the list. Today it shows only the latest 20 posts with no sense of "where was I".

## Design

- **Catch up from the read marker.** Mastodon keeps a per-account "last read" position for the home timeline (`markers_get(["home"])` / `markers_set`), shared with other clients. Fed loads from there forward (oldest unread first), and moves the marker as you read. So switching between Fed and the phone app doesn't lose your place.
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

- [ ] Client: read/write the home marker; paging with `max_id`/`min_id`; notifications of all types; state flags for favourited/boosted/bookmarked.
- [ ] Local cache of fetched posts per account (JSON or `.dbf`? decide; JSON is simpler), loaded at startup.
- [ ] Timeline list: oldest-unread-first, load-more on scroll, unread counts.
- [ ] Post rendering: boosts, CW collapse, media as alt text, numbered links, polls.
- [ ] Open link / media / post in the system browser (`webbrowser` module).
- [ ] Tests against `mastodon_mock` (marker round trip, paging, notification grouping) and pilot tests for the list.
- [ ] Changelog; status log.

## Questions for the maintainer

1. Order: oldest unread first (like email, catch up in sequence) or newest first (like the web client)? Proposed: oldest unread first.
2. How far back should a first sync go when there's no marker: the last 100 posts, or today?

## Status log

Newest first.

- 2026-12-05: Planned.
