"""Regression tests for the performance-test Taskfile boundary."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

# regex: justified - extracts the uppercase variable name from Taskfile "{{.VAR_NAME}}" placeholder syntax
TASKFILE_VARIABLE_PATTERN = re.compile(r"\{\{\.(?P<name>[A-Z_]+)\}\}")
# regex: justified - extracts the path argument from a "--ignore=<path>" pytest CLI flag in Taskfile commands
TASKFILE_IGNORE_PATTERN = re.compile(r"--ignore=(?P<path>\S+)")


def _read_taskfiles() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, str]]:
    taskfile = yaml.safe_load(Path("taskfiles/Taskfile.test.yml").read_text(encoding="utf-8"))
    tool_taskfile = yaml.safe_load(Path("taskfiles/Taskfile.tool.yml").read_text(encoding="utf-8"))
    variables_file = yaml.safe_load(Path("taskfiles/Taskfile.vars.yml").read_text(encoding="utf-8"))
    return taskfile["tasks"], tool_taskfile["tasks"], variables_file["vars"]


def _resolve_taskfile_path(value: str, variables: dict[str, str]) -> Path:
    resolved = value
    for _ in range(len(variables) + 1):
        if "{{.ROOT_DIR}}" in resolved:
            resolved = resolved.replace("{{.ROOT_DIR}}", str(Path.cwd()))
            continue

        match = TASKFILE_VARIABLE_PATTERN.search(resolved)
        if match is None:
            return Path(resolved.rstrip("/"))

        resolved = resolved.replace(match.group(0), variables[match.group("name")])

    raise AssertionError(f"Taskfile path variable did not resolve: {value}")


def _assert_commands_do_not_ignore_target(
    commands: str,
    target: Path,
    variables: dict[str, str],
) -> None:
    for match in TASKFILE_IGNORE_PATTERN.finditer(commands):
        ignored_path = _resolve_taskfile_path(match.group("path"), variables)
        assert not target.is_relative_to(ignored_path), f"{target} is excluded by ignore target {ignored_path}"


def test_invariant_tests_remain_blocking_in_correctness_tasks() -> None:
    tasks, tool_tasks, variables = _read_taskfiles()
    backend_commands = "\n".join(tasks["backend"]["cmds"])
    coverage_commands = "\n".join(tasks["backend:coverage:_run"]["cmds"])
    performance_commands = "\n".join(tool_tasks["report:performance"]["cmds"])
    invariant_test = Path.cwd() / "tests/unit/presentation/test_di_invariants.py"
    invariant_test_template = "{{.DIR_TESTS_UNIT}}/presentation/test_di_invariants.py"

    _assert_commands_do_not_ignore_target(backend_commands, invariant_test, variables)
    _assert_commands_do_not_ignore_target(coverage_commands, invariant_test, variables)
    assert f"{{{{.PYTEST}}}} {invariant_test_template}" in performance_commands
    assert "-n 0" in performance_commands
    assert "exit 0" in performance_commands


def test_correctness_runner_rejects_an_ignored_invariant_ancestor() -> None:
    _, _, variables = _read_taskfiles()
    invariant_test = Path.cwd() / "tests/unit/presentation/test_di_invariants.py"

    with pytest.raises(AssertionError, match="is excluded by ignore target"):
        _assert_commands_do_not_ignore_target(
            "{{.PYTEST}} --ignore={{.DIR_TESTS_UNIT}}/",
            invariant_test,
            variables,
        )
