# Sprint 13: Feeds revival: clean articles, a long-form starter list, save to library

**Epic:** 4, Reading, long form (`spec/ROADMAP.md`)
**Status:** Not started (after sprint 12)

## Goal

Make RSS worth coming back to: subscribing is easy, new long-form articles arrive as clean readable text (not tag soup), and anything worth keeping can be saved to the reading library next to books.

## Context

- Code: the feed reader lives in `safari_fed/` (`feed_state.py`, `services.py`, `opml.py`; screens `SafariFeedMainScreen`, `SafariFeedListScreen`, `SafariFeedReaderScreen`). It reads OPML files, fetches RSS/Atom, fetches the full article page and converts HTML to text with a basic built-in converter.
- The maintainer used RSS a lot before Twitter and wants to again. Most feeds today publish summaries, so full-article fetching and good extraction matter.

## Design

- **Subscribe by URL:** paste a site or feed URL; Fed finds the feed (`<link rel="alternate">`) and adds it. OPML import/export stays.
- **Clean article text:** extract the main article from a web page (drop menus, ads, footers). Options, in order of preference under the wheels-only / Python 3.15 rule:
  1. a pure-Python extractor (readability-style scoring over the existing HTML parser), written here;
  2. a library such as `trafilatura` **only if** `scripts/audit_wheels.py` shows wheels for all its native dependencies (e.g. `lxml`) on 3.15.
- **Long-form starter list:** an optional OPML of long-form writers and magazines the maintainer picks (see question), offered on first run. Not hard-coded opinions.
- **Save to library:** a key saves the clean article into Safari Reader's library (title, author, site, date, text), where it gets bookmarks, progress and resume like a book. Because modules may not import each other, the library's file format moves to `safari_core` (a small "library" module both use), or the shell wires the save action; decide at the start.
- **Unread handling:** unread counts per feed, "mark all read", next-unread across feeds.

## Tasks

- [ ] Decide the extractor (check wheels first); implement and test on saved HTML fixtures
- [ ] Subscribe by URL (feed discovery)
- [ ] Shared library format in `safari_core`; "save article" from the feed reader; articles open in Reader
- [ ] Unread counts, mark all read, next unread across feeds
- [ ] Starter OPML (from the maintainer's list), offered once
- [ ] Mark the feed reader active in `spec/90_rss_reader.md`; changelog; status log

## Questions for the maintainer

1. Which blogs, newsletters or magazines would you want in the starter list? (Even five names is enough to start.)
2. Should saved articles go into the same library as books, or a separate "Articles" shelf in it? Proposed: same library, separate shelf.

## Status log

Newest first.

- 2026-12-05: Planned.
