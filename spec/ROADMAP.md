# Roadmap

_Last updated 2026-12-05._

## Vision

A suite of retro productivity tools with the look and feel of Atari 400/800-era software (AtariWriter, Atari DOS) and the product design of Apple II office suites: a word processor, a file manager and a database that work together through plain menus rather than an operating system. Built in Python on Textual.

## Where we are

There are 11 modules (~40k lines) and ~1,300 passing tests, but **the core editor is not usable**. A review on 2026-12-05 found:

- Typing a backslash just before the cursor crashes the editor (Rich markup injection).
- Word wrap inserts real line breaks into the document, including into code files, and never re-flows.
- `@` cannot be typed in non-`.sfw` files.
- The whole document is redrawn, re-highlighted and copied (for undo) on every keystroke.
- `EditorArea` is a 2,000-line widget with a 400-line `if/elif` key handler, so every fix risks breaking something else.
- Every package imports from `safari_writer` and `safari_writer` imports from every package, so no module can change in isolation.

Textual itself is not the problem; the hand-written editor widget is. We keep Textual and **replace the editor's internals**, keeping the menus, DOS, mail merge, print, export and proofreader.

Options considered and rejected:

- **Microsoft Edit as the engine:** it is a Rust program with no Python interface; embedding it means a PyO3 bridge into internals that aren't a public API, or running it as a separate program and losing the look and the menu integration.
- **Leaving Textual:** only a graphical window (e.g. pygame) could give the real Atari font and 40-column look, and that is a full rewrite. Parked as a possible future "Atari skin".

## Epic 1: A usable Safari Writer (done 2026-12-05)

Goal: a person can open, write, edit and save a real document, and a real code file, without crashes, corruption or lag, and the code is organized so the next module can evolve on its own.

| Sprint | Title | Status |
|---|---|---|
| [01](sprints/sprint_01_editor_quick_fixes.md) | Editor quick fixes: crash, hard wrap in code, `@` key | Done (2026-12-05) |
| [02](sprints/sprint_02_editor_core.md) | New editor core: document model + virtual-scrolling view | Done (2026-12-05) |
| [03](sprints/sprint_03_package_layout.md) | Package layout: `safari_core`, one shell, no import cycles | Done (2026-12-05) |

Rules for this epic:

- Sprints run in order. Sprint 02 builds on 01's tests; sprint 03 moves code that 02 rewrites, so doing 03 first would mean moving the old editor and then deleting it.
- Every sprint file has a **Status log**. Update it whenever you stop, so the next person (or model) can resume from the file alone.
- User-visible changes get a `kaclm` changelog entry (see `ops/changelog_and_release.md`).

## Frozen modules

Safari Chat, Fed (plus feed reader), Reader, View, Slides, ASM, REPL and BASIC are **frozen**. They are kept and will come back, but they don't evolve during Epic 1: with the current cross-dependencies, changing them alongside the editor would mean evolving everything at once.

Frozen means: allowed are only mechanical changes needed to keep them building and passing tests (mainly import updates in sprint 03). No new features, no refactors beyond that. Their ideas are preserved in their specs and in the parking lot below.

## Next epics (not yet planned in detail)

- **Epic 2: Safari Base (dBASE-style database). Needs analysis and design first.** `safari_base` and the `safari_base/lang` interpreter exist, but how the database should work as a product (and with Writer's mail merge) is undecided. The first sprint of this epic is an analysis and design document for the maintainer to review; no feature code before that. Inputs: `spec/12_safari_base.md`, `12_b_safari_base_screens.md`, `12_c_safari_base_gap_analysis.md`, `18_safari_base_language.md`.
- **Epic 3: Safari DOS polish.** Conflict resolution, progress screens, search, and the bugs in `BACKLOG.md`. See the "Open items" section of `spec/09_safari_dos.md`.
- **Later: thaw frozen modules one at a time**, each against the stable `safari_core` from sprint 03.

## Parking lot (ideas preserved from the old roadmap and IDEAS.md)

- Slides: PowerPoint as if Atari had made it.
- Image viewer with Atari 2600 / 800 styles.
- BASIC macros that drive the app.
- ASM syntax as an alternate language.
- Eliza-style help bot; chat help available from every screen; conversation trees.
- Better print support: PDF, LaTeX generation.
- Atari-style font (likely only possible with a graphical front end).
- "No formatting codes" mode for Markdown; English prose syntax highlighting.
- Use cases: send email, write blog (done), read blogs, write toot (done), slide deck, tabular data / spreadsheet.
