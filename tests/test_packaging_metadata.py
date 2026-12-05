"""Tests for published packaging metadata."""

from __future__ import annotations

import tomllib
from pathlib import Path


def test_pyproject_targets_python_315_only() -> None:
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    project = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))["project"]
    dependencies = project["dependencies"]

    assert project["requires-python"] == ">=3.15"
    assert "Pillow>=12.0.0" in dependencies
    assert not any(dependency.startswith("term-image") for dependency in dependencies)
