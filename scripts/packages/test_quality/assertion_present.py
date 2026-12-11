"""Detect non-fixture Python tests that contain no meaningful assertion."""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.trivial_assert import is_trivial_assertion, iter_test_files
from scripts.packages.test_quality.violation import Violation

RULE = "allow-no-assert"
_DELEGATE_PREFIXES = ("_assert", "assert", "check", "ensure", "expect", "verify")
_PYTEST_ASSERTION_CALLS = ("deprecated_call", "fail", "raises", "warns")
_MOCK_ASSERTION_PREFIXES = ("assert_",)


def run_check(root: Path | None = None, tests_dir: Path = Path("tests")) -> list[Violation]:
    """Return each non-exempt test function that lacks an observable assertion."""
    root_path = root or repo_root()
    violations: list[Violation] = []
    for path in iter_test_files(root_path / tests_dir):
        relative_path = path.relative_to(root_path)
        source = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(relative_path))
        except SyntaxError as exc:
            violations.append(
                Violation(relative_path, exc.lineno or 1, exc.offset or 1, f"cannot parse test: {exc.msg}")
            )
            continue
        lines = source.splitlines()
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or not node.name.startswith("test_"):
                continue
            if _is_fixture(node) or _is_skipped(node) or _has_meaningful_assertion(node):
                continue
            source_line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
            if line_allows_rule(parse_python_exemption(source_line), RULE):
                continue
            violations.append(
                Violation(relative_path, node.lineno, node.col_offset + 1, "test has no meaningful assertion")
            )
    return violations


def _is_fixture(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        _decorator_name(decorator).endswith(".fixture") or _decorator_name(decorator) == "fixture"
        for decorator in node.decorator_list
    )


def _is_skipped(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(_decorator_name(decorator).endswith(".skip") for decorator in node.decorator_list)


def _decorator_name(node: ast.expr) -> str:
    value = node.func if isinstance(node, ast.Call) else node
    if isinstance(value, ast.Name):
        return value.id
    if isinstance(value, ast.Attribute):
        prefix = _decorator_name(value.value)
        return f"{prefix}.{value.attr}" if prefix else value.attr
    return ""


def _has_meaningful_assertion(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    visitor = _MeaningfulAssertionVisitor()
    for statement in node.body:
        visitor.visit(statement)
    return visitor.found


class _MeaningfulAssertionVisitor(ast.NodeVisitor):
    """Find assertions executed by a test, without crossing nested callable boundaries."""

    def __init__(self) -> None:
        self.found = False

    def visit_Assert(self, node: ast.Assert) -> None:  # noqa: N802
        if not is_trivial_assertion(node.test):
            self.found = True
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        if _is_assertion_call(node):
            self.found = True
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        return None

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        return None

    def visit_Lambda(self, node: ast.Lambda) -> None:  # noqa: N802
        return None


def _is_assertion_call(node: ast.Call) -> bool:
    name = _call_name(node.func)
    if name in _PYTEST_ASSERTION_CALLS or name == "expect":
        return True
    if name.startswith(_MOCK_ASSERTION_PREFIXES):
        return True
    return name.startswith(_DELEGATE_PREFIXES)


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id.lower()
    if isinstance(node, ast.Attribute):
        return node.attr.lower()
    return ""
