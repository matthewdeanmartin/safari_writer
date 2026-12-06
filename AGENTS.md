# Safari Writer

A suite of retro (Atari 8-bit / Apple II office suite style) productivity tools: Python + Textual TUI. `uv` manages the environment and dependencies.

## Start here

1. `spec/ROADMAP.md`: the current epic, the sprint order, which modules are frozen.
2. The current sprint in `spec/sprints/`. It is written to be resumed cold; its **Status log** says where work stopped.
3. `spec/learnings/` before touching the editor, key bindings or scrolling.

## Repo layout

- `ops/`: recurring procedures for humans and agents (Python upgrade, changelog and release, help/i18n/shortcut audits, release readiness). Skills in `.claude/skills/` and `.github/skills/` are thin pointers to these files: edit the `ops/` file, not the skill.
- `spec/`: roadmap, sprints, feature specs, learnings, `BACKLOG.md`. Index and module status: `spec/README.md`.
- `docs/`: user documentation (mkdocs). Updated in batches once code stabilizes; don't block code work on it.
- `safari_*/`: one package per module, layered: runtimes (`safari_basic`, `safari_asm`, `safari_base/lang`) → `safari_core` (shared code) → modules (`safari_writer`, `safari_dos`, ...) → `safari_shell` (the suite app and CLI). **Modules never import each other**; shared code goes in `safari_core`. `tests/test_package_boundaries.py` enforces this; see `docs/CONTRIBUTING.md` "File Organization".
- `tests/`: unit tests. `test_integration/`: slow and live-network tests.

## Module status

- **Active:** Writer, DOS, and the Writer sub-features (global format, proofreader, mail merge, print/export, i18n).
- **Active (Epic 2):** Safari Base, as two front ends over the same `.dbf` tables: the dBase III Plus-style admin screen (`safari_base/admin/`) and Safari File, the card file (`safari_base/file/`). Storage is `.dbf` only, cp1252 (pre-UTF-8, on purpose). `.prg` programs are out of scope.
- **Active (Epic 3):** Safari Fed's Mastodon client (the feed reader inside `safari_fed` stays frozen until sprint 13).
- **Frozen:** Chat, Reader, View, Slides, ASM, REPL, BASIC. Only mechanical changes to keep them building and passing tests. No features, no refactors. Put findings in `spec/BACKLOG.md`.

## Workflow

- Prefer `make <target>` when one exists; otherwise `uv run ...`. Never bare `python` or `pip`.
- If `uv run` fails because the app is running and has the `.exe` locked, use `uv run --no-sync`.
- Unit tests: `make test` (runs `tests/`). Integration: `uv run pytest test_integration`. Live-network tests there can fail for outside reasons; say so rather than "fixing" them.
- Before calling work done: `make check` (test + lint + mypy).
- Tests go in `tests/`, use `tmp_path` for temporary files, and are permanent. Don't write throwaway tests and delete them.
- Editor changes need tests that check what ends up in the buffer **and** what is drawn: use `tests/test_writer/editor_helpers.py` (`make_editor`, `press`, `rendered_rows`), and a pilot test (`tests/test_writer/test_editor_view.py`) for anything that needs a real window. Editor code lives in `safari_writer/editor/`; see `docs/CONTRIBUTING.md` "Testing the editor".
- After touching the editor, run `scripts/bench_editor.py` (`ops/performance_check.md`). Don't give a widget a private attribute name Textual already uses (e.g. `_layout_cache`).

## Specs

- Record implementation drift in the spec's **As-built notes** section and missing features in its **Open items** section. Never create `_v2.md` or `_TODO.md` side files.
- Keep the current sprint's checkboxes and **Status log** up to date as you work: newest entry first, saying what is done, what is half-done, and the exact next step.

## Changelog and commits

- Changelog: `kaclm` only (`uv run kaclm add -t fixed -m "..."`), one entry per user-visible change, into `[Unreleased]`. Never cut a release unless asked; CI owns releases. Details: `ops/changelog_and_release.md`.
- Never add `Co-authored-by` or other AI attribution to commits or PRs.
- Commit or push only when the maintainer asks.

## Make targets

- Plain `make` lists the main jobs. `make run` starts Safari Writer (same as `uv run safari-writer` or `uv run python -m safari_writer`).
- To list a new job in `make help`, end its target line with `## description`; group jobs with `##@ Section` lines.
- Defaults are compact to save tokens; use `*-verbose` only when debugging.
- `*-writer`, `*-dos`, `*-all` target one module or all.
- `install`, `run`, `run-writer`, `run-dos`, `dev`, `dev-writer`, `dev-dos`
- `test`, `lint`, `lint-ruff`, `pylint`, `format`, `mypy` (defaults to `safari_writer`; also `mypy-dos`, `mypy-all`)
- `tox`, `check`, `publish`, `locale` (recompile `.po` → `.mo`)

## Environment

- Windows repo. Use Git Bash syntax, not PowerShell.
- `.github/skills/session-sql-todos/SKILL.md`: session SQL TODO tracking for agents that have it.
