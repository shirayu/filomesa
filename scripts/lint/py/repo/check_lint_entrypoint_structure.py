"""Guard scripts/lint/py public entrypoints separate detection logic from CLI I/O.

TypeScript custom lint scripts are required to expose a pure `runCheck()` and use
the shared `scripts/lib/lint-runner.ts` for CLI behavior (enforced by
`scripts/lint/ts/repo/check-lint-runner-usage.ts`). Python custom lint scripts have
no equivalent structural check: `main()` calling into unrelated ad-hoc function names
is indistinguishable, mechanically, from `main()` embedding detection logic directly.

This check mirrors the TS rule's shape: any top-level `.py` file directly under
`scripts/lint/py/<group>/` that defines `main()` also defines a top-level
`run_check()` function and calls it from `main()`. Requiring one stable,
greppable name and a direct call makes the separation between CLI behavior and
a test-callable detection entrypoint a checkable structural fact rather than a
style convention that erodes.

It also flags common spellings of direct process termination
(`raise SystemExit`, `raise SystemExit(...)`, `sys.exit(...)`, bare `exit(...)`
or `quit(...)`) written directly in a `run_check()` body, excluding nested
function/lambda/class bodies. This is a best-effort heuristic for the common
mistake of a detector terminating the process itself instead of returning
issues for `main()` to report; it does not prove the absence of indirect,
aliased, or dynamically dispatched termination.
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console

DEFAULT_ROOT = Path("scripts/lint/py")
EXCLUDED_DIR_NAMES = {"__pycache__"}


def _entrypoint_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for group_dir in sorted(p for p in root.iterdir() if p.is_dir() and p.name not in EXCLUDED_DIR_NAMES):
        for path in sorted(group_dir.glob("*.py")):
            if path.is_file():
                files.append(path)
    return files


def _top_level_function(tree: ast.Module, name: str) -> ast.FunctionDef | None:
    return next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name), None)


def _calls_run_check(function: ast.FunctionDef) -> bool:
    nodes: list[ast.AST] = list(function.body)
    while nodes:
        node = nodes.pop()
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "run_check":
            return True
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        nodes.extend(ast.iter_child_nodes(node))
    return False


def _is_system_exit_raise(node: ast.Raise) -> bool:
    exc = node.exc
    if isinstance(exc, ast.Name):
        return exc.id == "SystemExit"
    if isinstance(exc, ast.Call) and isinstance(exc.func, ast.Name):
        return exc.func.id == "SystemExit"
    return False


def _is_process_termination_call(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id in {"exit", "quit"}
    if isinstance(func, ast.Attribute):
        return func.attr == "exit" and isinstance(func.value, ast.Name) and func.value.id == "sys"
    return False


def _direct_terminations(function: ast.FunctionDef) -> list[int]:
    lines: list[int] = []
    nodes: list[ast.AST] = list(function.body)
    while nodes:
        node = nodes.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        if isinstance(node, ast.Raise) and node.exc is not None and _is_system_exit_raise(node):
            lines.append(node.lineno)
            continue
        if isinstance(node, ast.Call) and _is_process_termination_call(node):
            lines.append(node.lineno)
            continue
        nodes.extend(ast.iter_child_nodes(node))
    return lines


def _check_file(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    main_function = _top_level_function(tree, "main")
    run_check_function = _top_level_function(tree, "run_check")
    issues: list[str] = []

    if main_function is not None:
        if run_check_function is None:
            issues.append(
                f"{path}: defines main() but no top-level run_check(); "
                "move detection logic into a top-level run_check() function that main() calls"
            )
        elif not _calls_run_check(main_function):
            issues.append(
                f"{path}: defines main() and run_check() but main() does not call run_check(); "
                "route detection through run_check() and keep main() focused on CLI I/O"
            )

    if run_check_function is not None:
        for lineno in _direct_terminations(run_check_function):
            issues.append(
                f"{path}:{lineno}: run_check() terminates the process directly; "
                "return issues instead and let main() decide the exit code"
            )

    return issues


def run_check(root: Path = DEFAULT_ROOT) -> list[str]:
    issues: list[str] = []
    for path in _entrypoint_files(root):
        issues.extend(_check_file(path))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args()
    issues = run_check(args.root)
    for issue in issues:
        rich_console.print_plain(issue)
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
