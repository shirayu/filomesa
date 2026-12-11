"""Tests for architecture checker CLI utilities."""

from __future__ import annotations

import io
import logging
from argparse import Namespace
from pathlib import Path

import pytest
from rich.console import Console

import scripts.packages.architecture_checker.cli as cli
from scripts.packages.architecture_checker.checker_facade import ArchitectureDependencyChecker
from tests.factories import make_typed_double


class _DummyViolation:
    def __init__(self, is_excluded: bool = False) -> None:
        self.is_excluded = is_excluded


class _DummyChecker:
    def __init__(self, missing: list[str] | None = None) -> None:
        self._missing = missing or []
        self.violations: list[object] = []
        self.test_violations: list[object] = []
        self.transaction_violations: list[object] = []
        self.uow_usage_violations: list[object] = []
        self.anemic_violations: list[object] = []
        self.aggregate_violations: list[object] = []
        self.uow_violations: list[object] = []
        self.raise_violations: list[object] = []
        self.isp_violations: list[_DummyViolation] = []
        self.unused_repo_violations: list[object] = []
        self.test_config_called = False
        self.check_test_called = False

    def validate_directory_structure(self) -> list[str]:
        return self._missing

    def check_all_files(self) -> None:
        return None

    def setup_test_config(
        self,
        tests_path: Path,
        domain: str,
        usecase: str,
        infrastructure: str,
        presentation: str,
        application: str | None,
    ) -> None:
        self.test_config_called = True

    def validate_test_directory_structure(self) -> list[str]:
        return self._missing

    def check_all_test_files(self) -> None:
        self.check_test_called = True

    def format_violations(self) -> str:
        return "formatted"


def _logger() -> logging.Logger:
    return logging.getLogger("test")


def _typed_checker(checker: _DummyChecker) -> ArchitectureDependencyChecker:
    return make_typed_double(
        ArchitectureDependencyChecker,
        validate_directory_structure=checker.validate_directory_structure,
        check_all_files=checker.check_all_files,
        setup_test_config=checker.setup_test_config,
        validate_test_directory_structure=checker.validate_test_directory_structure,
        check_all_test_files=checker.check_all_test_files,
        format_violations=checker.format_violations,
        violations=checker.violations,
        test_violations=checker.test_violations,
        transaction_violations=checker.transaction_violations,
        uow_usage_violations=checker.uow_usage_violations,
        anemic_violations=checker.anemic_violations,
        aggregate_violations=checker.aggregate_violations,
        uow_violations=checker.uow_violations,
        raise_violations=checker.raise_violations,
        isp_violations=checker.isp_violations,
        unused_repo_violations=checker.unused_repo_violations,
    )


def test_create_argument_parser_defaults(tmp_path: Path) -> None:
    parser = cli.create_argument_parser()
    args = parser.parse_args([str(tmp_path), "pkg"])

    assert args.domain == "domain"
    assert args.usecase == "usecase"
    assert args.infrastructure == "infrastructure"
    assert args.presentation == "presentation"
    assert args.application is None
    assert args.tests is None
    assert args.anemic_threshold == 1
    assert args.check_interface_segregation is False
    assert args.isp_threshold == 30.0
    assert args.isp_exclude == []
    assert args.verbose is False


def test_setup_logging_verbose() -> None:
    console, logger = cli.setup_logging(verbose=True)
    assert isinstance(console, Console)
    assert logger.name == cli.__name__


def test_check_main_code_exits_on_missing_dirs() -> None:
    checker = _DummyChecker(missing=["domain"])
    with pytest.raises(SystemExit):
        cli.check_main_code(_typed_checker(checker), _logger())


def test_check_main_code_runs_when_ok() -> None:
    checker = _DummyChecker()
    cli.check_main_code(_typed_checker(checker), _logger())


def test_check_test_code_skips_missing_path(tmp_path: Path) -> None:
    checker = _DummyChecker()
    missing = tmp_path / "tests"
    args = Namespace(
        domain="domain",
        usecase="usecase",
        infrastructure="infrastructure",
        presentation="presentation",
        application=None,
    )
    cli.check_test_code(_typed_checker(checker), missing, args, _logger())
    assert checker.check_test_called is False


def test_check_test_code_skips_non_dir(tmp_path: Path) -> None:
    checker = _DummyChecker()
    file_path = tmp_path / "tests.txt"
    file_path.write_text("nope")
    args = Namespace(
        domain="domain",
        usecase="usecase",
        infrastructure="infrastructure",
        presentation="presentation",
        application=None,
    )
    cli.check_test_code(_typed_checker(checker), file_path, args, _logger())
    assert checker.check_test_called is False


def test_check_test_code_runs(tmp_path: Path) -> None:
    checker = _DummyChecker()
    tests_path = tmp_path / "tests"
    tests_path.mkdir()
    args = Namespace(
        domain="domain",
        usecase="usecase",
        infrastructure="infrastructure",
        presentation="presentation",
        application=None,
    )

    cli.check_test_code(_typed_checker(checker), tests_path, args, _logger())

    assert checker.test_config_called is True
    assert checker.check_test_called is True


def test_check_test_code_exits_on_missing_structure(tmp_path: Path) -> None:
    checker = _DummyChecker(missing=["unit/domain"])
    tests_path = tmp_path / "tests"
    tests_path.mkdir()
    args = Namespace(
        domain="domain",
        usecase="usecase",
        infrastructure="infrastructure",
        presentation="presentation",
        application=None,
    )

    with pytest.raises(SystemExit):
        cli.check_test_code(_typed_checker(checker), tests_path, args, _logger())


def test_report_violations_handles_non_blocking_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    checker = _DummyChecker()
    checker.violations = [object()]
    checker.isp_violations = [_DummyViolation(is_excluded=False)]

    fake_out = io.StringIO()
    monkeypatch.setattr(cli.sys, "stdout", fake_out)

    code = cli.report_violations(_typed_checker(checker), _logger())
    assert code == 1


def test_report_violations_no_issues(monkeypatch: pytest.MonkeyPatch) -> None:
    checker = _DummyChecker()
    checker.isp_violations = [_DummyViolation(is_excluded=True)]

    def _set_blocking(_fd: int, _blocking: bool) -> None:
        return None

    monkeypatch.setattr(cli.os, "set_blocking", _set_blocking)

    code = cli.report_violations(_typed_checker(checker), _logger())
    assert code == 0


def test_main_runs_happy_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    backend = tmp_path / "backend"
    backend.mkdir()
    tests_path = tmp_path / "tests"
    tests_path.mkdir()

    namespace = Namespace(
        backend_path=backend,
        package_name="pkg",
        domain="domain",
        usecase="usecase",
        infrastructure="infrastructure",
        presentation="presentation",
        application=None,
        tests=tests_path,
        anemic_threshold=1,
        aggregate_config=None,
        raise_config=None,
        isp_threshold=30.0,
        check_interface_segregation=False,
        isp_exclude=[],
        verbose=False,
    )

    dummy_checker = _DummyChecker()

    def _setup_logging(_verbose: bool) -> tuple[None, logging.Logger]:
        return None, _logger()

    def _noop(*_args: object, **_kwargs: object) -> None:
        return None

    def _return_zero(*_args: object, **_kwargs: object) -> int:
        return 0

    def _create_with_config(*_args: object, **_kwargs: object) -> _DummyChecker:
        return dummy_checker

    class _Parser:
        def parse_args(self) -> Namespace:
            return namespace

    monkeypatch.setattr(cli, "setup_logging", _setup_logging)
    monkeypatch.setattr(cli, "validate_backend_directory", _noop)
    monkeypatch.setattr(cli, "load_aggregate_config", _noop)
    monkeypatch.setattr(cli, "load_raise_config", _noop)
    monkeypatch.setattr(cli.ArchitectureDependencyChecker, "create_with_config", _create_with_config)
    monkeypatch.setattr(cli, "check_main_code", _noop)
    monkeypatch.setattr(cli, "check_test_code", _noop)
    monkeypatch.setattr(cli, "report_violations", _return_zero)
    monkeypatch.setattr(cli, "create_argument_parser", lambda: _Parser())

    assert cli.main() == 0
