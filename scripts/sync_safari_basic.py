"""Copy the BASIC engine from safari_framework into safari_basic/engine.

    uv run python scripts/sync_safari_basic.py [path to safari_framework]

The engine is developed there, where an emulated Atari checks it. Change it there, then run
this. What is special to Safari Writer is in safari_basic/interpreter.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    "assembler",
    "atascii",
    "blocks",
    "cpu",
    "language",
    "machine",
    "modern",
    "numbers",
    "screen",
    "statements",
    "tokens",
    "values",
)
NOTE = "# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.\n"


def main() -> None:
    framework = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "safari_framework"
    )
    source = framework / "safari_apps" / "basic"
    target = ROOT / "safari_basic" / "engine"
    target.mkdir(exist_ok=True)
    for name in MODULES:
        text = (source / f"{name}.py").read_text(encoding="utf-8")
        text = text.replace("safari_apps.basic.", "safari_basic.engine.")
        (target / f"{name}.py").write_text(NOTE + text, encoding="utf-8", newline="\n")
    print(f"Copied {len(MODULES)} modules from {source}")


if __name__ == "__main__":
    main()
