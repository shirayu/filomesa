"""Regression coverage for the closed test-quality aggregate contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks

TASKFILE_PATH = Path("taskfiles/Taskfile.lint.yml")
EXPECTED_TEST_QUALITY_TASKS = frozenset(
    {
        "tests:assertion-inventory",
        "tests:assertion-inventory:ts",
        "tests:assertion-present",
        "tests:backend-persistence-scenarios",
        "tests:call-index-coupling",
        "tests:chat-scenario-coverage",
        "tests:e2e-existence-scenarios",
        "tests:e2e-revision-convergence-scenarios",
        "tests:e2e-selector-contract-scenarios",
        "tests:e2e-soft-locator",
        "tests:e2e-sse-abort",
        "tests:e2e-stream-response-reads",
        "tests:hardcoded-tmp-path",
        "tests:time-dependence",
        "tests:time-inventory",
        "tests:trivial-assert",
        "tests:trivial-assert:ts",
        "tests:ts-custom",
    }
)


def _aggregate_dependencies(path: Path = TASKFILE_PATH) -> frozenset[str]:
    return frozenset(load_flattened_tasks(path)["tests"]["deps"])


def _assert_aggregate_contract(path: Path = TASKFILE_PATH) -> None:
    assert _aggregate_dependencies(path) == EXPECTED_TEST_QUALITY_TASKS


def test_test_quality_aggregate_has_exactly_the_accepted_rules_and_separate_checkers() -> None:
    _assert_aggregate_contract()


def test_typescript_checks_are_not_repeated_as_individual_dependencies() -> None:
    tasks = _aggregate_dependencies()
    groups = json.loads(Path("config/lint/ts-groups.json").read_text(encoding="utf-8"))
    grouped_tasks = {check["task"] for check in groups["tests"]["checks"]}

    assert tasks.isdisjoint(grouped_tasks)


def test_aggregate_rejects_removal_of_an_existing_separate_contract_checker(tmp_path: Path) -> None:
    tasks = load_flattened_tasks(TASKFILE_PATH)
    tasks["tests"]["deps"].remove("tests:backend-persistence-scenarios")
    mutated_taskfile = tmp_path / "Taskfile.lint.yml"
    mutated_taskfile.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

    with pytest.raises(AssertionError):
        _assert_aggregate_contract(mutated_taskfile)


def test_scaffold_demo_has_no_taskfile_wiring_or_shipped_artifact() -> None:
    tasks = load_flattened_tasks(TASKFILE_PATH)
    shipped_artifacts = [
        path
        for root in (Path("scripts"), Path("tests"))
        for path in root.glob("**/*scaffold*demo*")
        if path.suffix in {".py", ".toml", ".ts", ".txt"}
    ]

    assert not any("scaffold-demo" in task_name for task_name in tasks)
    assert shipped_artifacts == []
