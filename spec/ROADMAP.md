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

## Epic 2: Safari Base on dBASE files, with two front ends (done 2026-12-05)

Decided with the maintainer 2026-12-05 (business analysis in conversation):

- The current Base screen is an **admin tool** (like SSMS for SQL Server). It stays, rebuilt as a faithful **dBase III Plus** command line + ASSIST + full-screen BROWSE/APPEND/EDIT.
- End users get **Safari File**, an AppleWorks/PFS-style card file: a list of records and a one-record form. Learnable in minutes.
- Both are separate entries on the main menu, over the **same `.dbf` files**. SQLite storage goes away.
- Main use case: **import a Google Contacts CSV export and make occasional edits.** One-time import; no sync.
- **Pre-UTF-8, on purpose:** dBase III files with the Windows Western character set (cp1252). Characters that don't fit are replaced and reported on import. Field names are at most 10 characters (dBase III).
- Out of scope for now: printing/reports, `.prg` programs (the interpreter keeps working, but no new work), sync.
- Speed matters: live within 1980 UI constraints so everything is instant.

| Sprint | Title | Status |
|---|---|---|
| [04](sprints/sprint_04_dbf_tables_and_import.md) | `.dbf` table layer + Google Contacts import | Done (2026-12-05) |
| [05](sprints/sprint_05_safari_file.md) | Safari File: the AppleWorks-style card file | Done (2026-12-05) |
| [06](sprints/sprint_06_base_admin_dbase3.md) | Safari Base admin rebuilt as dBase III Plus; SQLite removed | Done (2026-12-05) |
| [07](sprints/sprint_07_mail_merge_dbf.md) | Writer mail merge reads `.dbf` tables (follow-up) | Done (2026-12-05) |

## Direction after Epic 2 (decided 2026-12-05)

The maintainer's real use today: **Mastodon ~80%** of recreational computer time, **writing ~18%**, **long reading ~2%** (and wants that to grow). So the suite earns daily use through the internet and reading, not through more writing features. Programming (BASIC, ASM, Base `.prg`) stays as a joy feature, not a priority.

- **Desktop only.** The web version (`web/`) is a showcase ("look what you're missing if you don't install it"), not a target for feature parity.
- **Text first.** A terminal shows text; images, video and web apps are out of scope. Media appear as descriptions (alt text) and links.
- **Calm.** No algorithmic feed. Manual refresh by default; the app should help reading less but better, not more.

## Epic 3: Safari Fed as a daily Mastodon driver

Thaws **Safari Fed** (Mastodon part). Goal: the maintainer can use Fed instead of the web/phone client for most daily reading and posting.

Today (inventory 2026-12-05): sync fetches only the last 20 home posts, 20 bookmarks and 20 notifications (mentions only shown); no paging or "where was I"; no threads, profiles or search; favourite/boost/bookmark exist; composing goes through Writer; multiple accounts via `.env` (`MASTODON_ID_*`).

| Sprint | Title | Status |
|---|---|---|
| [08](sprints/sprint_08_fed_thaw_and_health.md) | Thaw Fed: health, house rules, a real test harness | Not started |
| [09](sprints/sprint_09_fed_timeline.md) | A timeline you can live in: catch up from where you left off | Not started |
| [10](sprints/sprint_10_fed_conversations.md) | Conversations: threads, replies, profiles, search | Not started |
| [11](sprints/sprint_11_fed_calm.md) | Calm: filters, mutes, digest, reading limits | Not started (optional; maintainer to confirm) |

## Epic 4: Reading, long form

Thaws **Safari Reader** and Fed's **feed reader**. Goal: discovering and reading public-domain books and long-form articles is pleasant enough to make "long reading" go up. (Most of the maintainer's own library is Kindle/DRM and stays out of reach.)

| Sprint | Title | Status |
|---|---|---|
| [12](sprints/sprint_12_reader_books.md) | Public-domain books: Standard Ebooks + Gutenberg discovery, EPUB | Not started |
| [13](sprints/sprint_13_feeds_revival.md) | Feeds revival: clean articles, a long-form starter list, save to library | Not started |
| [14](sprints/sprint_14_llm_sifting.md) | LLM sifting (opt-in): rank and summarize what's new | Not started (maintainer to confirm) |

## Later / ideas (not planned)

- **Safari DOS polish.** Conflict resolution, progress screens, search, and the bugs in `BACKLOG.md` (see "Open items" in `spec/09_safari_dos.md`).
- **Thaw other frozen modules one at a time** against `safari_core`.
- **Possibly:** `.prg` programs in Safari Base, CSV export from Safari File, re-import with merge, named mail-merge codes.

## Parking lot (ideas preserved from the old roadmap and IDEAS.md)

- Email: low priority. The maintainer's Gmail is too noisy for a third-party client to help much; a possible later idea is an unsubscribe/clean-up helper rather than a mail reader.
- Gemini / Gopher (the "small web"): a fun novelty, low priority.

- Slides: PowerPoint as if Atari had made it.
- Image viewer with Atari 2600 / 800 styles.
- BASIC macros that drive the app.
- ASM syntax as an alternate language.
- Eliza-style help bot; chat help available from every screen; conversation trees.
- Better print support: PDF, LaTeX generation.
- Atari-style font (likely only possible with a graphical front end).
- "No formatting codes" mode for Markdown; English prose syntax highlighting.
- Use cases: send email, write blog (done), read blogs, write toot (done), slide deck, tabular data / spreadsheet.
