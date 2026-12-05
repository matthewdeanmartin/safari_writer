"""Report what translation work is left. Read-only: changes nothing.

Usage (from the repo root):

    uv run --no-sync python scripts/i18n_report.py
    uv run --no-sync python scripts/i18n_report.py --lang fr     # one catalog
    uv run --no-sync python scripts/i18n_report.py --json        # machine-readable

Finds every ``_("literal")`` call in the translated packages and compares
them with each catalog in ``safari_core/locales/*/LC_MESSAGES/safari_writer.po``:

- MISSING:      used in code, not in the catalog (add the entry)
- UNTRANSLATED: in the catalog with an empty msgstr (translate it)
- PLACEHOLDER:  msgstr's {placeholders} differ from msgid's (fix the msgstr)
- UNUSED:       in the catalog, not found in code (leave it unless sure; some
                strings are built in ways this scan can't see)
- NON-LITERAL:  ``_()`` called with something other than a plain string, e.g.
                an f-string. Those can never be translated; report them, don't
                "fix" them in a translation pass.

Exit code is 1 when MISSING, UNTRANSLATED or PLACEHOLDER problems exist.
See ops/translations.md.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from compile_mo import _parse_po  # noqa: E402

# Packages whose strings are translated. Frozen modules are not, except Chat,
# which already uses the catalog.
PACKAGES = ["safari_core", "safari_shell", "safari_writer", "safari_dos", "safari_chat"]
LOCALES_DIR = ROOT / "safari_core" / "locales"
PLACEHOLDER = re.compile(r"\{[^{}]*\}")


def code_strings() -> tuple[dict[str, list[str]], list[str]]:
    """msgid -> ["file:line", ...] for every _("literal"), plus non-literal calls."""
    found: dict[str, list[str]] = {}
    non_literal: list[str] = []
    for package in PACKAGES:
        for path in sorted((ROOT / package).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "_"
                    and node.args
                ):
                    continue
                where = f"{path.relative_to(ROOT).as_posix()}:{node.lineno}"
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.setdefault(arg.value, []).append(where)
                else:
                    non_literal.append(where)
    return found, non_literal


def catalogs(only: str | None) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for po in sorted(LOCALES_DIR.glob("*/LC_MESSAGES/safari_writer.po")):
        lang = po.parent.parent.name
        if only and lang != only:
            continue
        entries = _parse_po(po.read_text(encoding="utf-8"))
        result[lang] = {msgid: msgstr for msgid, msgstr in entries if msgid}
    return result


def report(only: str | None) -> dict[str, object]:
    used, non_literal = code_strings()
    out: dict[str, object] = {"non_literal": non_literal, "catalogs": {}}
    for lang, catalog in catalogs(only).items():
        missing = sorted(m for m in used if m not in catalog)
        untranslated = sorted(m for m, s in catalog.items() if not s)
        placeholder = sorted(
            m
            for m, s in catalog.items()
            if s and sorted(PLACEHOLDER.findall(m)) != sorted(PLACEHOLDER.findall(s))
        )
        unused = sorted(m for m in catalog if m not in used)
        out["catalogs"][lang] = {  # type: ignore[index]
            "missing": {m: used[m] for m in missing},
            "untranslated": untranslated,
            "placeholder": placeholder,
            "unused": unused,
        }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Report translation gaps.")
    parser.add_argument("--lang", help="only this catalog, e.g. fr")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()
    data = report(args.lang)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for lang, info in data["catalogs"].items():  # type: ignore[union-attr]
            print(f"== {lang}")
            for kind in ("missing", "untranslated", "placeholder", "unused"):
                items = info[kind]
                print(f"  {kind.upper():13} {len(items)}")
                for item in list(items)[:50]:
                    where = (
                        f"   ({', '.join(info[kind][item][:2])})"
                        if kind == "missing"
                        else ""
                    )
                    print(f"      {item!r}{where}")
        non_literal = data["non_literal"]
        print(f"== NON-LITERAL _() calls: {len(non_literal)}")  # type: ignore[arg-type]
        for where in non_literal:  # type: ignore[union-attr]
            print(f"      {where}")
    problems = any(
        info["missing"] or info["untranslated"] or info["placeholder"]
        for info in data["catalogs"].values()  # type: ignore[union-attr]
    )
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
