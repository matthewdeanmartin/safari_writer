# Sprint 13: Feeds revival: solid OPML import, readable articles, save to library

**Epic:** 4, Reading, long form (`spec/ROADMAP.md`)
**Status:** Not started (after sprint 12)

## Goal

Make RSS worth coming back to: your OPML imports cleanly, new long-form articles arrive as clean readable text (not tag soup), and anything worth keeping can be saved to the reading library next to books.

## Context

- Code: the feed reader lives in `safari_fed/` (`feed_state.py`, `services.py`, `opml.py`; screens `SafariFeedMainScreen`, `SafariFeedListScreen`, `SafariFeedReaderScreen`). It reads OPML files, fetches RSS/Atom, fetches the full article page and converts HTML to text with a basic built-in converter.
- The maintainer used RSS a lot before Twitter and wants to again. Most feeds today publish summaries, so full-article fetching and good extraction matter.

## Design

- **Subscriptions come from OPML import only** (exists today; make it solid). Choosing what to subscribe to, and subscribe-by-URL, are out of scope (maintainer, 2026-12-05).
- **Clean article text:** the maintainer is building an article extractor in another project, to be shared by all their side projects (decided 2026-12-05). Use it when it is published; until then keep the existing basic HTML-to-text conversion. Don't write a second extractor here. Keep the call behind one function so swapping it in is a one-line change.
- **Save to library:** a key saves the clean article into Safari Reader's library (title, author, site, date, text), where it gets bookmarks, progress and resume like a book. Because modules may not import each other, the library's file format moves to `safari_core` (a small "library" module both use), or the shell wires the save action; decide at the start.
- **Unread handling:** unread counts per feed, "mark all read", next-unread across feeds.

## Tasks

- [ ] One `extract_article(html, url)` function wrapping today's converter (swap in the maintainer's extractor library when it exists); tests on saved HTML fixtures
- [ ] OPML import: robust to real-world files (nested outlines, missing titles, duplicates); clear report
- [ ] Shared library format in `safari_core`; "save article" from the feed reader; articles open in Reader
- [ ] Unread counts, mark all read, next unread across feeds
- [ ] Mark the feed reader active in `spec/90_rss_reader.md`; changelog; status log

## Decisions

- Maintainer (2026-12-05): OPML import is enough; no starter list, no subscribe-by-URL. Article extraction comes from the maintainer's separate extractor project.
- Saved articles: same library as books, on a separate "Articles" shelf (proposed default; change if asked).

## Status log

Newest first.

- 2026-12-05: Planned.
