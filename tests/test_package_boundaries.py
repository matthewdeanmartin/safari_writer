"""Package layering rules (spec/sprints/sprint_03_package_layout.md).

0. Runtimes (safari_basic, safari_asm, safari_base/lang/) import only themselves.
1. safari_core imports only runtimes.
2. Modules (writer, dos, base, chat, fed, reader, repl, slides, view) import
   core and runtimes, never each other or the shell.
3. safari_shell may import anything.

Entry points (``main.py``, ``__main__.py`` at a module's top level) may also
import the shell: they launch it. Every import statement counts, including
ones inside functions.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

RUNTIMES = {"safari_basic", "safari_asm", "safari_base.lang"}
CORE = "safari_core"
SHELL = "safari_shell"
MODULES = {
    "safari_writer",
    "safari_dos",
    "safari_base",
    "safari_chat",
    "safari_fed",
    "safari_reader",
    "safari_repl",
    "safari_slides",
    "safari_view",
}
ENTRY_POINT_FILES = {"main.py", "__main__.py"}

# Known exceptions in frozen modules. Each needs a reason and a backlog entry.
ALLOWED: dict[tuple[str, str], str] = {
    ("safari_slides", "safari_writer"): (
        "Slides builds decks from Writer documents (AppState, GlobalFormat, "
        "export_markdown). Frozen module; see spec/BACKLOG.md."
    ),
}


def owner(path: Path, root: Path = ROOT) -> str:
    """Layer name of a source file: package, or 'safari_base.lang'."""
    rel = path.relative_to(root).parts
    if rel[0] == "safari_base" and len(rel) > 2 and rel[1] == "lang":
        return "safari_base.lang"
    return rel[0]


def target(module: str) -> str | None:
    """Layer name an imported module belongs to, or None if not ours."""
    parts = module.split(".")
    if not parts[0].startswith("safari_"):
        return None
    if parts[:2] == ["safari_base", "lang"]:
        return "safari_base.lang"
    return parts[0]


def imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append(node.module)
    return found


def allowed_targets(src: str) -> set[str]:
    if src == SHELL:
        return {SHELL, CORE, *RUNTIMES, *MODULES}
    if src in RUNTIMES:
        return {src}
    if src == CORE:
        return {CORE, *RUNTIMES}
    return {src, CORE, *RUNTIMES}


def source_files(root: Path = ROOT) -> list[Path]:
    packages = [
        root / name
        for name in sorted(MODULES | {CORE, SHELL, "safari_basic", "safari_asm"})
    ]
    return sorted(
        f for pkg in packages for f in pkg.rglob("*.py") if "__pycache__" not in f.parts
    )


def violations(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    for path in source_files(root):
        src = owner(path, root)
        ok = allowed_targets(src)
        is_entry = path.name in ENTRY_POINT_FILES and path.parent.name == src
        for module in imported_modules(path):
            dst = target(module)
            if dst is None or dst in ok or (src, dst) in ALLOWED:
                continue
            if is_entry and dst == SHELL:
                continue
            problems.append(f"{path.relative_to(root).as_posix()}: {src} -> {module}")
    return problems


def test_package_layering() -> None:
    problems = violations()
    assert not problems, "Layering violations:\n" + "\n".join(problems)


@pytest.mark.parametrize("pair", sorted(ALLOWED))
def test_allowed_exceptions_are_still_needed(pair: tuple[str, str]) -> None:
    """Delete an exception as soon as the code no longer needs it."""
    src, dst = pair
    uses = [
        module
        for path in source_files()
        if owner(path) == src
        for module in imported_modules(path)
        if target(module) == dst
    ]
    assert uses, f"{src} no longer imports {dst}; remove it from ALLOWED"


def test_checker_catches_violations(tmp_path: Path) -> None:
    """The rules above must actually fire (guards against a silently empty scan)."""
    files = {
        "safari_writer/bad.py": "import safari_dos.screens\n",
        "safari_writer/lazy.py": "def f():\n    from safari_shell.app import X\n",
        "safari_core/bad.py": "from safari_writer.state import AppState\n",
        "safari_basic/bad.py": "import safari_core\n",
        "safari_base/lang/bad.py": "from safari_base.screen import X\n",
        "safari_dos/main.py": "from safari_shell.cli import main\n",  # entry point: allowed
        "safari_writer/ok.py": "from safari_core.themes import THEMES\nimport safari_basic\n",
        "safari_slides/ok.py": "from safari_writer.state import AppState\n",  # listed exception
    }
    for name, source in files.items():
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(source, encoding="utf-8")

    found = {line.split(":")[0] for line in violations(tmp_path)}
    assert found == {
        "safari_writer/bad.py",
        "safari_writer/lazy.py",
        "safari_core/bad.py",
        "safari_basic/bad.py",
        "safari_base/lang/bad.py",
    }
