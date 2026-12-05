## Project Vibe

Safari Writer is a suite of Textual TUI tools in the spirit of AtariWriter, Atari DOS and the Apple II office suites: a word processor, file manager and database tied together by menus. The aesthetic is retro, classic, CLI-first. We
value:

- Clean, readable code over clever tricks
- Consistency with existing patterns
- Working code over premature abstraction

## Where things live

- `spec/ROADMAP.md`: current epic and sprints. Pick work from the current sprint in `spec/sprints/`, or from `spec/BACKLOG.md`.
- `spec/README.md`: spec index and module status. Frozen modules (Chat, Fed, Reader, View, Slides, ASM, REPL, BASIC) accept only fixes that keep them building; Safari Base needs a reviewed design before feature work.
- `ops/`: recurring procedures (Python upgrades, changelog and release, help/i18n/shortcut audits).
- `docs/`: this user documentation.

## Development Environment

```bash
# Install dependencies
make install

# Run in dev mode (auto-reload)
make dev

# Run normally
make run
```

All commands use `uv` — **never use bare `python` or `pip`**.

### Logging

By default, the application does not write to any log files. For development and debugging, you can enable file logging by setting the `SAFARI_LOG` environment variable.

- **PowerShell**: `$env:SAFARI_LOG=1; uv run safari-writer`
- **Bash/Zsh**: `SAFARI_LOG=1 uv run safari-writer`
- **CMD**: `set SAFARI_LOG=1 && uv run safari-writer`

When enabled, a `debug.log` file will be created in the root of the respective module (e.g., `safari_writer/debug.log` or `safari_base/debug.log`).

## Code Style

### Docstrings: Google Style

All public functions, classes, and modules need Google-style docstrings.

```python
def load_document_buffer(path: Path, encoding: str = "utf-8") -> list[str]:
    """Load a document file into Safari Writer's in-memory buffer format.

    Args:
        path: Path to the document file.
        encoding: Text encoding to use. Defaults to UTF-8.

    Returns:
        List of lines representing the document buffer.
    """
    ...
```

### Module Structure

- Use `from __future__ import annotations` in all files.
- Use `TYPE_CHECKING` for imports that are only used for type hints.
- Define `__all__` to explicitly list public exports.
- Use module-level constants in ALL_CAPS.

```python
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from safari_writer.state import AppState

__all__ = ["SomeClass", "some_function"]

DEFAULT_TAB_STOPS = set(range(5, 81, 5))
```

### State: Dataclasses

Use Python dataclasses for state objects. See `safari_writer/state.py` for examples.

```python
from dataclasses import dataclass, field


@dataclass
class AppState:
    buffer: list[str] = field(default_factory=lambda: [""])
    cursor_row: int = 0
    cursor_col: int = 0
```

### Screens: Textual Patterns

Screens follow specific Textual patterns:

1. **CSS as module-level constant** (not inline):

```python
EDITOR_CSS = """
EditorScreen {
    background: $surface;
}
#status-bar {
    dock: top;
    height: 1;
}
"""


class EditorScreen(Screen):
    CSS = EDITOR_CSS
```

2. **BINDINGS**: Define key bindings as a class attribute.

1. **compose()**: Use `ComposeResult` as the return type annotation.

```python
from textual.app import ComposeResult


def compose(self) -> ComposeResult:
    yield Static("Some text", id="status-bar")
    yield EditorArea(self.state)
```

4. **Constants**: Mode constants at module level:

```python
MODE_MENU = "menu"
MODE_HIGHLIGHT = "highlight"
```

## Testing

### Test Organization

- Tests live in `tests/` directory.
- Test files named `test_*.py`.
- Use pytest.
- Organize tests into classes by feature area.

```python
class TestTypeChar:
    def test_basic_insert(self):
        ...
```

### Testing the editor

The editor is split so most of it can be tested without Textual:

- `safari_writer/editor/document.py` (editing operations), `undo.py` and `layout.py` are plain Python. Test them directly.
- For the widget, use `tests/test_writer/editor_helpers.py`: `make_editor(text, filename)` builds a real, unmounted `EditorArea` with a mock screen (`ed._mock_screen`), `press(ed, key, char)` sends a key through the key map, and `rendered_rows(ed)` returns what `render_line` draws.
- For behaviour that needs a real window (wrapping, scrolling, the status bar, save/reload), mount `EditorScreen` with Textual's pilot. See `tests/test_writer/test_editor_view.py`.

```python
from tests.test_writer.editor_helpers import make_editor, press, rendered_rows

def test_typing_an_email_address():
    ed = make_editor("", "notes.txt")
    for ch in "me@example.com":
        press(ed, ch, ch)
    assert ed.state.buffer == ["me@example.com"]
    assert rendered_rows(ed) == ["me@example.com "]  # trailing cell is the cursor
```

Don't assign to class attributes of `EditorArea` in tests (e.g. `type(ed).screen = ...`); it leaks into every later test. Use `make_editor` or `patch.object`.

Performance: see `ops/performance_check.md` and `scripts/bench_editor.py`.

## Linting and Type Checking

Run before submitting:

```bash
# Full check (test + lint + typecheck)
make check

# Individual checks
make test
make lint
make mypy
```

Tools used:

- **ruff**: Formatting and quick linting
- **pylint**: Only E (errors), F (fatal), W0611 (undefined-name), W0612 (unused-vars)
- **mypy**: Strict type checking

## Cross-Platform Considerations

- Use `pathlib.Path` for all file operations.
- Use `/` in paths, not `\\`.
- Test on Windows primarily; avoid platform-specific code.
- Use `encoding="utf-8"` explicitly when reading/writing text files.

## File Organization

The packages are layered. A layer may import the layers above it in this list, never below or sideways; `tests/test_package_boundaries.py` enforces it.

```
safari_basic/, safari_asm/, safari_base/lang/   # 0. language runtimes: import nothing else
safari_core/            # 1. shared: themes, i18n + locales, file types, mail-merge data,
                        #    program runner, slide detection, shared screens, bundled macros
safari_writer/          # 2. modules: the word processor (editor/, screens/, exporters, ...)
safari_dos/             #    the file manager
safari_base/            #    dBase III tables: admin screen (admin/), Safari File (file/), lang/
safari_chat/ ...        #    frozen modules
safari_shell/           # 3. the suite: main app and menu hub (app.py), CLI (cli.py), splash
tests/                  # unit tests, one folder per module
```

Rules of thumb:

- Something two modules both need goes in `safari_core`, not in one of the modules.
- Modules never import each other. If Writer needs to open DOS, it asks the app (the shell wires the screens together).
- A module's `main.py` / `__main__.py` may import `safari_shell`, because they are launchers.

## Adding a New Screen

1. Create `safari_writer/screens/new_feature.py`
1. Define CSS as `NEW_FEATURE_CSS` at module level
1. Define mode constants (e.g., `MODE_VIEW = "view"`)
1. Create class inheriting from `Screen`
1. Add BINDINGS, compose(), and handlers
1. Add docstrings to everything
1. If it should be reachable from the main menu, wire it up in `safari_shell/app.py`
1. Write tests in `tests/test_new_feature.py`

## Adding a New Test

1. Create `tests/test_feature.py` (or add to existing test file)
1. Import the module under test
1. Import `pytest` and `unittest.mock`
1. Write helper constructors like `make_editor`
1. Organize tests into classes by feature
1. Use descriptive test method names: `test_*_does_*`

## What NOT to Do

- Don't invent new patterns — look at existing screens first
- Don't use inline CSS strings — use module-level constants
- Don't skip docstrings — Google style only
- Don't add new dependencies without discussion
- Don't use bare `python` — use `make` or `uv run`

## Changelog

Every user-visible change gets an entry in `[Unreleased]`, added with `kaclm`:

```bash
uv run kaclm add -t fixed -m "What was broken, from the user's point of view."
```

See `ops/changelog_and_release.md`. Releases are cut by CI.

## Getting Help

- Read specs in `spec/` for feature requirements (start at `spec/README.md`)
- Check `spec/ROADMAP.md`, the current sprint, and `spec/BACKLOG.md` for known tasks
