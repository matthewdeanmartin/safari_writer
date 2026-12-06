# Safari Base and Safari File

Safari Base works with dBase III (`.dbf`) tables, the same files dBase III Plus, FoxPro and many other programs read.
Tables live in `~/.safari/base` unless you open one somewhere else.

It has two faces on the Safari Writer main menu:

- **B: Base (dBase III Plus)**, a dot-prompt command line with the ASSIST menus, for any table.
- **Y: Safari File (Your Contacts)**, a simple card file for your contacts.

## Starting it

```bash
safari-base                      # the command line, in ~/.safari/base
safari-base contacts.dbf         # open a table (its folder becomes the working folder)
safari-base file                 # the card file
safari-base import-contacts contacts.csv   # import a Google Contacts CSV export
```

## Safari File

Type to find a contact, Enter to open one, and edit fields in place. Ins adds a contact, Del deletes one, and F9 imports
a Google Contacts CSV.

### Importing Google Contacts

Export your contacts from Google Contacts as a "Google CSV" file, then press F9 in Safari File or run
`safari-base import-contacts FILE.csv`. This creates `contacts.dbf` in `~/.safari/base`.

dBase III fields are short (at most 254 characters) and can't hold every character. Anything that doesn't fit, such as
a third e-mail address or a long note, is kept in the contact's "Other details" note, and characters dBase can't store
are shown as `?`. The import is one-time: it doesn't sync with Google.

## The command line

Commands can be shortened to four letters, as in dBase.

| Command | What it does |
| --- | --- |
| `USE name` | Open a table (`name.dbf` in the data folder) |
| `LIST [fields] [FOR cond]` | List records |
| `DISPLAY [fields]` | Show the current record |
| `LIST STRUCTURE` | Show the fields and widths |
| `GO n`, `GO TOP`, `GO BOTTOM`, `SKIP [n]` | Move the record pointer |
| `LOCATE FOR cond`, `CONTINUE` | Find records |
| `REPLACE field WITH value` | Change the current record |
| `DELETE`, `RECALL`, `PACK` | Mark, unmark and remove deleted records |
| `APPEND`, `APPEND BLANK` | Add records (with a form, or empty) |
| `EDIT [n]` | Change records with a form |
| `BROWSE` | A grid of all records |
| `COUNT [FOR cond]`, `? expression` | Count, or work something out |
| `CREATE TABLE name (NAME C(20), AGE N(3,0), ...)` | Make a new table |
| `ASSIST` | The menus (also F2) |
| `QUIT` | Leave Safari Base |

## Keys

- **F1**: help. **F2**: the ASSIST menus.
- **Up / Down** on the command line recall earlier commands; **PgUp / PgDn** scroll; **Esc** clears the line. Esc never
  quits: type `QUIT`.
- In BROWSE and the forms, the arrow keys move, typing edits, **F10** saves, **Ctrl+U** deletes or recalls a record,
  and **Esc** goes back (asking first if something changed). **Enter** on a memo field opens the editor.

## Mail merge

Safari Writer's Mail Merge can use a `.dbf` table as its data: press **D** in Mail Merge and pick one, such as your
contacts. See [Safari Writer](safari_writer.md).

## Programs

`.prg` programs are not run from the Safari Base screen. See [PRG Programs](../reference/prg_language.md) for the
separate runner.
