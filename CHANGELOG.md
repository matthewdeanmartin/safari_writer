# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Changed
- Replace HTTPX with HTTPX2 for Reader downloads and feed/article fetching; HTTPX2 uses the operating system trust store for HTTPS verification.
- Improvements to web version and sample app
- The editor now wraps paragraphs at the window width on screen instead of inserting line breaks into the document. Up and Down move through wrapped lines; code files scroll sideways instead of wrapping.
- Undo now works a word at a time instead of a letter at a time, and Ctrl+Y redoes.
- New keys for codes that terminals swallowed: paragraph mark is Alt+P (was Ctrl+M), superscript Alt+U (was Ctrl+[), subscript Alt+D (was Ctrl+]). Typing @ now always types @ in .sfw documents too; use Alt+M for a mail-merge field.
- Requires Python 3.15. Older Python versions are no longer supported.
- The editor status bar shows the real Caps Lock state on Windows (Uppercase/Lowercase), and no Caps label on systems where the terminal can't report it. The Caps Lock key binding, which terminals never send, is removed.
- Safari Base (main menu B, or safari-base) is rebuilt as a dBase III Plus-style admin tool over .dbf tables: a command line (USE, LIST, DISPLAY, GO, REPLACE, ...), the ASSIST menus (F2), full-screen BROWSE, APPEND and EDIT. Arrow keys always do one thing, and Esc never quits (QUIT does).
- Safari Fed reads Mastodon credentials from ~/.safari/.env as well (works whatever folder you start from); F1 help explains setup, and the title says DEMO while no account is set up.
- In Safari Fed, F and B now undo a favourite or boost when pressed again, and posts show whether you have favourited, boosted or bookmarked them.

### Added
- Python 3.15 support.
- Click in the editor to move the cursor.
- safari-base import-contacts: import a Google Contacts CSV export into a dBase III table (contacts.dbf in ~/.safari/base). Details that don't fit a field are kept in an 'Other details' note.
- Safari File (main menu Y, or safari-base file): a simple card file for your contacts. Type to find, Enter to open a contact, edit fields in place, Ins to add, Del to delete, F9 to import a Google Contacts CSV.
- Mail merge can use a dBase table as its data: press D in Mail Merge to pick one (e.g. the contacts you imported into Safari File). The screen lists which @ number prints which field. --merge-db on the command line accepts .dbf files too.
- Safari Fed remembers where you stopped reading: it uses Mastodon's shared read marker, so Fed and your phone app agree, marks newer posts as new, draws a "last read" line and shows new-post counts on each folder.
- Safari Fed loads older posts when you move past the bottom of Home, instead of stopping at the latest 20.
- Safari Fed has a Notices folder for favourites, boosts, follows and other notifications, grouped per post.
- Safari Fed shows content warnings collapsed (V shows the text), lists links and media with alt text by number (L opens one), shows poll results, and P opens a post in your web browser.

### Fixed
- Typing a backslash (for example a Windows path) no longer crashes the editor when the cursor sits right after it.
- Typing past the right margin no longer splits a line into two lines in the saved file.
- The @ key types @ in every file type (it used to type nothing in code, Markdown and plain-text files).
- Typing and moving the cursor stay fast in long documents (about 2 ms per key on a 10,000-line file, down from about a quarter of a second); syntax highlighting for code runs in the background.
- The editor status bar shows the Insert/Type-over and Caps labels again; they were being swallowed as formatting markup. Messages and file names containing [ or backslashes also display correctly.
- The editor uses the theme's colours (white on blue in Classic Blue) instead of white on black.
- Tabs and wide characters (such as CJK text and emoji) no longer put the cursor in the wrong place.
- python -m safari_writer now starts Safari Writer (it failed with "No module named safari_writer.__main__").
- Print preview wraps paragraphs to the page margins (long paragraphs ran off the right edge after the editor switched to on-screen wrapping).
- Print preview: a paragraph mark in the middle of a line starts a new indented paragraph instead of disappearing.
- Print preview shows superscript and subscript text (x², H₂O, or a highlighted style for letters without a raised/lowered form).
- Print preview no longer crashes or drops text on backslashes and [brackets] (e.g. Windows paths before bold text, headings like 'Arrays [x]'); the same fix applies to the Mastodon post preview.
- Full justification (Global Format J=1) now justifies text in the print preview.
- PDF and PostScript export wrap paragraphs to the margins (long paragraphs ran off the page after the editor switched to on-screen wrapping); bold and other formatting carry across the line breaks.
- python -m safari_base, python -m safari_fed and python -m safari_view now start their apps, like the other Safari modules.
- Safari Base commands: GO / GOTO work, DISPLAY shows only the current record, LIST accepts a plain field list (LIST NAME, CITY), LIST STRUCTURE shows the structure, and CREATE without fields explains the syntax instead of crashing.
- Safari Fed shows Mastodon posts and feed titles exactly as written; text in [brackets] no longer disappears and backslashes can't crash it.
- Importing a Google Contacts CSV that was saved on Windows or by Excel no longer leaves stray carriage-return characters in multi-line notes.

### Removed
- Safari Base no longer uses SQLite or opens Writer's mail-merge data; it works on .dbf tables in ~/.safari/base. (Mail merge reading .dbf tables is planned.)

## [0.1.5] - 2026-03-14
### Fixed
- Packaging now requires `Pillow>=12.0.0` on Python 3.14+ and drops the unused `term-image` dependency that capped Pillow below 11

## [0.1.4] - 2026-03-14
### Added
- Image viewer
- Better support for Markdown
- Slide viewer with PDF support
- Improved OPML support
- Assembly script runner
- Reader improvements with better navigation

### Changed
- Better menu organization
- More CLI functionality
- Splash screen improvements
- Better internationalization support
- Improved shortcut audit and help

### Fixed
- Editor scrolling
- Markdown support in various contexts
- Post to Mastodon functionality

## [0.1.3] - 2026-03-11
### Added
- XBase clone language parser for BASIC support
- Improved BASIC REPL
- Print to Git Push for publishing a blog (e.g. Pelican)
- Most of Safari Base (xbase clone) implemented, integrations pending
- Internationalization support
- File type awareness for syntax coloring
- Edit time macros bundled with app

### Changed
- Better markdown support
- Branch support in chat

### Fixed
- Post to Mastodon
- Editor scrolling in reader view
- Fallback handling for missing or unsupported file types

## [0.1.2] - 2026-03-10
### Added
- Internationalization framework
- More consistent F1 styling
- Documentation improvements
- Print to Git functionality for Pelican blog
- XBase clone language parser
- Reader for long documents
- Reader improvements

## [0.1.1] - 2026-03-08
### Added
- Safari Fed Mastodon client
- File type awareness to distinguish between .swf files with formatting codes and plain text, with syntax coloring for .en and .py files
- Safari DOS two-pane Atari-style file browser with a left command menu and right file listing
- Safari DOS file-management actions menu without irrelevant disk-formatting commands
- Safari Chat Eliza-like help system with emotional support and RAG, no LLMs
- Safari Base extreme beta implementation
- Improved documentation

## [0.1.0] - 2026-03-08
### Added
- Application created

[Unreleased]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.5...HEAD
[0.1.5]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.0...v0.1.0
