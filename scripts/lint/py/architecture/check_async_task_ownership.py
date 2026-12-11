"""Check infrastructure async task creation uses the exception-observing boundary."""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

DEFAULT_TARGETS = (Path("filomesa/infrastructure"),)
_OBSERVER_MODULE = ("filomesa", "infrastructure", "async_task_observer.py")


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


def _is_observer_module(path: Path) -> bool:
    return path.parts[-len(_OBSERVER_MODULE) :] == _OBSERVER_MODULE


def _collect_ensure_future_names(tree: ast.Module) -> tuple[set[str], set[str]]:
    asyncio_modules = {"asyncio"}
    direct_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "asyncio":
                    asyncio_modules.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "asyncio":
            for alias in node.names:
                if alias.name == "ensure_future":
                    direct_names.add(alias.asname or alias.name)
    return asyncio_modules, direct_names


def _is_ensure_future_call(node: ast.Call, asyncio_modules: set[str], direct_names: set[str]) -> bool:
    if isinstance(node.func, ast.Name):
        return node.func.id in direct_names
    return (
        isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in asyncio_modules
        and node.func.attr == "ensure_future"
    )


def check_file(path: Path) -> list[Violation]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path, 1, 0, f"failed to inspect file: {exc}")]

    if _is_observer_module(path):
        return []

    asyncio_modules, direct_names = _collect_ensure_future_names(tree)
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_ensure_future_call(node, asyncio_modules, direct_names):
            continue
        violations.append(
            Violation(
                path,
                node.lineno,
                node.col_offset,
                "Infrastructure code must use "
                "`ensure_observed_future()` instead of raw `asyncio.ensure_future()` "
                "so terminal exceptions always have an owner.",
            )
        )
    return violations


def _iter_python_files(targets: tuple[Path, ...]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        if target.is_file() and target.suffix == ".py":
            files.append(target)
        elif target.is_dir():
            files.extend(path for path in target.rglob("*.py") if not any(part.startswith(".") for part in path.parts))
    return sorted(set(files))


def run_check(targets: tuple[Path, ...] = DEFAULT_TARGETS) -> list[Violation]:
    violations: list[Violation] = []
    for path in _iter_python_files(targets):
        violations.extend(check_file(path))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check infrastructure async task ownership.")
    parser.add_argument("targets", nargs="*", type=Path, default=list(DEFAULT_TARGETS))
    args = parser.parse_args(argv)
    violations = run_check(tuple(args.targets))
    if not violations:
        print("Async task ownership check passed.")
        return 0
    for violation in violations:
        print(violation)
    return 1


if __name__ == "__main__":
    sys.exit(main())
