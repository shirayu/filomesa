"""Shared fixtures for tests/unit/scripts."""

from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent
from typing import Protocol

import pytest


class WriteTaskfile(Protocol):
    def __call__(self, tmp_path: Path, name: str, content: str) -> Path: ...  # pragma: no cover


class WriteJsonPayload(Protocol):
    def __call__(self, path: Path, payload: dict[str, object]) -> None: ...  # pragma: no cover


@pytest.fixture
def write_taskfile() -> WriteTaskfile:
    """Write a dedented Taskfile-shaped YAML file under tmp_path and return its path."""

    def _write(tmp_path: Path, name: str, content: str) -> Path:
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dedent(content))
        return p

    return _write


@pytest.fixture
def tmp_python_file(tmp_path: Path) -> Path:
    """Path to an as-yet-unwritten Python source file under tmp_path."""
    return tmp_path / "test.py"


@pytest.fixture
def write_json_payload() -> WriteJsonPayload:
    """Write a dict payload to path as JSON."""

    def _write(path: Path, payload: dict[str, object]) -> None:
        path.write_text(json.dumps(payload), encoding="utf-8")

    return _write


@pytest.fixture
def tmp_codes_file(tmp_path: Path) -> Path:
    """Path to an as-yet-unwritten error codes Python file under tmp_path."""
    return tmp_path / "codes.py"


@pytest.fixture
def tmp_http_codes_file(tmp_path: Path) -> Path:
    """Path to an as-yet-unwritten HTTP status codes Python file under tmp_path."""
    return tmp_path / "http_codes.py"


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    """Minimal project root with a .github/workflows/ directory for dependency-checker tests."""
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def tmp_project_with_lint_configs(tmp_project: Path) -> Path:
    """Compatibility fixture for dependency-checker tests that need a project root."""
    return tmp_project
