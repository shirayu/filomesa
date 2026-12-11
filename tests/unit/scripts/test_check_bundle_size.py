"""Tests for scripts/lint/py/repo/check_bundle_size.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Protocol, runtime_checkable

import pytest


@runtime_checkable
class BundleModule(Protocol):
    def check_bundle_sizes(self, assets_dir: Path, max_size_kb: int) -> int: ...  # pragma: no cover

    def main(self) -> int: ...  # pragma: no cover


@pytest.fixture(scope="module")
def bundle_module() -> BundleModule:
    """Load scripts/lint/py/repo/check_bundle_size.py as a module."""
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "lint" / "py" / "repo" / "check_bundle_size.py"
    spec = importlib.util.spec_from_file_location("check_bundle_size", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert isinstance(module, BundleModule)
    return module


def _write_js(path: Path, size_bytes: int) -> None:
    path.write_bytes(b"a" * size_bytes)


def test_missing_directory_fails(bundle_module: BundleModule, capsys: pytest.CaptureFixture[str]) -> None:
    missing_dir = Path(__file__).resolve().parent / "does_not_exist"
    result = bundle_module.check_bundle_sizes(missing_dir, 10)
    captured = capsys.readouterr()
    assert result == 1
    assert "directory not found" in captured.out
    assert "cannot check bundle sizes" in captured.out


def test_no_js_files_fails(bundle_module: BundleModule, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "note.txt").write_text("ok", encoding="utf-8")
    result = bundle_module.check_bundle_sizes(tmp_path, 10)
    captured = capsys.readouterr()
    assert result == 1
    assert "No JavaScript files found" in captured.out


def test_all_bundles_under_limit(
    bundle_module: BundleModule,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write_js(tmp_path / "app.js", 900)
    result = bundle_module.check_bundle_sizes(tmp_path, 1)
    captured = capsys.readouterr()
    assert result == 0
    assert "All application bundles are under" in captured.out


def test_bundle_over_limit(
    bundle_module: BundleModule,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write_js(tmp_path / "app.js", 2048)
    result = bundle_module.check_bundle_sizes(tmp_path, 1)
    captured = capsys.readouterr()
    assert result == 1
    assert "exceeds 1 KB limit" in captured.out
    assert "Some application bundles exceed 1 KB" in captured.out


def test_main_parses_args(bundle_module: BundleModule, tmp_path: Path) -> None:
    _write_js(tmp_path / "app.js", 900)
    argv = [
        "check_bundle_size.py",
        "--dir",
        str(tmp_path),
        "--max-size",
        "1",
    ]
    original_argv = sys.argv
    try:
        sys.argv = argv
        result = bundle_module.main()
    finally:
        sys.argv = original_argv
    assert result == 0
