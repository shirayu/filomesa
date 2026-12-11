"""Tests for CoreChecker flows."""

from __future__ import annotations

import logging
from pathlib import Path

from scripts.packages.architecture_checker.checker_core import CoreChecker
from scripts.packages.architecture_checker.checkers.anemic_model_checker import AnemicDomainModelChecker
from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.checkers.dependency_checker import DependencyChecker
from scripts.packages.architecture_checker.checkers.transaction_checker import TransactionPatternChecker
from scripts.packages.architecture_checker.checkers.unit_of_work_checker import UnitOfWorkChecker
from scripts.packages.architecture_checker.file_checker import FileChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DomainModelStatistics, LayerStatistics
from tests.factories import make_typed_double


class _DummyDependencyChecker:
    def is_violation(self, _from: LayerType, _to: LayerType) -> bool:
        return False


class _DummyFileChecker:
    def __init__(self) -> None:
        self.checked: list[Path] = []

    def check_file(self, file_path: Path, *_args: object, **_kwargs: object) -> None:
        self.checked.append(file_path)


def _make_config(tmp_path: Path) -> ArchitectureConfig:
    backend_root = tmp_path / "backend"
    backend_root.mkdir()
    for layer in ("domain", "usecase", "infrastructure", "presentation"):
        (backend_root / layer).mkdir()
    return ArchitectureConfig.create_clean_architecture(backend_root, "app")


def _layer_stats() -> dict[LayerType, LayerStatistics]:
    return {layer: LayerStatistics() for layer in LayerType}


def _dependency_checker() -> DependencyChecker:
    return make_typed_double(DependencyChecker, is_violation=_DummyDependencyChecker().is_violation)


def _empty_checker[CheckerT](spec: type[CheckerT]) -> CheckerT:
    return make_typed_double(spec)


def test_validate_directory_structure_missing_subdirs(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    core = CoreChecker(
        config.backend_root,
        BaseChecker(config),
        _dependency_checker(),
        logging.getLogger("test"),
    )

    missing = core.validate_directory_structure(config)
    assert any("Required subdirectory" in item for item in missing)


def test_validate_directory_structure_missing_layer_dir(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    missing_layer = config.layers[LayerType.PRESENTATION].path
    missing_layer.rmdir()

    core = CoreChecker(
        config.backend_root,
        BaseChecker(config),
        _dependency_checker(),
        logging.getLogger("test"),
    )

    missing = core.validate_directory_structure(config)
    assert f"Layer directory: {missing_layer}" in missing


def test_validate_directory_structure_unauthorized_items(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    (config.backend_root / "extra").mkdir()
    (config.backend_root / "notes.txt").write_text("hi", encoding="utf-8")

    core = CoreChecker(
        config.backend_root,
        BaseChecker(config),
        _dependency_checker(),
        logging.getLogger("test"),
    )

    missing = core.validate_directory_structure(config)
    assert "Unauthorized item found: extra" in missing
    assert "Unauthorized item found: notes.txt" in missing


def test_check_all_files_skips_init_and_missing_layers(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    domain_dir = config.layers[LayerType.DOMAIN].path
    (domain_dir / "__init__.py").write_text("", encoding="utf-8")
    target = domain_dir / "model.py"
    target.write_text("import os\n", encoding="utf-8")

    # Remove a layer directory to exercise warning path
    config.layers[LayerType.PRESENTATION].path.rmdir()

    core = CoreChecker(
        config.backend_root,
        BaseChecker(config),
        _dependency_checker(),
        logging.getLogger("test"),
    )
    dummy_file_checker = _DummyFileChecker()
    core.file_checker = make_typed_double(FileChecker, check_file=dummy_file_checker.check_file)

    layer_stats = _layer_stats()
    layer_stats[LayerType.DOMAIN].dependencies.domain = 1

    core.check_all_files(
        config,
        layer_stats,
        [],
        _empty_checker(TransactionPatternChecker),
        _empty_checker(AnemicDomainModelChecker),
        None,
        _empty_checker(UnitOfWorkChecker),
        None,
        None,
        [],
        [],
        [],
        [],
        [],
        [],
        DomainModelStatistics(),
    )

    assert dummy_file_checker.checked == [target]
