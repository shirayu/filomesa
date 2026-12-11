"""Independent fixtures for the E2E soft-locator test-quality rule."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks
from scripts.packages.test_quality.e2e_soft_locator import run_check


def test_reports_a_count_guarded_return_without_a_fallback(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
def test_locator_search(page) -> None:
    for locator in [page.get_by_text("first"), page.get_by_text("second")]:
        if locator.count() > 0:
            return
""",
    )

    violations = run_check(tmp_path)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e/test_locator_search.py")
    assert "fall through" in violations[0].message


def test_soft_locator_task_is_blocking_after_scenario_receipts_close() -> None:
    tasks = load_flattened_tasks(Path("taskfiles/Taskfile.lint.yml"))

    task = tasks["tests:e2e-soft-locator"]

    assert "ignore_error" not in task
    assert task["desc"].startswith("Fail when")


def test_reports_a_class_based_count_guarded_return_without_a_fallback(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
class TestLocator:
    def test_locator_search(self, page) -> None:
        for locator in [page.get_by_text("first")]:
            if locator.count() > 0:
                return
""",
    )

    violations = run_check(tmp_path)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e/test_locator_search.py")
    assert "fall through" in violations[0].message


def test_reports_an_async_class_based_count_guarded_return_without_a_fallback(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
class TestLocator:
    async def test_locator_search(self, page) -> None:
        for locator in [page.get_by_text("first")]:
            if locator.count() > 0:
                return
""",
    )

    violations = run_check(tmp_path)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e/test_locator_search.py")
    assert "fall through" in violations[0].message


def test_accepts_an_explicit_pytest_failure_after_the_search(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
import pytest

def test_locator_search(page) -> None:
    for locator in [page.get_by_text("first")]:
        if locator.count() > 0:
            return
    pytest.fail("expected locator was not attached")
""",
    )

    assert run_check(tmp_path) == []


def test_accepts_the_owned_safe_helper(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
def test_locator_search(page) -> None:
    for locator in [page.get_by_text("first")]:
        if locator.count() > 0:
            return
    expect_any_attached(page, [], what="a locator")
""",
    )

    assert run_check(tmp_path) == []


def test_accepts_a_reasoned_exemption_on_the_loop(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
def test_optional_locator(page) -> None:
    for locator in [page.get_by_text("optional")]:  # lint: allow-soft-locator - optional telemetry control
        if locator.count() > 0:
            continue
""",
    )

    assert run_check(tmp_path) == []


def test_fails_closed_when_the_e2e_test_directory_is_missing(tmp_path: Path) -> None:
    violations = run_check(tmp_path)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e")
    assert "directory is missing" in violations[0].message


def test_reports_malformed_e2e_test_source(tmp_path: Path) -> None:
    _write_e2e_test(
        tmp_path,
        """
def test_unclosed_locator_search(page) -> None:
    for locator in [page.get_by_text("first")]:
        if locator.count() > 0:
""",
    )

    violations = run_check(tmp_path)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e/test_locator_search.py")
    assert "cannot parse E2E test" in violations[0].message


def _write_e2e_test(root: Path, source: str) -> None:
    path = root / "tests/e2e/test_locator_search.py"
    path.parent.mkdir(parents=True)
    path.write_text(source.lstrip(), encoding="utf-8")
