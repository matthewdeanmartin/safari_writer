# Sprint 08: Thaw Fed: health, house rules, a real test harness

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Not started

## Goal

Move Safari Fed (the Mastodon part) from frozen to active without adding features yet: make it type-check, lint and test like the active modules, fix known reliability bugs, and make the keys follow the suite's house rules. Later sprints then build on solid ground.

## Context

- Code: `safari_fed/` (`client.py` wraps Mastodon.py 2.2.2; `state.py` folders and posts; `screens.py` ~1,650 lines, Mastodon and the feed reader share it; `config.py` reads accounts from `.env`: `MASTODON_ID_<name>_BASE_URL/ACCESS_TOKEN`, legacy `MASTODON_BASE_URL/ACCESS_TOKEN`, default via `MASTODON_DEFAULT_ID`).
- Spec: `spec/14_safari_fed.md` (Pine-like folders, calm batch processing, digest/queue/slow-feed modes: the vision, mostly not built).
- Tests: `tests/test_fed/` (unit) and `test_integration/test_fed_against_mock.py` (Fed's client against the local `mastodon_mock` server; run with `make test-fed-integration`).
- Known problems (`spec/BACKLOG.md`): account/cache persistence failures are silently dropped; `make mypy-all` fails in `safari_fed` (`opml.py` uses `callable` as a type; `screens.py` passes an optional client).
- House rules (from Safari File and Base): arrows always move; Esc backs out one level and never quits without asking; the bottom line lists the keys that work now; no hidden modes. Fed today uses single letters as commands (`a`, `c`, `r`, `b`, ...), which is fine as long as nothing also treats letters as typing.

## Tasks

- [ ] Fix the mypy errors; add `safari_fed` to the `*-writer`-style lint/mypy targets that `make check` runs (and to `WRITER_APP` or a new `ACTIVE` list in the Makefile).
- [ ] Persistence: surface failures to save account/cache state as a status message instead of swallowing them (`safari_fed/services.py`, `state.py`). Test it.
- [ ] Key audit (`ops/shortcut_audit.md`) for every Fed screen: list every key in the help line; make Esc consistent (back one level; leaving Fed from its top screen asks or uses the menu convention); remove anything that types into a hidden buffer.
- [ ] Startup without accounts: a clear first-run screen explaining the `.env` setup (copy-pasteable example), instead of an error.
- [ ] Performance check (`ops/performance_check.md` style): sync and render with 200 posts; record numbers.
- [ ] Mark Fed (Mastodon part) **Active** in `spec/README.md`, `AGENTS.md`, `spec/ROADMAP.md`; the frozen banner on `spec/14_safari_fed.md` becomes "active, Epic 3".
- [ ] `make check` and `make test-fed-integration` green; changelog; status log.

## Done when

Fed is part of `make check`, has no silent failures, every screen shows its keys, and nothing in it surprises like the old Base screen did.

## Status log

Newest first.

- 2026-12-05: Planned.
