"""Independent fixtures for the Python assertion-quality rules."""

from pathlib import Path

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks
from scripts.packages.test_quality.assertion_present import run_check as assertion_present_check
from scripts.packages.test_quality.trivial_assert import run_check as trivial_assert_check

PROMOTED_ASSERTION_TASKS = frozenset(
    {
        "tests:trivial-assert",
        "tests:trivial-assert:ts",
        "tests:assertion-present",
    }
)


def _write_test(root: Path, source: str) -> None:
    tests_dir = root / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_assertions.py").write_text(source, encoding="utf-8")


def test_assertion_quality_tasks_are_blocking_after_inventory_closure() -> None:
    taskfile_path = Path("taskfiles/Taskfile.lint.yml")
    tasks = load_flattened_tasks(taskfile_path)

    assert all("ignore_error" not in tasks[task_name] for task_name in PROMOTED_ASSERTION_TASKS)


def test_trivial_assert_reports_true_and_one_but_honors_exemption(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
def test_true():
    assert True

def test_one():
    assert 1

def test_exempt():
    assert True  # lint: allow-trivial-assert - documents a deliberately inert branch

def test_meaningful():
    assert result == expected
""",
    )

    violations = trivial_assert_check(tmp_path)

    assert [(issue.line, issue.message) for issue in violations] == [
        (3, "test assertion is always true"),
        (6, "test assertion is always true"),
    ]


def test_assertion_present_reports_noop_only_and_honors_exemption(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
import pytest

@pytest.fixture
def test_client():
    return object()

@pytest.mark.skip(reason="handled by skip audit")
def test_skipped():
    pass

def test_no_assert():
    value = make_value()

def test_exempt():  # lint: allow-no-assert - setup-only compatibility test
    value = make_value()

def test_helpers_are_assertions(mock):
    mock.assert_called_once()
    verify_response()

def test_pytest_context_is_assertion():
    with pytest.raises(ValueError):
        raise ValueError()

def test_trivial_only_is_not_meaningful():
    assert True
""",
    )

    violations = assertion_present_check(tmp_path)

    assert [(issue.line, issue.message) for issue in violations] == [
        (12, "test has no meaningful assertion"),
        (26, "test has no meaningful assertion"),
    ]


def test_assertion_present_does_not_count_nested_callable_assertions(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
def test_no_observation():
    def ignored_helper():
        assert False

    lambda: False
    value = make_value()
""",
    )

    violations = assertion_present_check(tmp_path)

    assert [(issue.line, issue.message) for issue in violations] == [(2, "test has no meaningful assertion")]


def test_assertion_present_counts_a_class_definition_assertion(tmp_path: Path) -> None:
    _write_test(
        tmp_path,
        """
CHECK = True

def test_class_assertion():
    class DefinedDuringTest:
        assert CHECK
""",
    )

    assert assertion_present_check(tmp_path) == []
