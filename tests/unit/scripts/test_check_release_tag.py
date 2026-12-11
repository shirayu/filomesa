"""Tests for scripts/lint/py/repo/check_release_tag.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Protocol, runtime_checkable

import pytest


@runtime_checkable
class ReleaseTagModule(Protocol):
    def run_check(self, pyproject_path: Path, tag: str | None) -> str | None: ...  # pragma: no cover


@pytest.fixture(scope="module")
def release_tag_module() -> ReleaseTagModule:
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "lint" / "py" / "repo" / "check_release_tag.py"
    spec = importlib.util.spec_from_file_location("check_release_tag", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert isinstance(module, ReleaseTagModule)
    return module


def _pyproject(tmp_path: Path, version: str | None) -> Path:
    path = tmp_path / "pyproject.toml"
    body = '[project]\nname = "app"\n'
    if version is not None:
        body += f'version = "{version}"\n'
    path.write_text(body, encoding="utf-8")
    return path


def test_matching_tag_passes(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    assert release_tag_module.run_check(_pyproject(tmp_path, "2026.12.11.1"), "2026.12.11.1") is None


def test_without_tag_accepts_canonical_version(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    assert release_tag_module.run_check(_pyproject(tmp_path, "2026.12.11.1"), None) is None


def test_v_prefixed_tag_is_rejected(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    issue = release_tag_module.run_check(_pyproject(tmp_path, "2026.12.11.1"), "v2026.12.11.1")
    assert issue is not None
    assert "v2026.12.11.1" in issue


def test_zero_padded_tag_is_rejected(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    assert release_tag_module.run_check(_pyproject(tmp_path, "2026.12.1.1"), "2026.12.01.1") is not None


def test_mismatched_tag_is_rejected(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    issue = release_tag_module.run_check(_pyproject(tmp_path, "2026.12.11.1"), "2026.12.11.2")
    assert issue is not None
    assert "2026.12.11.2" in issue
    assert "2026.12.11.1" in issue


def test_non_canonical_project_version_is_rejected(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    assert release_tag_module.run_check(_pyproject(tmp_path, "1.2.3"), None) is not None


def test_missing_project_version_is_rejected(release_tag_module: ReleaseTagModule, tmp_path: Path) -> None:
    assert release_tag_module.run_check(_pyproject(tmp_path, None), None) is not None
