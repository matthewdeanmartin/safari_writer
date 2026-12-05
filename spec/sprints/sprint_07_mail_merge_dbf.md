# Sprint 07: Mail merge reads dBase tables

**Epic:** 2 follow-up (`spec/ROADMAP.md`, "Writer mail merge reads `.dbf` tables")
**Status:** Done (2026-12-05)

## Goal

Write a form letter in Writer and fill it from `contacts.dbf` (or any `.dbf`), without retyping data into the old 15-field mail-merge database.

## As built

- `safari_core/dbf_table.py`: the table layer moved from `safari_base` to `safari_core`, because Writer now reads tables too and modules may not import each other.
- `safari_core/mail_merge_db.py`: `mail_merge_from_dbf(path)` turns a table into a `MailMergeDB` (non-memo fields, table order, deleted records left out) with `source_table` set. `load_mail_merge_db` accepts `.dbf`, so `L Load File` and every CLI `--merge-db` option work with tables too.
- `safari_writer/screens/mail_merge.py`: new menu item **D  Use dBase Table** (chooser over the Safari data folder); the main screen shows `Table: CONTACTS (237 records, read-only ...)` and the list of `@N` merge codes. Create/New/Edit/Append/Save/Format refuse on table-backed data with a pointer to Safari File. Subsets and print merge work unchanged.
- Tests: `tests/test_writer/test_mail_merge_dbf.py` (conversion, preview merge prints one letter per contact, CLI export, the screen's chooser, read-only guard, empty data folder).

## Not done (by choice)

- Merge codes are still numbers (`@3` = LASTNAME), as in AtariWriter. Named codes would need a new document code and exporter changes.
- No live link: the merge data is read when you press D; after editing in Safari File, press D again.

## Status log

- 2026-12-05: Done in one pass (planned and built in the same session).
