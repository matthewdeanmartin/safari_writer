# Sprint 06: Safari Base admin rebuilt as dBase III Plus; SQLite removed

**Epic:** 2, Safari Base on dBASE files (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)

## Goal

Replace the current Base screen (an SQLite table viewer with hidden modes: Left/Right meant "move column" or "move cursor" depending on whether you had typed anything, and Esc on an empty line quit) with a faithful dBase III Plus admin tool over the same `.dbf` files Safari File uses. Delete the SQLite code.

## Design

One screen, `safari_base/admin/`, with the dBase III Plus states. Each is a full-screen mode; only one is active, and the status bar names it.

| State | What it is | Keys |
|---|---|---|
| **Command** (dot prompt) | Command line at the bottom, output scrolling above it | Type a command, Enter runs it. Up/Down recall previous commands. F2 opens ASSIST. Esc clears the line (never quits; `QUIT` quits) |
| **ASSIST** | Menu bar (Set Up, Create, Update, Position, Retrieve, Organize, Modify, Tools) with pull-down lists | Left/Right change menu, Up/Down choose, Enter runs, Esc back to Command |
| **BROWSE** | Full-screen grid of the current table | Arrows move between cells, typing edits the cell, PgUp/PgDn page, Ctrl+U toggles the delete mark, Esc saves and returns |
| **APPEND / EDIT** | Full-screen form for one record | Up/Down move between fields, PgUp/PgDn previous/next record, Esc saves and returns |

The status bar is the classic one: `Command Line |<C:>|CONTACTS     |Rec 1/237     |     Ins Caps`.

**Commands go to the existing interpreter** (`safari_base/lang`), which already implements USE, LIST, DISPLAY, LOCATE, REPLACE, DELETE, RECALL, PACK, CREATE/COPY STRUCTURE, SET, `?` and more. The screen shares the interpreter's `Environment`, so the table opened with `USE` is what BROWSE shows. Only the full-screen commands (BROWSE, APPEND, EDIT, ASSIST, QUIT, HELP) are handled by the screen. `DO` keeps working, but `.prg` work is out of scope.

The working folder is the Safari data folder (`~/.safari/base/`), the same one Safari File uses.

**Removed:** `safari_base/database.py` (SQLite), `safari_base/bridge.py` (mail merge ↔ SQLite), the old `screen.py`. The shell no longer opens Base with Writer's mail-merge data (mail merge reading `.dbf` is a later epic).

## Tasks

- [x] Command state over the interpreter, with history and scrolling output
- [x] ASSIST menus mapped to commands
- [x] BROWSE grid with cell editing and delete marks
- [x] APPEND / EDIT forms
- [x] Main menu entry **B  Base (dBase III Plus)**; `safari-base` CLI opens it in the data folder
- [x] Delete SQLite code and its tests; update the shell
- [x] Pilot tests: USE/LIST/BROWSE round trip; edit in BROWSE then see it in Safari File; Esc never quits
- [x] Update `spec/12_*` status (needs design → active), `make check`, changelog, status log

## Status log

Newest first.

- 2026-12-05: **Done.**
  - `safari_base/admin/screen.py` (`BaseAdminScreen`): COMMAND / ASSIST / BROWSE / FORM states over one interpreter `Environment`; BROWSE and forms read and write through the interpreter's table handle (one open file), converting input with `dbf_table.coerce_value`. `safari_base/app.py` and `safari-base [TABLE|FOLDER]` open it; main menu **B  Base (dBase III Plus)**.
  - Removed: `database.py` (SQLite), `bridge.py` (mail merge round trip), the old `screen.py`, `program_editor.py` (MODIFY COMMAND; `.prg` is out of scope), and their tests.
  - Interpreter fixes found while building it: `GO`/`GOTO` were not keywords (never parsed); DISPLAY listed every record and moved to EOF (now current record only); LIST ignored a bare field list; LIST STRUCTURE listed records; `CREATE name` without fields crashed with a library error. The screen also now survives any exception from a command.
  - Tests: `tests/test_base/test_base_admin.py` (interpreter commands, command line, ASSIST, BROWSE, APPEND/EDIT, CLI argument, from the suite, robustness).
  - Remaining interpreter gaps are in `spec/BACKLOG.md`. Epic 2 is complete.
- 2026-12-05: Planned.
