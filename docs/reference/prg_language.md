# PRG Programs

`.prg` files are plain-text dBase-style programs. They are not database files: the data lives in `.dbf` tables.

The Safari Base screen does not run programs (there is no `DO` or `MODIFY COMMAND` there). Programs run with the
separate language runner, or from Safari DOS:

```bash
python -m safari_base.lang run report.prg
python -m safari_base.lang command "USE customers"
python -m safari_base.lang repl
```

In Safari DOS, choose a `.prg` file and use Run.

## Editing

Safari Writer opens `.prg` files as plain text with dBase syntax highlighting.

## Status

Programs are a side feature and are not being developed further; the focus is the Safari Base command line and Safari
File.
