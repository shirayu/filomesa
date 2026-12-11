"""Tests for FileChecker behavior and edge cases."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.aggregate_checker import AggregateChecker
from scripts.packages.architecture_checker.checkers.anemic_model_checker import AnemicDomainModelChecker
from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.checkers.interface_segregation_checker import (
    InterfaceSegregationChecker,
)
from scripts.packages.architecture_checker.checkers.raise_exception_checker import RaiseExceptionChecker
from scripts.packages.architecture_checker.checkers.unit_of_work_checker import UnitOfWorkChecker
from scripts.packages.architecture_checker.file_checker import FileChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DomainModelStatistics, LayerStatistics
from scripts.packages.architecture_checker.models.violations import (
    AnemicDomainModelViolation,
    DependencyViolation,
    RaiseExceptionViolation,
)
from tests.unit.scripts.architecture_checker.file_checker_doubles import (
    DummyChecker,
    DummyInterfaceSegregationChecker,
    DummyRaiseChecker,
    DummyTransactionChecker,
    checker_double,
    dependency_checker,
    typed_transaction_checker,
)


def _make_config(tmp_path: Path) -> ArchitectureConfig:
    backend_root = tmp_path / "backend"
    backend_root.mkdir()
    for layer in ("domain", "usecase", "infrastructure", "presentation"):
        (backend_root / layer).mkdir()
    return ArchitectureConfig.create_clean_architecture(backend_root, "app")


def _layer_stats() -> dict[LayerType, LayerStatistics]:
    return {layer: LayerStatistics() for layer in LayerType}


def test_check_file_skips_non_python(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    file_path = config.backend_root / "domain" / "note.txt"
    file_path.write_text("note", encoding="utf-8")

    violations: list[DependencyViolation] = []
    checker.check_file(
        file_path,
        _layer_stats(),
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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
    assert violations == []


def test_check_file_unknown_layer(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    file_path = tmp_path / "outside.py"
    file_path.write_text("import requests\n", encoding="utf-8")

    violations: list[DependencyViolation] = []
    checker.check_file(
        file_path,
        _layer_stats(),
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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
    assert violations == []


def test_check_file_dependency_violation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _make_config(tmp_path)

    def _is_not_stdlib(_name: str) -> bool:
        return False

    monkeypatch.setattr(
        "scripts.packages.architecture_checker.checkers.base.is_standard_library_cached", _is_not_stdlib
    )
    file_path = config.backend_root / "domain" / "model.py"
    file_path.write_text("import requests\n", encoding="utf-8")

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    violations: list[DependencyViolation] = []
    layer_stats = _layer_stats()

    checker.check_file(
        file_path,
        layer_stats,
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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

    assert len(violations) == 1
    assert layer_stats[LayerType.DOMAIN].violations == 1


def test_check_file_handles_parse_error(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "domain" / "broken.py"
    file_path.write_text("def broken(:\n", encoding="utf-8")

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    violations: list[DependencyViolation] = []

    checker.check_file(
        file_path,
        _layer_stats(),
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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
    assert violations == []


def test_check_file_handles_unicode_decode_error(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "domain" / "binary.py"
    file_path.write_bytes(b"\xff\xfe")

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    violations: list[DependencyViolation] = []

    checker.check_file(
        file_path,
        _layer_stats(),
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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
    assert violations == []


def test_check_file_handles_open_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "domain" / "error.py"
    file_path.write_text("import os\n", encoding="utf-8")

    def _raise(*_args: object, **_kwargs: object) -> object:
        raise OSError("boom")

    monkeypatch.setattr("builtins.open", _raise)

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    assert checker._parse_file(file_path) is None


def test_check_file_layer_stats_missing_entry(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "domain" / "model.py"
    file_path.write_text("import os\n", encoding="utf-8")

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    violations: list[DependencyViolation] = []
    layer_stats: dict[LayerType, LayerStatistics] = {}

    checker.check_file(
        file_path,
        layer_stats,
        violations,
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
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
    assert violations == []


def test_usecase_triggers_uow_and_isp_checks(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "usecase" / "service.py"
    file_path.write_text("import os\n", encoding="utf-8")

    transaction_checker = DummyTransactionChecker()
    uow_checker = DummyChecker()
    isp_checker = DummyInterfaceSegregationChecker()
    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )

    checker.check_file(
        file_path,
        _layer_stats(),
        [],
        typed_transaction_checker(transaction_checker),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, uow_checker),
        checker_double(InterfaceSegregationChecker, isp_checker),
        None,
        [],
        [],
        [],
        [],
        [],
        [],
        DomainModelStatistics(),
    )

    assert transaction_checker.called is True
    assert uow_checker.called is True
    assert isp_checker.called is True


def test_infrastructure_repository_triggers_transaction_and_aggregate(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    repo_dir = config.backend_root / "infrastructure" / "repositories"
    repo_dir.mkdir(parents=True)
    file_path = repo_dir / "repo.py"
    file_path.write_text("import os\n", encoding="utf-8")

    transaction_checker = DummyTransactionChecker()
    aggregate_checker = DummyChecker()

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    checker.check_file(
        file_path,
        _layer_stats(),
        [],
        typed_transaction_checker(transaction_checker),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        checker_double(AggregateChecker, aggregate_checker),
        checker_double(UnitOfWorkChecker, DummyChecker()),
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

    assert transaction_checker.called is True
    assert aggregate_checker.called is True


def test_domain_service_triggers_isp_usage(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    service_dir = config.backend_root / "domain" / "services"
    service_dir.mkdir(parents=True)
    file_path = service_dir / "service.py"
    file_path.write_text("import os\n", encoding="utf-8")

    isp_checker = DummyInterfaceSegregationChecker()
    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    checker.check_file(
        file_path,
        _layer_stats(),
        [],
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
        isp_checker,
        None,
        [],
        [],
        [],
        [],
        [],
        [],
        DomainModelStatistics(),
    )

    assert isp_checker.called is True


def test_domain_entity_triggers_anemic_checks(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    entity_dir = config.backend_root / "domain" / "entities"
    entity_dir.mkdir(parents=True)
    file_path = entity_dir / "entity.py"
    file_path.write_text(
        "class Entity:\n    value: int = 1\n    def business(self) -> None:\n        return None\n",
        encoding="utf-8",
    )

    anemic_checker = AnemicDomainModelChecker(tmp_path, anemic_threshold=1)
    anemic_violations: list[AnemicDomainModelViolation] = []
    domain_stats = DomainModelStatistics()

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    checker.check_file(
        file_path,
        _layer_stats(),
        [],
        typed_transaction_checker(),
        anemic_checker,
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
        None,
        None,
        [],
        anemic_violations,
        [],
        [],
        [],
        [],
        domain_stats,
    )

    assert anemic_violations
    assert domain_stats.anemic_entities == 1


def test_raise_checker_collects_violations(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    file_path = config.backend_root / "domain" / "model.py"
    file_path.write_text("import os\n", encoding="utf-8")

    raise_checker = DummyRaiseChecker()
    raise_checker._violations = [
        RaiseExceptionViolation(
            file_path=file_path,
            line_num=1,
            exception_type="ValueError",
            code="raise ValueError",
            reason="fixture violation",
        )
    ]
    raise_violations: list[RaiseExceptionViolation] = []

    checker = FileChecker(
        tmp_path,
        BaseChecker(config),
        dependency_checker(),
        logging.getLogger("test"),
    )
    checker.check_file(
        file_path,
        _layer_stats(),
        [],
        typed_transaction_checker(),
        checker_double(AnemicDomainModelChecker, DummyChecker()),
        None,
        checker_double(UnitOfWorkChecker, DummyChecker()),
        None,
        checker_double(RaiseExceptionChecker, raise_checker),
        [],
        [],
        [],
        [],
        [],
        raise_violations,
        DomainModelStatistics(),
    )

    assert raise_checker.called is True
    assert raise_violations == raise_checker._violations
