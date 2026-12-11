"""Shared regression cases for checker file-error and violation formatting behavior."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

import pytest
from pydantic import BaseModel, ConfigDict

from scripts.lint.py.providers import check_raw_provider_async_for
from scripts.lint.py.repo import check_forbidden_delete_false_tempfile
from scripts.lint.py.tests import check_hardcoded_tmp_path


class HasMessage(Protocol):
    message: str


class FileErrorCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    check_file: Callable[[Path], Sequence[HasMessage]]
    path_name: str
    source: str | None


class ViolationFormatCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    create_violation: Callable[[], object]
    expected: str


FILE_ERROR_CASES = (
    FileErrorCase(
        case_id="forbidden-delete-false-tempfile-unreadable-file",
        check_file=check_forbidden_delete_false_tempfile.check_file,
        path_name="nonexistent.py",
        source=None,
    ),
    FileErrorCase(
        case_id="forbidden-delete-false-tempfile-syntax-error",
        check_file=check_forbidden_delete_false_tempfile.check_file,
        path_name="broken.py",
        source="def (:\n",
    ),
    FileErrorCase(
        case_id="hardcoded-tmp-path-unreadable-file",
        check_file=check_hardcoded_tmp_path.check_file,
        path_name="nonexistent.py",
        source=None,
    ),
    FileErrorCase(
        case_id="hardcoded-tmp-path-syntax-error",
        check_file=check_hardcoded_tmp_path.check_file,
        path_name="broken.py",
        source="def (:\n",
    ),
    FileErrorCase(
        case_id="raw-provider-async-for-unreadable-file",
        check_file=check_raw_provider_async_for.check_file,
        path_name="nonexistent.py",
        source=None,
    ),
    FileErrorCase(
        case_id="raw-provider-async-for-syntax-error",
        check_file=check_raw_provider_async_for.check_file,
        path_name="broken.py",
        source="def (:\n",
    ),
)

VIOLATION_FORMAT_CASES = (
    ViolationFormatCase(
        case_id="forbidden-delete-false-tempfile-str-format",
        create_violation=lambda: check_forbidden_delete_false_tempfile.Violation(
            path=Path("a/b.py"), line=10, column=4, message="bad"
        ),
        expected="a/b.py:10:4 bad",
    ),
    ViolationFormatCase(
        case_id="hardcoded-tmp-path-str-format",
        create_violation=lambda: check_hardcoded_tmp_path.Violation(
            path=Path("a/b.py"), line=10, column=4, message="bad"
        ),
        expected="a/b.py:10:4 bad",
    ),
    ViolationFormatCase(
        case_id="raw-provider-async-for-str-format",
        create_violation=lambda: check_raw_provider_async_for.Violation(
            path=Path("a/b.py"), line=10, column=4, message="bad"
        ),
        expected="a/b.py:10:4 bad",
    ),
)

EXPECTED_FILE_ERROR_CASE_IDS = frozenset(
    {
        "forbidden-delete-false-tempfile-unreadable-file",
        "forbidden-delete-false-tempfile-syntax-error",
        "hardcoded-tmp-path-unreadable-file",
        "hardcoded-tmp-path-syntax-error",
        "raw-provider-async-for-unreadable-file",
        "raw-provider-async-for-syntax-error",
    }
)
EXPECTED_VIOLATION_FORMAT_CASE_IDS = frozenset(
    {
        "forbidden-delete-false-tempfile-str-format",
        "hardcoded-tmp-path-str-format",
        "raw-provider-async-for-str-format",
    }
)


def test_common_checker_case_inventory_is_closed() -> None:
    """Keep the fixed duplicate-cluster inventory explicit and independently owned."""
    assert {case.case_id for case in FILE_ERROR_CASES} == EXPECTED_FILE_ERROR_CASE_IDS
    assert {case.case_id for case in VIOLATION_FORMAT_CASES} == EXPECTED_VIOLATION_FORMAT_CASE_IDS


@pytest.mark.parametrize("case", FILE_ERROR_CASES, ids=lambda case: case.case_id)
def test_check_file_reports_file_errors(case: FileErrorCase, tmp_path: Path) -> None:
    path = tmp_path / case.path_name
    if case.source is not None:
        path.write_text(case.source, encoding="utf-8")

    violations = case.check_file(path)

    assert len(violations) == 1
    assert "failed to inspect file" in violations[0].message


@pytest.mark.parametrize("case", VIOLATION_FORMAT_CASES, ids=lambda case: case.case_id)
def test_violation_string_format(case: ViolationFormatCase) -> None:
    assert str(case.create_violation()) == case.expected
