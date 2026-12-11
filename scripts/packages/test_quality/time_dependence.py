"""Detect narrowly scoped sources of timing-dependent test flakiness."""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.violation import Violation

_REAL_SLEEP_RULE = "allow-real-sleep"
_WALL_CLOCK_RULE = "allow-wall-clock"
_UNSEEDED_RANDOM_RULE = "allow-unseeded-random"
_TIME_VARIABLE_PARTS = ("elapsed", "duration")
_RANDOM_SETUP_CALLS = {"seed", "Random"}
_SLEEP_MODULES = {"asyncio", "time"}


def run_check(root: Path | None = None) -> list[Violation]:
    """Return timing-dependence violations inside Python test functions under ``root``."""
    root_path = root or repo_root() / "tests"
    violations: list[Violation] = []
    for path in _test_files(root_path):
        violations.extend(_check_file(root_path, path))
    return violations


def _test_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root] if _is_test_file(root) else []
    if not root.is_dir():
        return []
    return sorted(path for path in root.rglob("*.py") if _is_test_file(path))


def _is_test_file(path: Path) -> bool:
    return path.name.startswith("test_") or path.name.endswith("_test.py")


def _check_file(root: Path, path: Path) -> list[Violation]:
    relative_path = _display_path(root, path)
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    try:
        tree = ast.parse(source, filename=str(relative_path))
    except SyntaxError as exc:
        return [Violation(relative_path, exc.lineno or 1, exc.offset or 1, f"cannot parse test source: {exc.msg}")]

    visitor = _TimeDependenceVisitor(relative_path, lines, tree)
    visitor.visit(tree)
    violations = visitor.violations
    return sorted(violations, key=lambda violation: (violation.line, violation.column, violation.message))


def _display_path(root: Path, path: Path) -> Path:
    repository = repo_root()
    try:
        return path.relative_to(repository)
    except ValueError:
        return path.relative_to(root)


class _TimeDependenceVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, lines: list[str], tree: ast.Module) -> None:
        self._path = path
        self._lines = lines
        self._file_has_random_setup = _has_random_setup(tree)
        self._function_has_random_setup: list[bool] = []
        self._test_function_depth = 0
        self.violations: list[Violation] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        if _is_wall_clock_assertion(node.test) and not self._allows(node.lineno, _WALL_CLOCK_RULE):
            self.violations.append(
                Violation(
                    self._path,
                    node.lineno,
                    node.col_offset + 1,
                    "wall-clock elapsed/duration threshold assertion; use controlled time or add "
                    "allow-wall-clock with a reason",
                )
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if _is_positive_literal_sleep(node) and not self._allows(node.lineno, _REAL_SLEEP_RULE):
            self.violations.append(
                Violation(
                    self._path,
                    node.lineno,
                    node.col_offset + 1,
                    "real sleep with a positive literal; use controlled time or add allow-real-sleep with a reason",
                )
            )
        if self._is_unseeded_random_call(node) and not self._allows(node.lineno, _UNSEEDED_RANDOM_RULE):
            self.violations.append(
                Violation(
                    self._path,
                    node.lineno,
                    node.col_offset + 1,
                    "unseeded random call; seed the generator or add allow-unseeded-random with a reason",
                )
            )
        self.generic_visit(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self._test_function_depth == 0 and not node.name.startswith("test_"):
            return
        self._function_has_random_setup.append(_has_random_setup(node))
        self._test_function_depth += 1
        self.generic_visit(node)
        self._test_function_depth -= 1
        self._function_has_random_setup.pop()

    def _is_unseeded_random_call(self, node: ast.Call) -> bool:
        if not _is_random_call(node) or _random_call_name(node) in _RANDOM_SETUP_CALLS:
            return False
        return not self._file_has_random_setup and not any(self._function_has_random_setup)

    def _allows(self, lineno: int, rule: str) -> bool:
        return line_allows_rule(parse_python_exemption(self._lines[lineno - 1]), rule)


def _is_positive_literal_sleep(node: ast.Call) -> bool:
    if not (
        isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in _SLEEP_MODULES
        and node.func.attr == "sleep"
        and node.args
    ):
        return False
    value = _numeric_literal(node.args[0])
    return value is not None and value > 0


def _is_wall_clock_assertion(node: ast.expr) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ast.Lt):
        return False
    if not isinstance(node.left, ast.Name) or not _is_time_variable(node.left.id):
        return False
    return _numeric_literal(node.comparators[0]) is not None


def _is_time_variable(name: str) -> bool:
    normalized = name.lower()
    return any(part in normalized for part in _TIME_VARIABLE_PARTS)


def _numeric_literal(node: ast.expr) -> float | int | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _numeric_literal(node.operand)
        return -value if value is not None else None
    return None


def _is_random_call(node: ast.Call) -> bool:
    return (
        isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "random"
    )


def _random_call_name(node: ast.Call) -> str:
    return node.func.attr if isinstance(node.func, ast.Attribute) else ""


def _has_random_setup(node: ast.AST) -> bool:
    return any(
        isinstance(child, ast.Call) and _is_random_call(child) and _random_call_name(child) in _RANDOM_SETUP_CALLS
        for child in ast.walk(node)
    )
