# safari_writer

[Product page](https://matthewdeanmartin.github.io/safari_writer/)

A retro word processor plus a family of keyboard-first companion tools.

Main goals

- Better notepad
- Can post to Mastodon with spellcheck
- Can be used to read long documents
- Supports feature set of AtariWriter and adjacent applications, including database, image viewer, file browser
- 1980 Retro UI, Retro scripting languages
- Modern features, modern keybindings

## Installation

```bash
pipx install safari-writer
```

## Usage

You can run the main editor or the companion tools directly:

```bash
safari-writer
safari-dos browse C:\work --show-hidden --sort date --descending
safari-dos ls C:\work --sort type
safari-chat
safari-chat docs\index.md
safari-fed --folder Mentions
safari-base contacts.dbf
safari-base file
safari-base import-contacts contacts.csv
safari-reader --library C:\books
safari-repl demo.bas
safari-slides docs\safari_suite_tools.slides.md
safari-view open images\frog.png --mode st --no-dithering
safari-view render images\frog.png --mode 2600 --width 160 --height 192 --output out\frog-2600.png
```

Most people start with `safari-writer` and open the other tools from the Main Menu.

## Features

- **Safari Writer**: The core word processor.
    - Keybindings mostly modern, but somewhat influenced by original Atari.
    - Search and replace, word count, and alphabetize.
    - Style codes/printer codes for formatting.
    - Print/export to markdown, ANSI preview, postscript, or PDF.
- **Proofreader**: A built-in spell checker.
- **Mailmerge**: Form letters filled from a record list or a dBase (.dbf) table, such as your contacts.
- **Safari DOS**: A menu-driven way to do file browsing and manipulation, featuring a classic two-pane layout and a "
  Garbage" bin for file recovery.
- **Safari Chat**: A "Clippy" style helper based on ELIZA. It answers your questions using the help docs and offers
  emotional support—no LLMs involved.
- **Safari Base**: A dBase III Plus-style tool for .dbf tables: a dot-prompt command line (USE, LIST, BROWSE,
  REPLACE, ...) and the ASSIST menus.
- **Safari File**: A simple card file for your contacts (main menu Y, or `safari-base file`), with import from a
  Google Contacts CSV export.
- **Safari Fed**: A calm, keyboard-driven Mastodon client styled after Pine and retro BBS readers. It remembers where
  you stopped reading (shared with your other Mastodon apps), has folders for Home, Mentions, Notices, Bookmarks,
  Drafts, Sent and Deferred, a thread view, and a direct handoff to Safari Writer. See
  "Mastodon setup" below.
- **Safari Reader**: A keyboard-first library, catalog, and long-form reading app.
- **Safari REPL**: A small Atari BASIC REPL and `.BAS` file runner with Writer handoff for loaded files.
- **Safari Slides**: A SlideMD presentation viewer with notes and fragment support.
- **Safari View**: A retro image viewer and renderer with Textual, Tk, and batch render entry points.
- **Safari BASIC**: The shared Atari BASIC-compatible macro engine used by Safari Writer and Safari Fed.

## Mastodon setup

Safari Fed shows a demo timeline until you add an account. Put these lines in `~/.safari/.env` (or a `.env` file in the
folder you start Safari from):

```bash
MASTODON_ID_MAIN_BASE_URL=https://your.server
MASTODON_ID_MAIN_ACCESS_TOKEN=your-token
```

To get a token, go to Preferences > Development > New application on your Mastodon server, give it the `read` and
`write` scopes, and copy "Your access token". For more accounts, add the same two lines with another name, such as
`MASTODON_ID_WORK_BASE_URL`.

## Current Limitations

- Doesn't support original binary AtariWriter files
- Keybindings still evolving.

## Trademarks and stuff

I have no relationship to Atari. This is Safari Writer and has no relationship to Atari.

License is MIT.

Dual licensed with a [Shareware license](https://github.com/matthewdeanmartin/safari_writer/blob/main/SHAREWARE.md). Dual meaning, you pick which of the two you want to govern our
relationship.

## Languages / Internationalization

Safari Writer automatically uses your operating system's locale. If you want to run the app in a different language, set
the `SAFARI_LOCALE` environment variable before launching.

| Code | Language  |
|------|-----------|
| `en` | English   |
| `eo` | Esperanto |
| `es` | Spanish   |
| `fr` | French    |
| `is` | Icelandic |
| `ru` | Russian   |

**Linux / macOS:**

```bash
SAFARI_LOCALE=eo safari-writer
```

**Windows (PowerShell):**

```powershell
$env:SAFARI_LOCALE="eo"; safari-writer
```

**Windows (Command Prompt):**

```cmd
set SAFARI_LOCALE=eo && safari-writer
```

You can use a bare language code (`eo`) or a full IETF tag (`eo_EO`). If no catalog exists for the full tag, the bare
code is tried automatically. If neither is found, the app falls back to English.

## Project Links

- [GitHub](https://github.com/matthewdeanmartin/safari_writer)
- [PyPI](https://pypi.org/project/safari-writer/)
- [Documentation](https://safari-writer.readthedocs.io/en/latest/)
- [Bug Tracker](https://github.com/matthewdeanmartin/safari_writer/issues)
- [Change Log](https://github.com/matthewdeanmartin/safari_writer/blob/main/CHANGELOG.md)

## Requirements

Python 3.15 or newer. Only the newest Python is supported. On Linux and macOS the proofreader needs the system
Enchant library (e.g. `apt install libenchant-2-2`, `brew install enchant`);
on Windows it is bundled.
