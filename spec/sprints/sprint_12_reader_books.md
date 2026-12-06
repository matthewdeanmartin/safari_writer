# Sprint 12: Public-domain books: discovery and EPUB

**Epic:** 4, Reading, long form (`spec/ROADMAP.md`)
**Status:** Not started

## Goal

Make it easy to discover a good public-domain book and settle in to read it: browse by what's worth reading, download in one key, and read well-formatted text at Atari speed. The maintainer's own library is mostly Kindle (DRM) and out of reach, so discovery matters more than import.

## Context

- Code: `safari_reader/` (frozen until this sprint). Today: search and "top" lists from Project Gutenberg via **gutendex.com** (a third-party API), download as plain text, local library, resume, chapters, bookmarks, percent read. Local import is plain text only.
- gutendex is a single volunteer-run service; the live integration test `test_integration/test_reader_services.py::TestGutenbergTopLive` failed on 2026-12-05 because it returned nothing. Treat it as unreliable.

## Design

- **Thaw Reader** the same way as Fed in sprint 08: in `make check`, house rules for keys, no silent failures, `spec/17_reader.md` marked active.
- **EPUB reading:** open `.epub` (zip of XHTML) with the standard library (`zipfile` + an HTML-to-text pass): chapters from the table of contents, paragraphs, italics/bold as terminal styles, footnotes as numbered notes. No new dependency. Works for Gutenberg's and Standard Ebooks' EPUBs and any DRM-free EPUB the maintainer has.
- **Standard Ebooks:** carefully edited, beautifully typeset public-domain books. Add it as a catalog source (browse new releases and subjects; download EPUB). **Check their current access terms first:** individual downloads are free, but some feeds/bulk access have been limited to supporters; use only what's openly allowed and identify the client politely.
- **Gutenberg, more robust:** keep gutendex but fall back to Gutenberg's own catalog/feeds when it fails, and say so instead of showing an empty list. Prefer EPUB downloads over plain text when available.
- **Discovery screens:** "Most popular", "Recently added" (Standard Ebooks), "By subject" (Science fiction, History, Action & adventure, Children's books), and search. Each entry: title, author, year, length (pages or reading hours).
- **Reading comfort:** adjustable column width (default ~66 characters), paragraph spacing, remembered per book; "time left in chapter".

## Tasks

- [ ] Thaw Reader (lint/mypy/tests in `make check`; key audit; failures surfaced)
- [ ] EPUB reader (stdlib), with tests on a small synthetic EPUB built in the test
- [ ] Standard Ebooks source (after checking terms); Gutenberg fallback and EPUB preference
- [ ] Discovery screens; reading-comfort settings
- [ ] Live tests stay in `test_integration/` and skip cleanly when offline
- [ ] Changelog; status log

## Decisions

- Discovery subjects (maintainer, 2026-12-05): **Science fiction, History, Action & adventure, Children's books.**

## Status log

Newest first.

- 2026-12-05: Planned.
