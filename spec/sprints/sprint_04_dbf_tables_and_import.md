# Sprint 04: `.dbf` table layer + Google Contacts import

**Epic:** 2, Safari Base on dBASE files (`spec/ROADMAP.md`)
**Status:** Done (2026-12-05)

## Goal

One small table layer over dBase III `.dbf` files that Safari File (sprint 05), the admin screen (sprint 06) and importers all use; and a Google Contacts CSV importer that produces a `contacts.dbf` the maintainer can browse and edit.

## Facts this design rests on

- The `dbf` library (already a dependency) writes true dBase III files (`dbf_type="db3"`) with codepage `cp1252` and memo fields in a `.dbt` file. Verified 2026-12-05: accented names and multi-line memos round-trip; reading 1,000 records takes ~15 ms, appending 1,000 ~0.6 s.
- dBase III limits: field names ≤ 10 characters, character fields ≤ 254, ≤ 128 fields, records ≤ 4,000 bytes. Long text goes in memo (`M`) fields.
- The maintainer's real export (`C:/github/contacts(1).csv`, **personal data: never copy values into the repo**; tests use a synthetic file) has 237 rows and 55 columns, in Google's current format:
  `First Name, Middle Name, Last Name, Phonetic …, Name Prefix, Name Suffix, Nickname, File As, Organization Name, Organization Title, Organization Department, Birthday, Notes, Photo, Labels, E-mail 1..5 - Label/Value, Phone 1..3 - Label/Value, Address 1..2 - Label/Formatted/Street/City/PO Box/Region/Postal Code/Country/Extended Address, Website 1..2 - Label/Value`.
  Multiple values in one cell are separated by ` ::: `. Every row has `Labels` (usually `* myContacts`). Notes reach 525 characters with line breaks. All cells fit cp1252.

## Design

`safari_base/dbf_table.py` (no Textual):

- `Field(name, type, length, decimals)`; `DbfTable.create(path, fields)` / `DbfTable.open(path)`.
- Loads all records into memory as `Row(recno, values: dict[str, str|...], deleted: bool)`; writes go straight to the file. Tables are small, so this is the fast, simple choice.
- `append(values) -> recno`, `update(recno, values)`, `delete(recno)` / `recall(recno)` (dBase mark), `pack()`, `close()`.
- `fit_text(value, width)`: cp1252-safe (unencodable characters become `?`) and truncated to the field width. Used by every writer so nothing can crash on input.
- Default data folder: `~/.safari/base/` (override with `SAFARI_BASE_DIR`, used by tests).

`safari_base/contacts_import.py`:

| Field | Type | From Google |
|---|---|---|
| `FIRSTNAME` C(30) | | First Name |
| `MIDDLENAME` C(20) | | Middle Name |
| `LASTNAME` C(40) | | Last Name |
| `SUFFIX` C(15) | | Name Suffix |
| `COMPANY` C(40) | | Organization Name |
| `JOBTITLE` C(30) | | Organization Title |
| `EMAIL1`, `EMAIL2` C(60) | | first two e-mail values (across all E-mail columns) |
| `PHONE1`, `PHONE2` C(30) | | first two phone values |
| `PHONE1TYPE`, `PHONE2TYPE` C(10) | | their labels (Mobile, Home, …) |
| `STREET` C(40), `CITY` C(25), `REGION` C(20), `POSTCODE` C(12), `COUNTRY` C(30) | | Address 1 |
| `BIRTHDAY` C(10) | | Birthday as text (Google allows year-less `--MM-DD`, which a dBase date can't hold) |
| `LABELS` C(80) | | Labels, comma-separated, without Google's `* myContacts` |
| `NOTES` M | | Notes |
| `EXTRA` M | | Everything else that has a value, one `Label: value` per line (more e-mails/phones, Address 2, websites, nickname, photo URL, and the full text of anything truncated) |

Nothing from the CSV is lost: if it doesn't fit a field, it is in `EXTRA`.

Import is one-time: it creates a new table and refuses to overwrite an existing one unless asked (`--replace`). It returns a report: rows imported, values truncated, characters replaced.

CLI: `safari-base import-contacts CSV [--table PATH] [--replace]` (default table `~/.safari/base/contacts.dbf`).

## Tasks

- [x] `dbf_table.py` + tests (create/open/append/update/delete/recall/pack, memo, cp1252 replacement, truncation)
- [x] `contacts_import.py` + synthetic fixture `tests/test_base/fixtures/google_contacts_sample.csv` (same 55 headers, invented people, includes ` ::: `, multi-line notes, a non-cp1252 character, an over-long value)
- [x] CLI subcommand; keep `safari-base [path]` launching the app
- [x] Import the maintainer's real file into a temp folder as a smoke test; print only the report
- [x] `make check` green; changelog entry; status log

## Status log

Newest first.

- 2026-12-05: **Done.** `safari_base/dbf_table.py`, `safari_base/contacts_import.py`, `safari-base import-contacts`. Tests: `tests/test_base/test_dbf_table.py`, `test_contacts_import.py` (synthetic fixture). Smoke test on the maintainer's real export (temp folder, counts only): 237 contacts, no truncations, no unknown columns, 43 with 'Other details'. Next: sprint 05.
- 2026-12-05: Planned and started.
