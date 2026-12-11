"""Resolve the Taskfile files that contribute tasks under one include root.

A Taskfile may split its tasks across files via ``flatten: true`` includes, which
keep the parent namespace. Checkers that read Taskfiles must follow those
includes, otherwise split-out tasks silently fall out of the checked set.
"""

from pathlib import Path
from typing import Any, cast

import yaml


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def _flatten_include_target(taskfile_path: Path, include_spec: object) -> Path | None:
    if not isinstance(include_spec, dict):
        return None
    spec = cast(dict[str, Any], include_spec)
    target = spec.get("taskfile")
    if spec.get("flatten") is not True or not isinstance(target, str):
        return None
    return taskfile_path.parent / target


def flattened_taskfile_paths(taskfile_path: Path) -> list[Path]:
    """Return the Taskfile itself followed by every file it flattens in, recursively."""
    paths: list[Path] = []
    pending = [taskfile_path]
    while pending:
        current = pending.pop(0)
        if current in paths:
            continue
        paths.append(current)
        includes = _load_yaml(current).get("includes")
        if not isinstance(includes, dict):
            continue
        for spec in cast(dict[str, Any], includes).values():
            target = _flatten_include_target(current, spec)
            if target is not None:
                pending.append(target)
    return paths


def load_flattened_tasks(taskfile_path: Path) -> dict[str, Any]:
    """Return the tasks defined by the Taskfile and its flatten includes."""
    tasks: dict[str, Any] = {}
    for path in flattened_taskfile_paths(taskfile_path):
        raw = _load_yaml(path).get("tasks")
        if isinstance(raw, dict):
            tasks.update(cast(dict[str, Any], raw))
    return tasks


def expand_flattened_taskfiles(root: Path, rel_paths: list[str]) -> list[str]:
    """Replace each root-relative Taskfile with itself plus the files it flattens in."""
    expanded: list[str] = []
    for rel_path in rel_paths:
        for path in flattened_taskfile_paths(root / rel_path):
            rel = path.relative_to(root).as_posix()
            if rel not in expanded:
                expanded.append(rel)
    return expanded
