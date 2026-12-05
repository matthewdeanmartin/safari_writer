# Sprint 05: Safari File, the AppleWorks-style card file

**Epic:** 2, Safari Base on dBASE files (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)

## Goal

An end-user tool for the contacts table (or any `.dbf`) that needs no manual: a list, a card, and a handful of keys shown on screen. Instant on hundreds of records.

## Design

Lives in `safari_base/file/` (same package as Base so both share `dbf_table.py` without breaking the "modules don't import each other" rule). Main-menu entry **Y  Safari File (Your Contacts)** (F was taken by Folder (New)); also `safari-base file [TABLE]` from the command line.

**Rules everywhere:** arrows always move; **Esc always goes back one level** (and never quits without asking); the bottom line always lists the keys that work right now; nothing happens on a key that isn't listed.

**List screen** (opens on `contacts.dbf` in the data folder, or a chooser if there are several tables):

- Title: `SAFARI FILE   CONTACTS   237 RECORDS`.
- Columns: for the contacts schema `LASTNAME, FIRSTNAME, COMPANY, PHONE1, EMAIL1`; for other tables, the first character fields that fit.
- Up/Down, PgUp/PgDn, Home/End move the highlight.
- **Typing finds:** printable keys build a find string shown on the find line; the list narrows to records containing it in any field (case-insensitive). Backspace edits it; Esc clears it (a second Esc goes back to the menu).
- Enter opens the card. Ins adds a record. Del deletes (asks `Delete NAME? Y/N`). F9 imports a Google Contacts CSV (file name prompt). F7 picks another table. F1 help.
- Sorted by the first list column, then the second.

**Card screen** (one record as a form, field labels in plain words: `Last name`, `Phone 1 type`):

- Up/Down (and Tab/Shift+Tab, Enter) move between fields; Left/Right/Home/End move within a field; typing edits (insert mode).
- Memo fields (Notes, Extra) show their first lines; Enter on a memo opens a full-screen text editor for it.
- PgUp/PgDn go to the previous/next record in the list's current order.
- Changes are kept in memory until saved: F10 or Ctrl+S saves; leaving a changed card (Esc, PgUp/PgDn) asks `Save changes? Y/N`.
- Values are limited to the field width as you type, and characters that can't be stored are refused with a message.

**Delete:** marks the record and packs the table immediately (end users don't need dBase's mark/pack).

## Tasks

- [x] List screen with find, sorting, add, delete, import
- [x] Card screen with editing, memo editor, save prompt
- [x] Table chooser; main menu entry; CLI entry
- [x] Pilot tests: find narrows the list; edit a field, save, reopen and see it; Esc never quits without asking; delete asks; import from the synthetic CSV
- [x] `make check` green; changelog; status log

## Status log

Newest first.

- 2026-12-05: **Done.** `safari_base/file/` (`model.py` pure list logic, `screens.py`, `app.py`); `safari-base file [TABLE]`; main menu **Y**. Tests: `tests/test_base/test_safari_file.py` (model, list, card, memo, import, from the suite). Speed on the maintainer's 237 real contacts: ~0.2 ms per find keystroke or cursor move. Not done: the card's memo preview shows only the first line (by design); Ins on an empty folder creates `contacts.dbf` with the contacts schema. Next: sprint 06.
- 2026-12-05: Planned.
