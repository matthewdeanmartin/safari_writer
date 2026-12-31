# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-31
### Changed
- The editor wraps paragraphs at the window width on screen instead of inserting line breaks into the document. Up and Down move through wrapped lines; code files scroll sideways instead of wrapping.
- Undo works a word at a time instead of a letter at a time, and Ctrl+Y redoes.
- New keys for codes that terminals swallowed: paragraph mark is Alt+P (was Ctrl+M), superscript Alt+U (was Ctrl+[), subscript Alt+D (was Ctrl+]). Typing @ now always types @ in .sfw documents too; use Alt+M for a mail-merge field.
- The status bar shows the real Caps Lock state on Windows (Uppercase/Lowercase), and no Caps label where the terminal can't report it. The Caps Lock key binding, which terminals never send, is gone.
- Safari Base (main menu B, or safari-base) is rebuilt as a dBase III Plus-style tool for .dbf tables in ~/.safari/base: a command line (USE, LIST, DISPLAY, GO, REPLACE, ...), the ASSIST menus (F2), and full-screen BROWSE, APPEND and EDIT. Arrow keys always do one thing, and Esc never quits (QUIT does). It no longer opens the old SQLite address books.
- Safari Fed also reads your Mastodon account settings from ~/.safari/.env, so it finds them whatever folder you start it from. F1 help explains setup, and the title says DEMO until an account is set up.
- In Safari Fed, F and B undo a favourite or boost when pressed again, and posts show whether you have favourited, boosted or bookmarked them.
- Safari Reader downloads and feeds trust the same HTTPS certificates as your operating system.
- Requires Python 3.15.
- Rewrote Safari BASIC to be more ATARI compatible and to handle license incompatibility. Abbreviations such as GR. and F. work. Numbers have ten decimal digits, so 0.1 + 0.2 is 0.3, and FOR I=5 TO 1 runs zero times, not once.

### Added
- Click in the editor to move the cursor.
- Safari File (main menu Y, or safari-base file): a simple card file for your contacts. Type to find, Enter to open a contact, edit fields in place, Ins to add, Del to delete, F9 to import a Google Contacts CSV.
- safari-base import-contacts imports a Google Contacts CSV export into contacts.dbf in ~/.safari/base. Details that don't fit a field are kept in an "Other details" note.
- Mail merge can use a dBase table as its data: press D in Mail Merge to pick one (for example the contacts in Safari File). The screen lists which @ number prints which field, and --merge-db accepts .dbf files too.
- Safari Fed remembers where you stopped reading. It uses Mastodon's shared read marker, so Fed and your phone app agree; newer posts are marked new, a "last read" line shows where they end, and each folder shows how many are new.
- Safari Fed loads older posts when you move past the bottom of Home, instead of stopping at the latest 20.
- Safari Fed has a Notices folder for favourites, boosts, follows and other notifications, grouped per post.
- Safari Fed collapses content warnings (V shows the text), numbers links and media with their alt text (L opens one), shows poll results, and P opens a post in your web browser.
- Macros and BASIC programs can use functions, IF blocks, WHILE, lists, dictionaries and TRY, need no line numbers, and need no DIM for strings. DOC and SEL are lists of the document's and the selection's lines.

### Fixed
- Typing a backslash (for example a Windows path) no longer crashes the editor when the cursor sits right after it.
- Typing past the right margin no longer splits a line into two lines in the saved file.
- The @ key types @ in every file type (it used to type nothing in code, Markdown and plain-text files).
- Typing and moving the cursor stay fast in long documents (about 2 ms per key on a 10,000-line file, down from about a quarter of a second).
- The status bar shows the Insert/Type-over and Caps labels again, and messages and file names containing [ or backslashes display correctly.
- The editor uses the theme's colours (white on blue in Classic Blue) instead of white on black.
- Tabs and wide characters (such as CJK text and emoji) no longer put the cursor in the wrong place.
- Print preview wraps paragraphs to the page margins instead of running off the right edge.
- Print preview: a paragraph mark in the middle of a line starts a new indented paragraph instead of disappearing.
- Print preview shows superscript and subscript text (x², H₂O, or a highlighted style for letters without a raised or lowered form).
- Print preview no longer crashes or drops text on backslashes and [brackets] (for example Windows paths before bold text, or headings like 'Arrays [x]'); the same goes for the Mastodon post preview.
- Full justification (Global Format J=1) justifies text in the print preview.
- PDF and PostScript export wrap paragraphs to the margins instead of running off the page, and bold and other formatting carry across the line breaks.
- python -m safari_writer, python -m safari_base, python -m safari_fed and python -m safari_view start their apps.
- Safari Base commands: GO / GOTO work, DISPLAY shows only the current record, LIST accepts a plain field list (LIST NAME, CITY), LIST STRUCTURE shows the structure, and CREATE without fields explains the syntax instead of crashing.
- Safari Fed shows Mastodon posts and feed titles exactly as written; text in [brackets] no longer disappears and backslashes can't crash it.
- Importing a Google Contacts CSV saved on Windows or by Excel no longer leaves stray characters at the line breaks in multi-line notes.
- Load the web showcase’s spelling dictionary from its GitHub Pages project path.
- A macro or BASIC program that never ends is stopped, and no longer freezes the app. INPUT works in the REPL screen.
- The word count macro counts the whole document, not an estimate from its first ten lines.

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

[0.2.0]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.5...v0.2.0
[0.1.5]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/matthewdeanmartin/safari_writer/compare/v0.1.0...v0.1.0
