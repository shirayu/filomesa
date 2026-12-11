"""Tests for the timing-dependence test-quality checker."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks
from scripts.packages.test_quality.time_dependence import run_check

PROMOTED_TIME_DEPENDENCE_TASKS = frozenset({"tests:time-dependence"})


def _write_test(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "test_subject.py"
    path.write_text(source, encoding="utf-8")
    return path


def test_time_dependence_task_is_blocking_after_inventory_closure() -> None:
    taskfile_path = Path("taskfiles/Taskfile.lint.yml")
    tasks = load_flattened_tasks(taskfile_path)

    assert all("ignore_error" not in tasks[task_name] for task_name in PROMOTED_TIME_DEPENDENCE_TASKS)


def test_detects_positive_literal_sleep_and_ignores_zero_or_dynamic_sleep(tmp_path: Path) -> None:
    path = _write_test(
        tmp_path,
        """import asyncio
import time

async def test_subject() -> None:
    time.sleep(0.1)
    await asyncio.sleep(0.2)
    time.sleep(0)
    delay = 0.1
    time.sleep(delay)
""",
    )

    violations = run_check(path)

    assert [(violation.line, violation.message) for violation in violations] == [
        (5, "real sleep with a positive literal; use controlled time or add allow-real-sleep with a reason"),
        (6, "real sleep with a positive literal; use controlled time or add allow-real-sleep with a reason"),
    ]


def test_detects_elapsed_and_duration_threshold_assertions(tmp_path: Path) -> None:
    path = _write_test(
        tmp_path,
        """def test_subject() -> None:
    elapsed = 0.1
    duration_seconds = 0.2
    assert elapsed < 1.0
    assert duration_seconds < 2
    assert elapsed <= 1.0
""",
    )

    violations = run_check(path)

    assert [violation.line for violation in violations] == [4, 5]
    assert all("wall-clock" in violation.message for violation in violations)


def test_exemptions_apply_only_to_their_matching_rule(tmp_path: Path) -> None:
    path = _write_test(
        tmp_path,
        """import time

def test_subject() -> None:
    time.sleep(0.1)  # lint: allow-real-sleep - integration polling is externally owned
    elapsed = 0.1
    assert elapsed < 1.0  # lint: allow-wall-clock - benchmark acceptance threshold
""",
    )

    assert run_check(path) == []


def test_detects_unseeded_random_and_accepts_function_or_file_setup(tmp_path: Path) -> None:
    unseeded = _write_test(
        tmp_path,
        """import random

def test_subject() -> None:
    assert random.randint(1, 10) >= 1
""",
    )

    violations = run_check(unseeded)

    assert len(violations) == 1
    assert "unseeded random" in violations[0].message

    seeded = _write_test(
        tmp_path,
        """import random

def test_subject() -> None:
    random.seed(7)
    assert random.randint(1, 10) >= 1
""",
    )

    assert run_check(seeded) == []


def test_unseeded_random_exemption_requires_the_matching_rule(tmp_path: Path) -> None:
    path = _write_test(
        tmp_path,
        """import random

def test_subject() -> None:
    random.choice([1, 2])  # lint: allow-unseeded-random - distribution smoke test
""",
    )

    assert run_check(path) == []


def test_ignores_non_test_helpers_that_poll_external_state(tmp_path: Path) -> None:
    path = _write_test(
        tmp_path,
        """import time

def poll_external_state() -> None:
    time.sleep(0.1)

def test_subject() -> None:
    assert poll_external_state is not None
""",
    )

    assert run_check(path) == []
