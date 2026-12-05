# Sprint 01: Editor quick fixes

**Epic:** 1, a usable Safari Writer (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)
**Size:** about an afternoon

## Goal

Fix the three editor bugs that corrupt documents or crash the app, with regression tests. Do not restructure the editor; sprint 02 replaces it. Keep each fix small enough that it would be easy to port or discard.

## Context for whoever picks this up

- The editor widget is `EditorArea` in `safari_writer/screens/editor.py`. State lives in `AppState` (`safari_writer/state.py`): `buffer: list[str]`, `cursor_row`, `cursor_col`.
- `AppState.file_profile` says what kind of file is open. `state.allows_formatting` is true only for `.sfw` (Safari Writer) documents; code and plain-text files are false.
- Existing editor tests: `tests/test_writer/test_editor.py` and friends. They build an `EditorArea` directly with an `AppState`; no running app is needed. `EditorArea(state).render()` works outside an app and returns the markup string.
- Run tests with `make test` (unit tests only, under `tests/`). `uv run pytest tests/test_writer -q` for just the writer.

## Bug 1: a backslash before the cursor crashes the renderer

**Repro (confirmed 2026-12-05):** `state.buffer = ["dir\\file"]`, `cursor_col = 4`, then `rich.text.Text.from_markup(EditorArea(state).render())` raises `MarkupError: closing tag '[/reverse]' ... doesn't match any open tag`. In the app this happens when the cursor sits just after a typed `\`, e.g. typing a Windows path.

**Cause:** `_render_line` and `_render_highlighted_line` build Rich markup strings by concatenating characters. They escape `[` but not `\`, so a literal backslash followed by a `[tag]` turns into an escaped tag.

**Fix (as done):** `render()`, `_render_line` and `_render_highlighted_line` now build `rich.text.Text` with explicit styles instead of markup strings, so buffer text is never parsed as markup.

The original plan (escape characters with `rich.markup.escape()`) was dropped: a literal backslash only acts as an escape when a tag follows it, so per-character escaping is wrong in other cases, and Textual 8 parses `render()` strings with its own markup parser, which fails on the same input. `_format_markup` still returns style strings ("bold reverse" etc.), now used as `Text` styles.

**Tests:** `tests/test_writer/test_editor_regressions.py`: tricky lines (backslashes, `\[`, literal `[tags]`) rendered at every cursor position for `.sfw`, `.py` and `.txt`, plus an end-to-end test that types `dir\f` into a running `EditorScreen` with Textual's pilot. All of them fail on the old code (the pilot test with the real `MarkupError`).

## Bug 2: typing past the right margin hard-wraps code and plain-text files

**Repro (confirmed):** with `filename = "x.py"`, typing a 75-character line splits it into two buffer lines at column 70. Saved code is corrupted.

**Cause:** `_type_char` always calls `_apply_word_wrap`, which inserts a real line break at `state.fmt.right_margin`.

**Fix:** only word-wrap when `state.allows_formatting` (i.e. `.sfw` documents). Code and plain text keep long lines as typed. Long lines then run off the right edge of the view; horizontal scrolling arrives in sprint 02. Note this in the sprint 02 file if it's worse than expected.

**Tests:** typing past column 70 in `.py`, `.txt` and `.md` files keeps one line, with the cursor at the end. Typing past it in `.sfw` still wraps (existing behaviour, until sprint 02 makes wrap display-only).

Check before deciding: does `.md` count as `allows_formatting`? See `safari_writer/file_types.py`. Markdown is prose, but hard-wrapping it still changes the file. Follow the profile flag rather than special-casing.

## Bug 3: `@` cannot be typed outside `.sfw` files

**Repro (by reading the code):** `on_key` sends every `@` to `_insert_control(CTRL_MERGE)`. For non-`.sfw` files `_insert_control` refuses with "Formatting is only available in .sfw files" and inserts nothing. So no email addresses, Python decorators or `@` in Markdown.

**Fix:** in `on_key`, insert the mail-merge marker only when `state.allows_formatting`; otherwise call `_type_char("@")`. Also check `on_paste` / `_paste` and any other path that maps `@` to `CTRL_MERGE` (`grep -n "CTRL_MERGE\|\"@\"" safari_writer/`).

Open question for the maintainer, **don't decide it in this sprint**: in `.sfw` documents should a plain `@` be typable, with the merge marker on its own key (it already has `Alt+M`)? Recorded in sprint 02 under key map decisions.

**Tests:** typing `@` in `.py`, `.txt`, `.md` inserts a literal `@`; in `.sfw` it still inserts `CTRL_MERGE`.

## Done when

- [x] Bug 1 fixed, with tests
- [x] Bug 2 fixed, with tests
- [x] Bug 3 fixed, with tests
- [x] `make test` passes (baseline before the sprint: all unit tests passing; the only failure seen was the live-network Gutenberg integration test, which is outside `make test`)
- [x] `make lint` and `make mypy` pass for `safari_writer`
- [x] One `kaclm add -t fixed` entry per bug
- [x] Status log updated; ROADMAP sprint table set to Done

## Status log

Newest first. Write what was done, what's half-done, and the exact next step.

- 2026-12-05: **Done.** All three bugs fixed with regression tests in `tests/test_writer/test_editor_regressions.py`; `make check` green (1,336 unit tests, lint, mypy); three `kaclm` fixed entries.
  - Bug 1: switched rendering to `Text` objects (see the bug 1 section for why escaping was abandoned). `render()` now returns `Text`; `test_inline_format.py` was updated to read `.plain`.
  - Bugs 2 and 3: both gated on `state.allows_formatting` in `_type_char` and `on_key`. `.md` files are `StorageMode.PLAIN`, so they no longer hard-wrap, and `@` is literal in them.
  - Also fixed a test-suite bug found on the way: `test_inline_format.py`, `test_search_replace.py` and `test_selection.py` assigned `type(ed).screen = property(...)` onto the real `EditorArea` class, leaking a mock screen into every later test (order-dependent failures under pytest-randomly). They now use a test-only `_MockScreenEditorArea` subclass. Sprint 02 should keep that in mind when porting tests.
  - Not done: nothing. Next step: sprint 02, after the maintainer confirms the decisions marked "(maintainer to confirm)" in its file.
- 2026-12-05: Sprint planned. Repo housekeeping (ops/, spec/ consolidation, agent instructions) done first in the same session. Next step: bug 1.
