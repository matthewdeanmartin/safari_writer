# Performance check (editor responsiveness)

Written 2026-12-05 after sprint 02, which took typing in a 10,000-line file from about 260 ms per keystroke to about 2 ms. Every trap below was hit for real during that work.

## When to run

- After any change to `safari_writer/editor/` (view, layout, document, undo) or to `safari_writer/screens/editor.py` (status, help and tab bars run on every key).
- After a Textual upgrade.
- When someone says "typing feels laggy".

## Budget

**Median under 16 ms of editor work per keystroke** (one frame at 60 Hz), on 10,000-line documents, for typing, cursor movement and Enter.

## Steps

1. Run the benchmark:

   ```bash
   uv run --no-sync python scripts/bench_editor.py
   uv run --no-sync python scripts/bench_editor.py --lines 50000   # stress
   ```

   It mounts a real `EditorScreen` headless and times `run_command` + `render_lines` for typing, Up and Enter on plain text, `.sfw`, `.sfw` with long wrapped paragraphs, and Python. It exits non-zero and prints `OVER BUDGET` when a case is over 16 ms.

2. If a case is over budget, profile it:

   ```bash
   uv run --no-sync python scripts/bench_editor.py --profile
   ```

   Sort by `tottime` (the script already does). Look at the **call counts** first, not the times: a cache miss shows up as a function called once per line per keystroke (e.g. `layout_line` called 10,000 times for one key).

3. Fix, re-run the benchmark, then `make test`. `tests/test_writer/test_editor_view.py::TestLargeFile` is a coarse regression guard, not a benchmark.

4. Record the before and after numbers in the current sprint's status log.

## How to measure (and how not to)

- **Don't time `pilot.press()`.** The Textual pilot waits for screen frames; on Windows that is ~60–70 ms per key no matter how fast the editor is. A cProfile of a pilot run is mostly `_win_sleep.wait_inner`. Call `editor.run_command(...)` and `editor.render_lines(editor.size.region)` directly, as the benchmark does.
- **Use realistic shapes.** Short lines alone hide wrapping costs. Long paragraphs in `.sfw` produce ~10 screen rows per line, and that is what exposed the per-row index cost.
- **Measure Enter, not just typing.** Typing changes one line; Enter changes the line count and used to fall off the fast path (26–112 ms before the fix).
- **Measure moves too.** A cursor move changes no text, so anything slow there is status/help-bar or rendering work.

## Known traps (all found the hard way)

1. **Attribute names that collide with Textual internals.** `Widget` has its own `_layout_cache` and clears it on refresh. The editor once used the same name, so its layout cache was silently emptied every keystroke and all 10,000 lines were re-laid out (~260 ms). Editor caches now use an `_ed_` prefix. Before adding a private attribute to a widget:

   ```bash
   grep -rn "self\._your_name\b" .venv/Lib/site-packages/textual/widget.py .venv/Lib/site-packages/textual/scroll_view.py .venv/Lib/site-packages/textual/dom.py
   ```

2. **Per-keystroke work in the screen, not the widget.** `EditorScreen._help_bar_text` joined the whole document and ran slide-detection regexes on every key (~45 ms on 10,000 lines). It is now cached by (file name, line count) and scans only the first `SLIDE_CHECK_LINES` lines. Anything in `update_status()` runs on every key: keep it O(1).

3. **Storing one entry per screen row.** A list of `(line, row)` tuples had to be rebuilt whenever lines were inserted, which is O(screen rows), about 100,000 for wrapped paragraphs. Now only `_line_first_row` (one int per line) is kept, and screen rows are mapped to lines with `bisect`. An edit near the cursor re-lays out only a few lines (`_changed_window` / `_relayout_window`).

4. **Full-document syntax highlighting.** Pygments takes ~1.3 s for 10,000 lines of Python and doesn't get faster for a one-line change. Highlighting runs in a worker thread after typing pauses (`HIGHLIGHT_DELAY_SECONDS`, debounced with `Timer.reset()`); changed lines draw unstyled until it finishes. Never call `highlight_buffer` on the main thread per keystroke (the old editor did).

5. **Checking the buffer once per row.** `render_line` runs once per visible row. The "has the buffer changed?" comparison lives in `render_lines` (once per frame) and in `_after_change`, not in `render_line`.

6. **Undo snapshots.** The old undo copied the whole buffer per keystroke and kept 50 copies. `UndoHistory` stores only changed line ranges, and typing coalesces into one step per word.

## Cheap tricks that are fine

- `list == list` and slice comparisons run in C and check identity first: comparing two 10,000-line buffers costs well under a millisecond. The incremental path relies on this.
- Caching `Style` objects by spec string and formatting styles by `frozenset` of active codes.

## Not covered yet

- Mouse wheel scrolling and very wide windows.
- Files with very long single lines (e.g. minified JSON). Layout is per line, so one 1 MB line is laid out whole on every edit to it.
- Proofreader, print preview and export on large documents. They have their own loops; measure them separately if they get slow.
