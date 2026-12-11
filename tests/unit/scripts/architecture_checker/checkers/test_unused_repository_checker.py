"""Tests for repository interface registration checker."""

from pathlib import Path

from scripts.packages.architecture_checker.checkers.unused_repository_checker import UnusedRepositoryChecker
from scripts.packages.architecture_checker.models.violations import RepositoryInterfaceRegistrationIssue


def _write_py(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run_checker(tmp_path: Path) -> UnusedRepositoryChecker:
    domain_path = tmp_path / "filomesa" / "domain"
    checker = UnusedRepositoryChecker(tmp_path, domain_path)
    checker.check()
    return checker


def _write_uow(tmp_path: Path, return_type: str | None = None) -> None:
    body = "    def commit(self) -> None: ...\n"
    if return_type:
        body = f"    @property\n    def repo(self) -> {return_type}: ...\n"
    _write_py(
        tmp_path / "filomesa" / "domain" / "repositories" / "unit_of_work.py",
        f"""\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
{body}""",
    )


def _write_repo(tmp_path: Path, marker: str = "") -> None:
    _write_py(
        tmp_path / "filomesa" / "domain" / "repositories" / "example_repository.py",
        f"""\
from typing import Protocol

{marker}class ExampleRepositoryInterface(Protocol):
    def get(self) -> None: ...
""",
    )


def test_uow_registered_repository_is_valid(tmp_path: Path) -> None:
    _write_uow(tmp_path, "ExampleRepositoryInterface")
    _write_repo(tmp_path)

    checker = _run_checker(tmp_path)

    assert checker.get_violations() == []


def test_uow_exempt_repository_is_valid(tmp_path: Path) -> None:
    _write_uow(tmp_path)
    _write_repo(tmp_path, "# lint: uow-exempt - file-system backed\n")

    checker = _run_checker(tmp_path)

    assert checker.get_violations() == []


def test_repository_cannot_be_uow_registered_and_exempt(tmp_path: Path) -> None:
    _write_uow(tmp_path, "ExampleRepositoryInterface")
    _write_repo(tmp_path, "# lint: uow-exempt - file-system backed\n")

    checker = _run_checker(tmp_path)

    violations = checker.get_violations()
    assert len(violations) == 1
    assert violations[0].interface_name == "ExampleRepositoryInterface"
    assert violations[0].issue == RepositoryInterfaceRegistrationIssue.DUAL_REGISTERED_AND_EXEMPT
    assert "both registered" in violations[0].reason


def test_repository_must_be_uow_registered_or_exempt(tmp_path: Path) -> None:
    _write_uow(tmp_path)
    _write_repo(tmp_path)

    checker = _run_checker(tmp_path)

    violations = checker.get_violations()
    assert len(violations) == 1
    assert violations[0].interface_name == "ExampleRepositoryInterface"
    assert violations[0].issue == RepositoryInterfaceRegistrationIssue.UNREGISTERED
    assert "not registered" in violations[0].reason
