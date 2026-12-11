"""Tests for scripts.packages.test_quality.repo_root."""

from __future__ import annotations

from scripts.packages.test_quality.repo_root import repo_root


def test_repo_root_is_the_directory_containing_scripts() -> None:
    root = repo_root()

    assert (root / "scripts").is_dir()
    assert (root / "scripts" / "packages" / "test_quality").is_dir()
