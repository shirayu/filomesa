"""Checks for public Task name conventions."""

from pathlib import Path
from typing import Any, cast

import yaml


def check_public_task_names(root: Path, taskfiles: list[str]) -> list[str]:
    """Reject underscores in public Task names across the selected Taskfiles."""
    errors: list[str] = []
    for rel_path in taskfiles:
        path = root / rel_path
        if not path.exists():
            continue
        loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            continue
        tasks_raw = cast(dict[str, Any], loaded).get("tasks")
        if not isinstance(tasks_raw, dict):
            continue
        tasks = cast(dict[str, Any], tasks_raw)
        for name, definition in tasks.items():
            if isinstance(definition, dict) and cast(dict[str, Any], definition).get("internal"):
                continue
            if "_" in name:
                errors.append(f"{rel_path}: task '{name}' uses underscores; public Task names must use kebab-case")
    return errors
