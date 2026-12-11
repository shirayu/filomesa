"""Tests for BaseChecker utilities."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType


def _make_config(tmp_path: Path) -> ArchitectureConfig:
    backend_root = tmp_path / "backend"
    backend_root.mkdir()
    for layer in ("domain", "usecase", "infrastructure", "presentation"):
        (backend_root / layer).mkdir()
    return ArchitectureConfig.create_clean_architecture(backend_root, "app")


def test_get_layer_from_path(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = BaseChecker(config)
    file_path = config.layers[LayerType.DOMAIN].path / "model.py"

    assert checker.get_layer_from_path(file_path) == LayerType.DOMAIN
    assert checker.get_layer_from_path(tmp_path / "outside.py") == LayerType.UNKNOWN


def test_get_layer_from_path_handles_exception(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = BaseChecker(config)

    class _BadLayers:
        def items(self) -> list[tuple[str, str]]:
            raise RuntimeError("boom")

    checker.config = ArchitectureConfig.model_construct(
        backend_root=tmp_path,
        package_name="app",
        layers=_BadLayers(),
    )

    assert checker.get_layer_from_path(tmp_path / "file.py") == LayerType.UNKNOWN


def test_count_lines_of_code_ignores_comments() -> None:
    config = ArchitectureConfig.create_clean_architecture(Path("/nonexistent"), "app")
    checker = BaseChecker(config)
    content = "line\n\n# comment\n  # indented\ncode\n"
    assert checker.count_lines_of_code(content) == 2


def test_get_imported_layer_backend_and_external(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = BaseChecker(config)

    assert checker.get_imported_layer("app.domain.models") == LayerType.DOMAIN
    assert checker.get_imported_layer("app.unknown.module") == LayerType.UNKNOWN

    def _is_stdlib(_name: str) -> bool:
        return True

    monkeypatch.setattr("scripts.packages.architecture_checker.checkers.base.is_standard_library_cached", _is_stdlib)
    assert checker.get_imported_layer("os") == LayerType.STANDARD_LIBRARY

    def _is_not_stdlib(_name: str) -> bool:
        return False

    monkeypatch.setattr(
        "scripts.packages.architecture_checker.checkers.base.is_standard_library_cached", _is_not_stdlib
    )
    assert checker.get_imported_layer("requests") == LayerType.EXTERNAL


def test_get_imported_layer_unknown_backend_layer(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = BaseChecker(config)

    assert checker.get_imported_layer("app.foo.module") == LayerType.UNKNOWN


def test_extract_imports_from_ast() -> None:
    tree = ast.parse("import os\nfrom app.domain import models\n")
    config = ArchitectureConfig.create_clean_architecture(Path("/nonexistent"), "app")
    checker = BaseChecker(config)

    imports = checker.extract_imports_from_ast(tree)
    assert (1, "os") in imports
    assert (2, "app.domain") in imports
