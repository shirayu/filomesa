"""Tests for presentation config factory helpers."""

from pathlib import Path

import pytest

from filomesa.presentation import config_factory


def test_create_static_file_paths_prefers_package_dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When package dist exists, it should be selected."""
    package_dir = tmp_path / "pkg"
    package_dir.mkdir()
    (package_dir / "dist").mkdir()
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("filomesa.__file__", str(package_dir / "__init__.py"))

    paths = config_factory.create_static_file_paths()

    assert paths.dist_dir == package_dir / "dist"
    assert paths.index_html == package_dir / "dist" / "index.html"
    assert paths.manifest_json == package_dir / "dist" / "manifest.json"


def test_create_static_file_paths_falls_back_to_parent_dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When package dist is missing and parent dist exists, it should fallback."""
    root_dir = tmp_path / "root"
    package_dir = root_dir / "pkg"
    package_dir.mkdir(parents=True)
    (root_dir / "dist").mkdir()
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("filomesa.__file__", str(package_dir / "__init__.py"))

    paths = config_factory.create_static_file_paths()

    assert paths.dist_dir == root_dir / "dist"
    assert paths.index_html == root_dir / "dist" / "index.html"
    assert paths.manifest_json == root_dir / "dist" / "manifest.json"


def test_create_static_file_paths_uses_package_dist_path_shape_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even when no dist exists, generated paths should remain consistent."""
    package_dir = tmp_path / "pkg"
    package_dir.mkdir()
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("filomesa.__file__", str(package_dir / "__init__.py"))

    paths = config_factory.create_static_file_paths()

    assert paths.dist_dir == package_dir / "dist"
    assert paths.index_html == package_dir / "dist" / "index.html"
    assert paths.manifest_json == package_dir / "dist" / "manifest.json"
