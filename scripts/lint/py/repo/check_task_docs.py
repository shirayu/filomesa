#!/usr/bin/env python3
"""Check Taskfile self-consistency and task references in docs.

Check A: Every non-exempt, non-internal task in target Taskfiles must be
         reachable from the entry-point task (deps or cmds task: references).
Check B: lint:all groups must be documented in tasks.md (and vice-versa).
Check C: Every non-exempt, non-internal task that has cmds must have a desc.
         Aggregator tasks (deps only, no cmds) are excluded.
Check D: Every `task <name>` command reference in docs points to an existing task.
"""

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any, cast

import yaml

from filomesa.infrastructure.console import rich_console
from scripts.packages.task_contracts.public_names import check_public_task_names
from scripts.packages.task_contracts.taskfile_includes import (
    expand_flattened_taskfiles,
    flattened_taskfile_paths,
    load_flattened_tasks,
)

EXEMPT_COMMENT = "lint:exempt"
TASK_COMMAND_TOKEN = "task"
TASKFILE_PATH = "Taskfile.yml"
TASK_OPTION_VALUE_FLAGS = {"-o", "--output"}
SHELL_SEPARATORS = {"|", "||", "&&", ";"}
SHELL_FENCE_LANGUAGES = {"", "bash", "sh", "shell", "zsh"}

# Taskfiles to audit for self-consistency (Check A), with their entry-point task.
TARGET_TASKFILES: list[tuple[str, str]] = [
    ("taskfiles/Taskfile.lint.yml", "all"),
    ("taskfiles/Taskfile.test.yml", "all"),
    ("taskfiles/Taskfile.format.yml", "all"),
]

# All Taskfiles to audit for desc coverage (Check C).
ALL_TASKFILES: list[str] = [
    "Taskfile.yml",
    "taskfiles/Taskfile.lint.yml",
    "taskfiles/Taskfile.test.yml",
    "taskfiles/Taskfile.format.yml",
    "taskfiles/Taskfile.build.yml",
    "taskfiles/Taskfile.dev.yml",
    "taskfiles/Taskfile.db.yml",
    "taskfiles/Taskfile.tool.yml",
]

# Groups extracted from lint:all whose names are structural (not lint domains)
# and do not need a section in tasks.md.
TASKS_MD_EXEMPT_GROUPS: set[str] = set()
TS_LINT_GROUPS_PATH = Path("config/lint/ts-groups.json")


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open() as f:
        raw: Any = yaml.safe_load(f)
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def _as_list(val: Any) -> list[Any]:
    return cast(list[Any], val) if isinstance(val, list) else []


def _as_dict(val: Any) -> dict[str, Any]:
    return cast(dict[str, Any], val) if isinstance(val, dict) else {}


def _as_str(val: Any) -> str:
    return str(val) if val is not None else ""


def _collect_exempt_names(text: str) -> set[str]:
    """Scan raw YAML text and collect task names that have a lint:exempt comment.

    A task is exempt when a '# lint:exempt' comment appears on the line
    immediately before or on the same line as the task name.
    """
    exempt: set[str] = set()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if EXEMPT_COMMENT not in line:
            continue
        # Look at surrounding lines for a task name pattern (two-space indent + name + colon)
        for j in (i - 1, i + 1):
            if 0 <= j < len(lines):
                m = re.match(r"^  ([a-zA-Z0-9_:.-]+):", lines[j])  # regex: justified - Taskfile YAML task-name key
                if m:
                    exempt.add(m.group(1))
    return exempt


def _collect_task_names(tasks: dict[str, Any]) -> set[str]:
    return {name for name, defn in tasks.items() if not (isinstance(defn, dict) and _as_dict(defn).get("internal"))}


def _taskfile_task_names(path: Path, prefix: str = "") -> set[str]:
    names = _collect_task_names(load_flattened_tasks(path))
    return {f"{prefix}{name}" for name in names}


def collect_available_task_names(root: Path) -> set[str]:
    """Collect public task names from the root Taskfile and one-level includes."""
    taskfile = root / TASKFILE_PATH
    data = _load_yaml(taskfile)
    names = _taskfile_task_names(taskfile)
    includes = _as_dict(data.get("includes"))
    for namespace, include_def in includes.items():
        include_path = include_def if isinstance(include_def, str) else _as_str(_as_dict(include_def).get("taskfile"))
        if not include_path:
            continue
        names.update(_taskfile_task_names(root / include_path, prefix=f"{namespace}:"))
    return names


def _reachable_from(entry: str, tasks: dict[str, Any]) -> set[str]:
    """BFS over deps and cmds task: references starting from entry."""
    visited: set[str] = set()
    queue = [entry]
    while queue:
        name = queue.pop()
        if name in visited:
            continue
        visited.add(name)
        defn = _as_dict(tasks.get(name))
        for dep in _as_list(defn.get("deps")):
            if isinstance(dep, str):
                ref: str = dep.lstrip(":")
            else:
                ref = _as_str(_as_dict(dep).get("task")).lstrip(":")
            if ref and ref not in visited:
                queue.append(ref)
        for cmd in _as_list(defn.get("cmds")):
            if not isinstance(cmd, dict):
                continue
            task_val = _as_dict(cmd).get("task")
            if isinstance(task_val, str):
                ref = task_val.lstrip(":")
                if ref and ref not in visited:
                    queue.append(ref)
    return visited


def _aggregate_manifest_reachable_tasks(root: Path, reachable: set[str]) -> set[str]:
    manifest_path = root / TS_LINT_GROUPS_PATH
    if not manifest_path.exists():
        return set()
    try:
        loaded: object = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError, json.JSONDecodeError:
        return set()
    if not isinstance(loaded, dict):
        return set()
    raw = cast(dict[str, object], loaded)

    covered: set[str] = set()
    for raw_group_def in raw.values():
        if not isinstance(raw_group_def, dict):
            continue
        group_def = cast(dict[str, object], raw_group_def)
        aggregate_task = group_def.get("aggregateTask")
        if not isinstance(aggregate_task, str) or aggregate_task not in reachable:
            continue
        checks = group_def.get("checks")
        if not isinstance(checks, list):
            continue
        for raw_check in cast(list[object], checks):
            if not isinstance(raw_check, dict):
                continue
            check = cast(dict[str, object], raw_check)
            task = check.get("task")
            if isinstance(task, str):
                covered.add(task)
    return covered


def check_a(root: Path) -> list[str]:
    errors: list[str] = []
    for rel_path, entry in TARGET_TASKFILES:
        path = root / rel_path
        text = "\n".join(file.read_text() for file in flattened_taskfile_paths(path))
        tasks = load_flattened_tasks(path)

        exempt = _collect_exempt_names(text)
        all_names = _collect_task_names(tasks)
        reachable = _reachable_from(entry, tasks)
        reachable.update(_aggregate_manifest_reachable_tasks(root, reachable))

        for name in sorted(all_names):
            if name == entry:
                continue
            if name in exempt:
                continue
            if name in reachable:
                continue
            errors.append(f"{rel_path}: task '{name}' is unreachable from '{entry}' and has no lint:exempt annotation")
    return errors


def _extract_lint_all_groups(root: Path) -> set[str]:
    """Extract group names from lint:all deps in Taskfile.lint.yml."""
    path = root / "taskfiles/Taskfile.lint.yml"
    data = _load_yaml(path)
    tasks = _as_dict(data.get("tasks"))
    all_task = _as_dict(tasks.get("all"))
    groups: set[str] = set()
    for dep in _as_list(all_task.get("deps")):
        name = dep if isinstance(dep, str) else _as_str(_as_dict(dep).get("task"))
        if ":" in name:
            groups.add(name.split(":")[0])
        elif name:
            groups.add(name)
    return groups


def _extract_tasks_md_groups(tasks_md: Path) -> set[str]:
    """Extract group names from '## lint:<group>' or '### lint:<group>' headings."""
    if not tasks_md.exists():
        return set()
    groups: set[str] = set()
    for line in tasks_md.read_text().splitlines():
        m = re.match(r"^#{2,3}\s+lint:([a-zA-Z0-9_-]+)", line)  # regex: justified - "## lint:<group>" heading
        if m:
            groups.add(m.group(1))
    return groups


def check_b(root: Path, tasks_docs: Path | list[Path]) -> list[str]:
    """Every lint:all group must have a '## lint:<group>' section in one of tasks_docs.

    tasks_docs is usually docs/cross-cutting/tasks.md alone, but a single doc's
    group explanations may be split out into a linked page (e.g.
    lint-strategy/README.md);
    pass that doc too so its sections still count.
    """
    docs = [tasks_docs] if isinstance(tasks_docs, Path) else tasks_docs
    errors: list[str] = []
    taskfile_groups = _extract_lint_all_groups(root) - TASKS_MD_EXEMPT_GROUPS
    doc_groups: dict[str, Path] = {}
    for doc in docs:
        for group in _extract_tasks_md_groups(doc):
            doc_groups.setdefault(group, doc)

    docs_label = " or ".join(str(doc) for doc in docs)
    for group in sorted(taskfile_groups - doc_groups.keys()):
        errors.append(f"lint:all group '{group}' has no '## lint:{group}' section in {docs_label}")
    for group in sorted(doc_groups.keys() - taskfile_groups):
        errors.append(f"{doc_groups[group]} has '## lint:{group}' but no matching group in lint:all deps")
    return errors


def check_c(root: Path) -> list[str]:
    """Check C: non-aggregator tasks with cmds must have a desc field."""
    errors: list[str] = []
    for rel_path in expand_flattened_taskfiles(root, ALL_TASKFILES):
        path = root / rel_path
        if not path.exists():
            continue
        text = path.read_text()
        data = _load_yaml(path)
        tasks_raw = data.get("tasks")
        if not isinstance(tasks_raw, dict):
            continue
        tasks = cast(dict[str, Any], tasks_raw)
        exempt = _collect_exempt_names(text)

        for name in sorted(tasks):
            defn = _as_dict(tasks[name])
            if defn.get("internal"):
                continue
            if name in exempt:
                continue
            if not _as_list(defn.get("cmds")):
                continue  # aggregator task (deps only) — no desc required
            if not _as_str(defn.get("desc")):
                errors.append(f"{rel_path}: task '{name}' has cmds but no desc")
    return errors


def check_e(root: Path) -> list[str]:
    """Check E: public Task names use kebab-case rather than underscores."""
    return check_public_task_names(root, expand_flattened_taskfiles(root, ALL_TASKFILES))


def _iter_markdown_code_lines(path: Path) -> list[tuple[int, str]]:
    """Return fenced-code lines and inline-code snippets from Markdown."""
    results: list[tuple[int, str]] = []
    in_fence = False
    fence_is_shell = False
    for line_no, line in enumerate(path.read_text().splitlines(), start=1):
        if line.startswith("```"):
            if in_fence:
                in_fence = False
                fence_is_shell = False
                continue
            fence_language = line.removeprefix("```").strip().split(maxsplit=1)[0]
            in_fence = True
            fence_is_shell = fence_language in SHELL_FENCE_LANGUAGES
            continue
        if in_fence and fence_is_shell:
            results.append((line_no, line))
            continue
        for match in re.finditer(r"`([^`]+)`", line):  # regex: justified - backtick-delimited inline code spans
            results.append((line_no, match.group(1)))
    return results


def _task_refs_from_code(code: str) -> list[str]:
    try:
        tokens = shlex.split(code, comments=True)
    except ValueError:
        return []
    refs: list[str] = []
    for index, token in enumerate(tokens):
        if token != TASK_COMMAND_TOKEN:
            continue
        skip_next = False
        for candidate in tokens[index + 1 :]:
            if candidate in SHELL_SEPARATORS:
                break
            if skip_next:
                skip_next = False
                continue
            if candidate in TASK_OPTION_VALUE_FLAGS:
                skip_next = True
                continue
            if candidate.startswith("-"):
                continue
            refs.append(candidate.lstrip(":"))
            break
    return refs


def extract_doc_task_references(doc_root: Path) -> list[tuple[Path, int, str]]:
    references: list[tuple[Path, int, str]] = []
    for path in sorted(doc_root.rglob("*.md")):
        for line_no, code in _iter_markdown_code_lines(path):
            for ref in _task_refs_from_code(code):
                references.append((path, line_no, ref))
    return references


def check_d(root: Path, doc_root: Path) -> list[str]:
    errors: list[str] = []
    available_names = collect_available_task_names(root)
    for path, line_no, ref in extract_doc_task_references(doc_root):
        if ref in available_names:
            continue
        rel_path = path.relative_to(root) if path.is_relative_to(root) else path
        errors.append(f"{rel_path}:{line_no}: task '{ref}' is referenced in docs but is not defined")
    return errors


def run_check(root: Path, tasks_docs: list[Path], doc_root: Path) -> list[str]:
    return check_a(root) + check_b(root, tasks_docs) + check_c(root) + check_d(root, doc_root) + check_e(root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Taskfile self-consistency and tasks.md group coverage.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root directory.")
    parser.add_argument(
        "--tasks-doc",
        type=Path,
        required=True,
        action="append",
        help="Path to a tasks documentation Markdown file with '## lint:<group>' sections. "
        "Repeat if group sections are split across linked docs.",
    )
    parser.add_argument(
        "--doc-root",
        type=Path,
        required=True,
        help="Root documentation directory to scan for task command references.",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    issues = run_check(root, [doc.resolve() for doc in args.tasks_doc], args.doc_root.resolve())
    if issues:
        for issue in issues:
            rich_console.print_error(issue)
        return 1
    rich_console.print_success("Taskfile self-consistency, tasks.md group coverage, and docs task references OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
