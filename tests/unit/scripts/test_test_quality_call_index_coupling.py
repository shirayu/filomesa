"""Promotion contract tests for the fixed-inventory call-index rule."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks


def test_call_index_coupling_task_is_blocking_after_migration_receipt() -> None:
    task = load_flattened_tasks(Path("taskfiles/Taskfile.lint.yml"))["tests:call-index-coupling"]

    assert "ignore_error" not in task
    assert task["desc"].startswith("Fail when")
