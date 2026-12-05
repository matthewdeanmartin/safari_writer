# Sprint 02: New editor core

**Epic:** 1, a usable Safari Writer (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)
**Size:** the big one. Expect several sessions. Phases are ordered so that each one ends with green tests and can be committed on its own.

## Goal

Replace the internals of the editor widget (`EditorArea` in `safari_writer/screens/editor.py`, ~2,000 lines) with:

1. **A pure-Python document model** with no Textual imports, fully unit-tested: editing operations, cursor and selection, grouped undo.
2. **A layout layer** that maps document lines to screen rows: soft wrap for prose, horizontal scroll for code, tabs, wide characters, formatting-code glyphs.
3. **A thin Textual view** built on `ScrollView` and `render_line()`, drawing only visible rows with `Strip`s and `Style`s (no markup strings).
4. **A key map table** that replaces the 400-line `if/elif` in `on_key`.

Everything else stays: menus, Safari DOS, mail merge, print/export, proofreader, global format.

## Why (problems this sprint removes)

From the 2026-12-05 review (`spec/ROADMAP.md`):

- Rendering builds Rich markup strings char by char, so escaping bugs crash it (sprint 01 patches one case).
- Word wrap inserts real line breaks and never re-flows (sprint 01 stops it for code; `.sfw` still does it).
- Every keystroke re-highlights the whole file, rescans formatting codes from line 0 and renders all visible lines.
- Undo snapshots the whole buffer for every character; one undo step = one character.
- No horizontal scroll; tabs and wide characters misplace the cursor.
- `Ctrl+M` and `Ctrl+[` bindings can never fire (terminal aliases for Enter and Escape).
- The `on_key` chain repeats the same five-line read-only guard ~30 times.

Read `spec/learnings/03_textual_render_scrolling.md` first: it explains why `render()` + `overflow-y` does not scroll, and names `ScrollView` + `render_line()` as the proper approach.

## Key design decisions

These are decided unless marked **(maintainer to confirm)**. Record changes in the status log.

1. **`AppState.buffer: list[str]` stays the source of truth, and each element is a *logical line*.** In `.sfw` documents a logical line is a paragraph (ends where the user pressed Return). In code and plain text it's an ordinary line. Search, proofreader, mail merge, print, export, autosave and `document_io` all read `state.buffer` and stay unchanged. This is how AtariWriter worked: wrapping was on screen only.
2. **Wrapping is display-only.** The model never inserts line breaks except on Return/paste.
   - `.sfw` and prose (`.md`, `.txt`): soft wrap.
   - Code: no wrap, horizontal scroll. A toggle command for soft wrap is nice to have.
   - **Decided 2026-12-05:** soft-wrap width for `.sfw` and prose is **the window width**, like AtariWriter on screen. Print/export apply the Global Format margins.
3. **Existing `.sfw` files with hard-wrapped lines** load as-is (each old line becomes a paragraph). No automatic migration. Add a "reflow paragraph" command later if needed. Verify print preview's paragraph handling (`_render_document` in `safari_writer/screens/print_screen.py` applies `para_indent`) with both old hard-wrapped files and new long-paragraph files; record what you find.
4. **(As built: see the status log; changed from the plan below.)** **Undo records edits, not snapshots.** Each record is "lines `a..b` were replaced by these lines, cursor before/after". Consecutive typing coalesces into one step until the cursor moves, a non-word character follows a word, or about 1 second passes. Cap the history (e.g. 1,000 steps). `AppState.push_undo/pop_undo` become thin wrappers or go away. Search for callers first.
5. **Formatting codes stay single characters in the buffer** (`CTRL_BOLD = "\x01"` etc., defined in `editor.py`). Move these constants and `CTRL_GLYPHS` into the model package so the view, exporters and print screen can import them without importing the editor screen. Glyphs can be more than one cell wide (`"→→"`, `"H:"`), so layout measures glyph width, not 1.
6. **Rendering uses `rich.segment.Segment` / `Style` and `textual.strip.Strip`**, never markup strings. Measure width with `rich.cells.cell_len`.
7. **Per-line caches.** Cache each logical line's layout and styled segments, keyed by line text + formatting state at line start + highlight version. Keep the format-toggle state at the start of each line and recompute only from the first changed line. Syntax highlighting is recomputed when the text changes, not when the cursor moves.
8. **Keys go through a table.** `KEYMAP: dict[str, str]` maps a Textual key name to a command name; `COMMANDS` maps names to functions plus flags such as `writes=True` (the read-only guard runs once, centrally) and `formatting_only=True`. Prompts (Find, Replace, heading level, chain file, title) get a separate prompt handler or small modal screens, not flags checked at the top of `on_key`.
9. **Key map fixes (decided 2026-12-05):**
   - `Ctrl+M` (paragraph mark) and `Ctrl+[` (superscript) are dead in terminals. Paragraph mark → **`Alt+P`**, superscript → **`Alt+U`**, subscript → **`Alt+D`** (was `Ctrl+]`; moved so the pair matches). Not `Alt+Up/Down`: Windows Terminal binds Alt+arrows to pane focus by default. Not `Alt+[`: `ESC [` is the start of every terminal escape sequence.
   - In `.sfw`, plain `@` types `@`; the merge marker is only on **`Alt+M`**. Safe for files: `.sfw` stores the marker as `\@`, so a literal `@` round-trips. How merge fields should really work is an open product question for the Mail Merge spec.
10. **The widget keeps the class name `EditorArea`** (the app and screens refer to it), but its implementation moves into the new package.

## Target layout

Inside `safari_writer` for now. Sprint 03 may move it but should not need to change it.

```
safari_writer/editor/
    __init__.py
    codes.py      # CTRL_* constants, CTRL_GLYPHS, TOGGLE_MARKERS (moved from screens/editor.py)
    document.py   # Document: operations on AppState.buffer + cursor + selection. No Textual.
    undo.py       # UndoHistory: edit records, coalescing, cap. No Textual.
    layout.py     # LineLayout: logical line -> visual rows; cell widths, tabs, glyphs; col <-> (row, x) mapping. No Textual.
    commands.py   # COMMANDS registry + KEYMAP; each command calls Document / screen hooks.
    view.py       # EditorArea(ScrollView): render_line, cursor/selection overlay, scroll-to-cursor, key dispatch.
safari_writer/screens/editor.py   # EditorScreen, HelpScreen, status/tab/help bars. Keeps importing EditorArea.
```

## Feature inventory (must still work at the end)

All ticked items have tests on the new code. Test files: `test_editor.py`, `test_selection.py`, `test_search_replace.py`, `test_inline_format.py`, `test_read_only.py` (ported), plus new `test_editor_commands.py`, `test_editor_undo.py`, `test_editor_layout.py`, `test_editor_view.py`, `test_editor_regressions.py`.

- [x] Typing in insert and type-over modes; Caps mode; `Shift+F3` toggle case at cursor
- [x] Enter (split line), Backspace / Delete including joining lines, `Shift+Delete` delete to end of line, `Ctrl+Shift+Delete` delete to end of file
- [ ] Undelete: `Document.undelete()` is tested, but it never had a key in the old editor either. Logged in `spec/BACKLOG.md`.
- [x] Arrow keys, Home/End, `Ctrl+Home/End`, PageUp/PageDown, `Ctrl+Left/Right` word jump. Up/Down move by **visual row** inside wrapped paragraphs and keep their column across short lines.
- [x] Shift+movement selection; typing or deleting replaces the selection
- [x] Cut / Copy / Paste with the internal clipboard; `on_paste` ignores terminal paste text
- [x] Undo (`Ctrl+Z`), grouped; new: redo (`Ctrl+Y`)
- [x] Tab key with tab stops; `Ctrl+T` set/clear stop; `Ctrl+Shift+T` clear all; tab bar
- [x] Find, find next, replace prompt, replace next, global replace
- [x] Inline formatting codes, `.sfw` only, with the new keys (Alt+P, Alt+U, Alt+D)
- [x] Structure markers: header, footer, section heading prompt, page eject / slide separator, chain file prompt
- [x] Document title prompt (`Ctrl+Shift+N`)
- [x] Word count (`Alt+W`), alphabetize (`Alt+A`)
- [x] Run program (`F5`), slide preview (`F7`), save (`Ctrl+S`), print/export (`Ctrl+P`), help (`F1`); macro runner (`Ctrl+\`) is routed and blocked in read-only mode, but the picker flow itself has no test (frozen BASIC dependency)
- [x] Escape: back to the menu, or finish Fed compose when composing
- [x] Read-only mode blocks every write command with a message
- [x] Syntax highlighting for code files (background worker); formatting styles for `.sfw`
- [x] Status bar: document name, Insert/Type-over, Caps, storage, file type, language. (The plan listed row/col and bytes free; the old status bar never showed them. Corrected here.)
- [x] New: click to place the cursor

## Phases

### Phase A: model (no Textual)

- [x] Formatting-code constants moved to `editor/codes.py`; re-exported from `screens/editor.py`; exporters and print preview import from `editor.codes`.
- [x] `Document` with every editing operation. **Changed from plan:** there is no single `replace()` primitive. Undo works by diffing the buffer against a shallow snapshot taken when an undo step starts (see the status log for why).
- [x] `UndoHistory` with coalescing (per word, 1 s pause, cursor moves), redo, and a cap of 1,000 steps.
- [x] Unit tests, including a hypothesis property: undoing everything after random edits restores the buffer, and the cursor stays in bounds.

### Phase B: layout (no Textual)

- [x] `layout_line()` with column ↔ (row, x) mapping; tabs, wide characters, multi-cell glyphs, word wrapping, over-long words, hanging spaces.
- [x] Unit tests, including a hypothesis round-trip property.

### Phase C: view

- [x] `EditorArea(ScrollView)` with `render_line()`; virtual size; scroll to cursor in both directions.
- [x] Cursor and selection overlay; formatting and syntax styles from per-line caches; incremental layout for edits near the cursor.
- [x] Theme colours from the Textual theme.

### Phase D: commands and key map

- [x] `KEYMAP` + `Command` flags (`writes`, `undo`, `selection`, `vertical`) with one dispatcher; read-only checked once.
- [x] Key map decisions applied. Prompts stay on `EditorArea` but are handled before the key map (`_prompt_active`), not mixed into it.

### Phase E: switch over

- [x] `EditorScreen` uses the new `EditorArea`; the old implementation is deleted.
- [x] Tests ported (shared helper `tests/test_writer/editor_helpers.py`); old hard-wrap tests deleted, layout tests replace them.
- [x] End-to-end pilot tests: long paragraph, Windows path, 10,000-line file, horizontal scroll, save/reload, status bar, click.
- [x] `docs/CONTRIBUTING.md` "Testing the editor" rewritten.
- [x] F1 help, `spec/02_keyboard.md` and `docs/usage/commands.md` updated for the key changes. A full `ops/shortcut_audit.md` pass was not run.
- [x] `kaclm` entries.

## Done when

- [x] Every item in the feature inventory is ticked (except undelete's key, which never existed; in the backlog)
- [x] Old `EditorArea` code is deleted; `screens/editor.py` is 460 lines
- [x] Typing stays responsive in a 10,000-line file: 1.5–3.2 ms median per keystroke (type, move, Enter) for plain, `.sfw`, wrapped-paragraph `.sfw` and Python, measured with `scripts/bench_editor.py` (see `ops/performance_check.md`). Was about 260 ms per typed key during development before the fixes; the old editor also re-highlighted whole code files on every key.
- [x] `make check` passes (1,455 tests)
- [x] Status log updated; ROADMAP sprint table set to Done

## Status log

Newest first.

- 2026-12-05 (after maintainer testing): **Correction.** Design decision 3 said to verify print preview with long paragraphs; that was skipped, and the preview did not wrap at all (it had relied on the old editor's hard wraps). Fixed: the preview engine moved to `safari_writer/preview_render.py` and builds `rich.text.Text` lines that wrap to the margins with indent, centre, flush right and full justification. Same pass fixed mid-line ¶ (`format_codec.expand_paragraph_marks`, used by preview and all exporters), invisible super/subscript (Unicode forms), and markup injection in the preview (backslash before a format code crashed it). Also: the status bar now reads the real Caps Lock state on Windows (`safari_writer/keyboard_state.py`); the `caps_lock` binding was dead because terminals never send that key. Lesson: when a sprint changes what a buffer line means, check every consumer of the buffer, not just the editor.
- 2026-12-05: **Done.** Summary for the next person:
  - **Where things are:** `safari_writer/editor/` (`codes`, `document`, `undo`, `layout`, `commands`, `view`). `screens/editor.py` is only the screen, help texts and re-exports. `view.py` is the largest file (~1,260 lines); if it grows, split prompts and app-level commands out first.
  - **Design change, undo:** the plan said "every operation goes through one `replace()` primitive". Instead `UndoHistory.begin()` takes a shallow copy of the line list when a step starts, and `close()` diffs it against the buffer (common prefix/suffix) to store only the changed lines. Cheap (string references, C-level comparisons) and it also captures buffer changes made outside `Document` (search/replace, macros, app code), which a primitive would have missed.
  - **Rendering:** `render_lines()` checks the buffer once per frame; `render_line()` builds `Segment`s. Screen rows map to lines by `bisect` over `_line_first_row`; there is no per-row list.
  - **Performance traps hit (details in `ops/performance_check.md`):** a cache named `_layout_cache` collided with Textual's own and was wiped on every refresh (~260 ms per key); the help bar scanned the whole document for slide markers on every key (~45 ms); a per-row index made Enter O(screen rows); full Pygments highlighting takes 1.3 s for 10,000 lines, so it now runs in a debounced worker thread.
  - **Also fixed on the way:** the footer bars parsed their text as markup, so `[Insert]` / `[Lowercase]` never showed (now `markup=False`).
  - **Known gaps:** undelete has no key; strings "Redo" / "Nothing to redo" aren't in the `.po` catalogs (nor was "Undo"); no full shortcut audit; mouse-wheel scrolling and very long single lines not benchmarked. All in `spec/BACKLOG.md` or `ops/performance_check.md`.
  - **Next step:** sprint 03 (package layout). Re-run its import inventory first; `editor/` is new and imports `safari_slides` and `safari_basic` lazily inside commands (`_is_slide_document`, `_run_macro`), which sprint 03 must turn into shell hooks.
- 2026-12-05: Maintainer decisions recorded (wrap width, Alt+P/U/D, literal `@`). Work started.
- 2026-12-05: Sprint planned. Not started.
