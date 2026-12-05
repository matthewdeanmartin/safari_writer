# Backlog

Known bugs and loose items that are not yet in a sprint. Replaces the retired `spec/BUGS.md`, `spec/TODO_BUGS.md` and `spec/TODO.md` (open feature items from those moved into each feature spec's **Open items** section).

When an item is picked up, move it into a sprint file and delete it here.

## Bugs

- **DOS preview crashes on Windows junctions.** Previewing `C:\Users\<user>\Application Data` raises `PermissionError: [WinError 5] Access is denied` and takes the app down. Preview must catch the error and show "Access denied" instead.
- **Save into a folder doubles the folder name.** Typing `spec/hello.txt` as the name after choosing the `spec` folder tries to write `spec/spec/hello.txt` and fails if that folder doesn't exist. Decide on one rule (name is relative to the chosen folder, or absolute paths override the folder) and make the prompt say which.
- **Safari DOS garbage restore API is half there.** `list_garbage()` now lists the Windows recycle bin (and returns `[]` elsewhere), but `restore_from_garbage()` always raises. Either implement restore where the OS allows it or remove it from the API and help text. See "Open items" in `spec/09_safari_dos.md`.

- **Undelete has no key.** `Document.undelete()` (re-insert the text removed by Shift+Delete) exists but nothing calls it; Ctrl+Z (grouped undo) covers the use case. Bind it or remove it.
- **`make mypy-all` fails in `safari_fed`** (`opml.py` uses `callable` as a type; `screens.py` passes an optional client). Pre-existing, frozen module; `make check` only type-checks `safari_writer`.
- **Other screens may parse user text as markup.** Fixed so far: editor footer bars, print preview, Mastodon post preview. Any other `Static` showing file names, search strings or `[...]` text can lose text or crash on backslashes. Audit the remaining `Static(...)` / `.update(...)` calls in Writer and DOS screens (mail merge, proofreader, index, DOS file lists).
- **Full justification in PDF and PostScript.** Both now wrap paragraphs (`format_codec.wrap_for_print`) but print justified text ragged right; only the ANSI preview honours Global Format J=1.

- **Untranslated editor strings:** "Undo", "Redo", "Nothing to redo" and several editor messages aren't wrapped for translation / not in the `.po` catalogs. Run `ops/i18n_audit.md` on `safari_writer/editor/view.py`.

- **Slides imports Writer** (the one allowed exception in `tests/test_package_boundaries.py`): `safari_slides/services.py` uses `AppState`, `GlobalFormat` and `export_markdown` to build decks from Writer documents. When Slides is thawed, pass it plain text/Markdown from the shell instead, then delete the exception.
- **Compiled translations (`.mo`) are never shipped.** `*.mo` is gitignored and hatch skips gitignored files, so wheels carry only `.po` files (translations still work via the `.po` fallback in `safari_core/locale_info.py`). Either un-ignore `safari_core/locales/**/*.mo` or drop the `.mo` include lines from `pyproject.toml`.
- **`make mypy-all` also fails in `safari_view`** (`render/pipeline.py:66`, Image vs ImageFile). Pre-existing, frozen module.

- **Safari Base interpreter gaps** (found in sprint 06): `? 1+1` prints `2.0` (dBase prints `2`); no `SORT` or `FIND` commands; the admin screen ignores `BROWSE FIELDS ...` (shows all fields); there is no full-screen table designer for `CREATE` / `MODIFY STRUCTURE` (use `CREATE TABLE name (FIELD C(10), ...)`, or Safari File's import; plain `CREATE name` is refused with that hint). Check `spec/12_c_safari_base_gap_analysis.md` for the rest before starting.
- **Safari File: open the chooser when there are several tables.** Sprint 05's design said so; as built it always opens `contacts.dbf` and F7 picks another table.

## Resolved by sprint 02 (2026-12-05)

- Edit-mode colours: the editor now draws with the theme's colours (white on `#0000aa` in `classic-blue`).
- Word wrap cursor placement: wrapping is display-only, so nothing moves on screen except the view.
- Ctrl+M / Ctrl+[ unreachable: paragraph mark is Alt+P, superscript Alt+U, subscript Alt+D.
- Tabs and wide characters misplacing the cursor: layout measures cell widths.

## Loose items

- `docs/CHANGELOG.md` has drifted from the root `CHANGELOG.md`. Re-sync during the next docs batch.
- The repo-root `README.md` contains Python 3.15/HTTPX2 verification notes that belong in the changelog or PR history, not the README. Trim during the next docs batch.
- `spec/09_demo_mode.md` shares the `09_` prefix with Safari DOS. Renumber when convenient.

## Findings in frozen modules (fix when the module is thawed)

From the March 2026 code review (the retired `code_review.md`); status on 2026-12-05 noted per item:

- **Safari Chat:** the "conversation tree" is flat: `branch_depth` never changes and `current_branch_id` is unused (`safari_chat/state.py`, `safari_chat/screens.py`). Not re-checked.
- **Safari Chat:** follow-up text uses a module-global `_FOLLOWUP_COUNTER` (`safari_chat/engine.py`), so `/clear` doesn't reset it and app instances affect each other. Still present.
- **Safari Fed:** account/cache persistence failures are silently dropped (not re-checked in detail).
- **Safari View:** EXIF orientation is still ignored (`safari_view/render/pipeline.py`, `TODO: Handle EXIF orientation`). Still present.

Fixed since that review: `safari-base --database <folder>` (the command line was rebuilt in sprint 06); the final backup before quit now reports failure; Mail Merge "Index Drive 2" now calls the right handler.
