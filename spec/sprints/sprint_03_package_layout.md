# Sprint 03: Package layout (`safari_core`, one shell, no import cycles)

**Epic:** 1, a usable Safari Writer (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)
**Size:** medium; mostly mechanical moves, but touches every package.

## Goal

Make each module changeable on its own, so frozen modules can be thawed one at a time later:

- **`safari_core`**: shared pieces every module may import (themes, i18n, version string, common screens). Imports no other `safari_*` package.
- **`safari_shell`**: the one Textual `App` with the main menu, hosting screens from every module, plus the cross-module glue (opening a DOS file in Writer, Base ↔ mail merge, running programs).
- **Each module** (`safari_writer`, `safari_dos`, `safari_base`, and the frozen ones) imports only `safari_core` and itself. Modules talk to each other only through the shell.
- **An automated test** that fails if a module imports a sibling module.

This matches the product idea: an Apple II-style suite where menus tie the tools together and there is no OS in between.

## Current state (inventory taken 2026-12-05; re-run before starting)

`safari_writer` is both a module and the hub, and imports run both ways.

What other packages import from `safari_writer`:

| Import | Used by (count) | Destination |
|---|---|---|
| `safari_writer.themes` (`THEMES`, `DEFAULT_THEME`, `load_settings`) | 7 | `safari_core.themes` |
| `safari_writer.main.main` | 5 (standalone apps launching Writer) | shell launch API |
| `safari_writer.cli_version.version_string` | 5 | `safari_core.version` |
| `safari_writer.screens.style_switcher.StyleSwitcherScreen` | 3 | `safari_core.screens` |
| `safari_writer.mail_merge_db` (`MailMergeDB`, `FieldDef`, `DEFAULT_FIELDS`) | 4 (mostly `safari_base.bridge`) | stays in Writer; the bridge moves to the shell |
| `safari_writer.locale_info` (`format_datetime`, `get_translation`) | 3 | `safari_core.i18n` |
| `safari_writer.state` (`AppState`, `GlobalFormat`) | 1 | check the user; probably shell glue |
| `safari_writer.screens.output_screen.OutputScreen` | 1 | `safari_core.screens` |
| `safari_writer.screens.macro_picker.MacroPickerScreen` | 1 | `safari_core.screens` or shell |
| `safari_writer.program_runner` | 2 | shell (it imports the ASM, BASIC and Base interpreters) |
| `safari_writer.export_md.export_markdown` | 1 | check the user |

What `safari_writer` imports from other packages:

- `safari_writer/app.py` imports screens, state and services from DOS, Base, Chat, Fed, Reader, REPL, Slides and View. **This is the shell**; it moves wholesale to `safari_shell`.
- `safari_writer/program_runner.py` → ASM, Base language, BASIC interpreters → shell.
- `safari_writer/editor/view.py` (moved there in sprint 02; was `screens/editor.py`) → `safari_basic.runner.MacroRunner` (macros) and `safari_slides.services`; `safari_writer/screens/editor.py` also imports `safari_slides.services` for the help bar (`is_slide_filename`, `looks_like_slide_markdown`) → turn into hooks the shell provides (e.g. the editor calls `app.run_macro(path)` / asks `app.is_slide_document(name)`), or move the slide filename check into core.
- `safari_writer/main.py` → `safari_slides.services.build_slidemd_from_writer` → shell CLI.
- `safari_writer/splash.py` → `safari_view.render` → splash belongs to the shell.

Reproduce the inventory with:

```bash
grep -rn "^\s*from safari_\|^\s*import safari_" --include=*.py safari_* \
  | awk -F: '{split($1,a,"/"); match($3,/safari_[a-z]+/); d=substr($3,RSTART,RLENGTH); if (a[1]!=d) print a[1]" -> "d}' \
  | sort | uniq -c | sort -rn
```

## Decisions

- **Entry points stay the same for users.** `safari-writer` keeps opening the suite (point it at `safari_shell`). The standalone scripts (`safari-dos`, `safari-base`, ...) keep working.
- **No new dependencies.** The import rule is enforced by a plain pytest test that walks the source with `ast` (not import-linter).
- **Compatibility shims during the move, deleted at the end.** For example `safari_writer/themes.py` temporarily re-exports from `safari_core.themes` so each step can be committed green. The last phase deletes the shims.
- **Locale catalogs move to `safari_core/locales/`** with the gettext domain unchanged (`safari_writer`), so translations keep working. Update both `include` lists in `pyproject.toml` (they name `safari_writer/locales/...` patterns) and the path in `scripts/compile_mo.py`. Check `ops/i18n_audit.md` afterwards and fix its paths.
- **Frozen modules get import-path changes only.** If one needs more than that to comply, add a small allowed-exception list in the import test with a comment, and record it in `spec/BACKLOG.md`.

## Final design (decided while starting the sprint, 2026-12-05)

The inventory showed the language interpreters import nothing else, and that
Writer's `file_types` and `program_runner` are used suite-wide (DOS runs
programs too). So there are four layers, not three:

| Layer | Packages | May import |
|---|---|---|
| 0. Runtimes | `safari_basic`, `safari_asm`, `safari_base/lang/` | only themselves |
| 1. Core | `safari_core` | runtimes |
| 2. Modules | `safari_writer`, `safari_dos`, `safari_base` (rest), `safari_chat`, `safari_fed`, `safari_reader`, `safari_repl`, `safari_slides`, `safari_view` | core, runtimes; **not each other** |
| 3. Shell | `safari_shell` | anything |

- Entry-point files (`<module>/main.py`, `<module>/__main__.py`) may import `safari_shell`: they are launchers.
- Known exception (frozen module, see `spec/BACKLOG.md`): `safari_slides` imports Writer's document model to build decks from Writer documents.
- `safari_writer/__init__.py` re-exports some shell names (`SafariWriterApp`, `run_cli`, ...) lazily by string for the public API; that is not an import statement and is allowed.

Moves:

| From | To |
|---|---|
| `safari_writer/themes.py`, `locale_info.py` + `locales/`, `windows_api.py`, `cli_version.py`, `mail_merge_db.py` (+ its TypedDicts from `typed.py`), `file_types.py`, `program_runner.py` | `safari_core/` |
| `safari_writer/screens/style_switcher.py`, `output_screen.py`, `macro_picker.py` | `safari_core/screens/` |
| `is_slide_filename`, `looks_like_slide_markdown` (from `safari_slides/services.py`) | `safari_core/slide_detect.py` |
| `safari_writer/app.py`, `main.py` (→ `cli.py`), `cli_types.py`, `splash.py` | `safari_shell/` |

No compatibility shims: imports are rewritten everywhere in one pass (the project has one user).

## Phases

As built (the plan above was adjusted by the "Final design" section):

- [x] **A. Inventory re-run.** Matched the plan, plus Fed/REPL using the BASIC interpreter (now allowed: runtime layer).
- [x] **B. `safari_core` created:** `themes`, `locale_info` + `locales/`, `windows_api`, `cli_version`, `mail_merge_db` (with its JSON TypedDicts, moved out of `safari_writer/typed.py`), `file_types`, `program_runner`, `slide_detect` (moved out of `safari_slides/services.py`, which re-exports it), `screens/{style_switcher, output_screen, macro_picker}`, bundled `macros/`.
- [x] **C. `safari_shell` created:** `app.py` (`SafariWriterApp`, the hub), `cli.py` (was `safari_writer/main.py`), `cli_types.py`, `splash.py`. `safari-writer` now points at `safari_shell.cli:main`. The main menu screen stayed in Writer: it imports nothing from other modules.
- [x] **D. Remaining edges:** none needed hooks. With `program_runner` and slide detection in core, the editor's only outside imports are core and the BASIC runtime (macros). Standalone apps' `main.py` import `safari_shell.cli` (allowed: entry points).
- [x] **E. Boundary test:** `tests/test_package_boundaries.py` walks every import statement (including ones inside functions) with `ast`. It also checks itself against a planted tree of violations, and that each listed exception is still needed.
- [x] **F. No shims were created:** imports were rewritten everywhere in one pass (`safari_*`, `tests/`, `test_integration/`, `scripts/`), plus `pyproject.toml`, the Makefile, `scripts/compile_mo.py`, `AGENTS.md`, `docs/CONTRIBUTING.md` and `ops/*.md`.

## Done when

- [x] The boundary test passes; the only exception is frozen Slides → Writer (in `ALLOWED`, with a backlog entry)
- [x] All entry points resolve (`tests/test_entry_points.py`: every console script target, and `python -m` for every app package; `safari_base`, `safari_fed` and `safari_view` gained a `__main__.py`)
- [x] Unit tests, lint, pylint and mypy (writer + core + shell, also as Linux) pass. `test_integration` could not be fully run: its `uv run <script>` tests failed only because the running app held `safari-writer.exe` open. **Re-run after `uv sync`.**
- [x] Translations load (`SAFARI_LOCALE=fr` → "Quitter"); the wheel contains `safari_core`, `safari_shell`, the `.po` catalogs and macros
- [x] Changelog: one entry (the new `python -m` support); the layout itself is invisible to users
- [x] Status log updated; ROADMAP sprint table set to Done

## Status log

Newest first.

- 2026-12-05: **Done.** See Phases and Done when. Follow-ups for the maintainer: run `uv sync` once the app is closed (the installed `safari-writer` launcher still points at the old `safari_writer.main`), then `uv run pytest test_integration`. Known leftovers in `spec/BACKLOG.md`: the Slides → Writer exception, `.mo` files never shipped in wheels (pre-existing), mypy errors in frozen Fed/View (pre-existing). Next: Epic 2 (Safari Base analysis and design).
- 2026-12-05: Started. Inventory re-run (matches the table above, plus `safari_fed`/`safari_repl` → `safari_basic`, now allowed as a runtime). Design finalised (see "Final design"). Next step: the moves.
- 2026-12-05: Sprint planned. Not started.
