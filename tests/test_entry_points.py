"""Every console script resolves, and every app package runs with ``python -m``."""

from __future__ import annotations

import importlib
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS: dict[str, str] = tomllib.loads(
    (ROOT / "pyproject.toml").read_text(encoding="utf-8")
)["project"]["scripts"]
# Packages that own a console script's main module (safari_shell owns safari-writer).
APP_PACKAGES = sorted(
    {target.split(":")[0].split(".")[0] for target in SCRIPTS.values()}
    - {"safari_shell"}
    | {"safari_writer"}
)


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_console_script_target_exists(name: str) -> None:
    module_name, func_name = SCRIPTS[name].split(":")
    assert callable(getattr(importlib.import_module(module_name), func_name))


@pytest.mark.parametrize("package", APP_PACKAGES)
def test_python_dash_m_runs(package: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", package, "--help"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr[-500:]
    assert "usage" in result.stdout.lower()
