# Sprint 08: Thaw Fed: health, house rules, a real test harness

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)

## Goal

Move Safari Fed (the Mastodon part) from frozen to active without adding features yet: make it type-check, lint and test like the active modules, fix known reliability bugs, and make the keys follow the suite's house rules. Later sprints then build on solid ground.

## Context

- Code: `safari_fed/` (`client.py` wraps Mastodon.py 2.2.2; `state.py` folders and posts; `screens.py` ~1,650 lines, Mastodon and the feed reader share it; `config.py` reads accounts from `.env`: `MASTODON_ID_<name>_BASE_URL/ACCESS_TOKEN`, legacy `MASTODON_BASE_URL/ACCESS_TOKEN`, default via `MASTODON_DEFAULT_ID`).
- Spec: `spec/14_safari_fed.md` (Pine-like folders, calm batch processing, digest/queue/slow-feed modes: the vision, mostly not built).
- Tests: `tests/test_fed/` (unit) and `test_integration/test_fed_against_mock.py` (Fed's client against the local `mastodon_mock` server; run with `make test-fed-integration`).
- Known problems (`spec/BACKLOG.md`): account/cache persistence failures are silently dropped; `make mypy-all` fails in `safari_fed` (`opml.py` uses `callable` as a type; `screens.py` passes an optional client).
- House rules (from Safari File and Base): arrows always move; Esc backs out one level and never quits without asking; the bottom line lists the keys that work now; no hidden modes. Fed today uses single letters as commands (`a`, `c`, `r`, `b`, ...), which is fine as long as nothing also treats letters as typing.

## Tasks

- [x] Fix the mypy errors; add `safari_fed` to the `*-writer`-style lint/mypy targets that `make check` runs (and to `WRITER_APP` or a new `ACTIVE` list in the Makefile).
- [x] Persistence: surface failures to save account/cache state as a status message instead of swallowing them (`safari_fed/services.py`, `state.py`). Test it.
- [x] Key audit (`ops/shortcut_audit.md`) for every Fed screen: list every key in the help line; make Esc consistent (back one level; leaving Fed from its top screen asks or uses the menu convention); remove anything that types into a hidden buffer.
- [x] Startup without accounts: a clear first-run screen explaining the `.env` setup (copy-pasteable example), instead of an error.
- [x] Performance check (`ops/performance_check.md` style): sync and render with 200 posts; record numbers.
- [x] Mark Fed (Mastodon part) **Active** in `spec/README.md`, `AGENTS.md`, `spec/ROADMAP.md`; the frozen banner on `spec/14_safari_fed.md` becomes "active, Epic 3".
- [x] `make check` and `make test-fed-integration` green (run at the end of sprint 09: checks run every two sprints); changelog and status log done.

## Done when

Fed is part of `make check`, has no silent failures, every screen shows its keys, and nothing in it surprises like the old Base screen did.

## Status log

Newest first.

- 2026-12-05: End-of-pair checks after sprint 09: `make check` green (1551 tests, lint, mypy), `make test-fed-integration` 10/10.
- 2026-12-05: **Done.**
  - Types: 13 mypy errors fixed (`opml.py` `callable` → a `Fetcher` alias; client None guard in the OPML export worker; annotations; digit timers typed `Timer | None`). New Makefile `ACTIVE_MYPY` list: `make mypy`/`make check` now type-check writer, core, shell, base, dos and fed (base and dos were silently unchecked before).
  - Persistence: Mastodon state saving already reported failures; the feed reader's read-state save could crash on a disk error and now shows a status message. The backlog item was out of date.
  - **Markup bug** (same class as the editor and print preview): every Fed panel parsed post/feed text as Textual markup, so `[1]`, `[Insert]`-like text vanished and a backslash before a tag could crash. Textual's own `escape()` was tested and is not reliable. All 32 Fed `Static`s are now `PlainStatic` (strings become plain `Text`); list highlights use an invisible `SELECTED` marker. The feed reader's ANSI article mode still builds markup on purpose; it now falls back to plain text instead of crashing (proper fix in sprint 13).
  - Keys: reviewed; arrows/J/K always move, Esc backs out (reader/thread → index → leave Fed), every screen lists its keys. No hidden typing modes found. Left as is.
  - First run: credentials also load from `~/.safari/.env` (fixed location, works from any folder); F1 help has a SETUP section; the title says `DEMO: no account set up (F1 Setup)` when showing the demo timeline.
  - Speed: 200 posts, move + redraw median 4.3 ms (max 9.3 ms).
  - Not done: a full written shortcut-audit report (the review above found nothing to change).
- 2026-12-05: Planned.
