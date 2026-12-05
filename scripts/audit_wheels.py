"""Which locked packages contain native code, and do they have wheels for a Python?

Usage (from the repo root):

    uv run --no-sync python scripts/audit_wheels.py            # checks 3.15 and 3.16
    uv run --no-sync python scripts/audit_wheels.py 3.17       # any versions

Reads ``uv.lock``. Pure-Python packages (``py3-none-any`` wheels) are skipped.
For every other package it reports, per platform (Windows / Linux / macOS):

- ``exact``: a wheel built for that Python version (``cp315``)
- ``abi3``: a stable-ABI wheel that works on that version and later
- ``any-py``: a platform wheel for any Python version (``py3-none-win_amd64``)
- ``-``: nothing; installing would compile from source (or fail)

Run ``uv tree --invert --package NAME`` to see who pulls a package in, and
``uv tree --no-dev`` to tell runtime dependencies from dev tools.
See ops/upgrade_python.md.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

PLATFORMS = {"win": "win_amd64", "linux": "manylinux", "mac": "macosx"}


def wheel_support(filename: str, version_tag: str) -> str | None:
    """How a wheel file supports ``version_tag`` (e.g. "cp315"), or None."""
    python_tag, abi_tag = filename[:-4].split("-")[-3:-1]
    if python_tag.startswith("py3") and abi_tag == "none":
        return "any-py"
    if python_tag == version_tag and abi_tag in (version_tag, version_tag + "t"):
        return "exact"
    if abi_tag == "abi3" and python_tag.startswith("cp"):
        lowest = int(python_tag.split(".")[0][2:])
        if lowest <= int(version_tag[2:]):
            return "abi3"
    return None


def main(argv: list[str]) -> int:
    versions = argv or ["3.15", "3.16"]
    tags = ["cp" + v.replace(".", "") for v in versions]
    lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))

    header = f"{'package':26} {'version':12}" + "".join(
        f" {v + ' win/linux/mac':28}" for v in versions
    )
    print(header)
    missing = 0
    for pkg in sorted(lock["package"], key=lambda p: p["name"]):
        wheels = [w["url"].rsplit("/", 1)[-1] for w in pkg.get("wheels", [])]
        if not wheels and "sdist" not in pkg:
            continue  # the project itself
        if any(w.endswith("-none-any.whl") for w in wheels):
            continue  # pure Python
        cells = []
        for tag in tags:
            per_platform = []
            for plat in PLATFORMS.values():
                kinds = {
                    wheel_support(w, tag) for w in wheels if plat in w
                } - {None}
                best = next(
                    (k for k in ("exact", "abi3", "any-py") if k in kinds), "-"
                )
                per_platform.append(best)
                missing += best == "-"
            cells.append("/".join(per_platform))
        note = "  (sdist only)" if not wheels else ""
        print(
            f"{pkg['name']:26} {pkg.get('version', ''):12}"
            + "".join(f" {c:28}" for c in cells)
            + note
        )
    print(f"\n{missing} package/platform/version combinations would build from source.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
