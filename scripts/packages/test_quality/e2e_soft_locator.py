"""Detect E2E locator searches that pass when no candidate is attached.

The rule is intentionally limited to the known soft-locator shape: a top-level
``for`` loop in an E2E test uses ``locator.count() > 0`` to select a candidate,
then returns or continues without an explicit failure after the loop. It does
not judge locator specificity or ordinary conditional branches; those remain
the test and UI contracts' responsibility.
"""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.violation import Violation

RULE = "allow-soft-locator"
E2E_TEST_DIR = Path("tests/e2e")
_SAFE_HELPERS = frozenset({"expect_any_attached", "expect_denied"})


def run_check(root: Path | None = None, test_dir: Path = E2E_TEST_DIR) -> list[Violation]:
    """Purely report E2E locator loops that can fall through as successful tests."""
    root_path = root or repo_root()
    target_dir = root_path / test_dir
    if not target_dir.is_dir():
        return [Violation(test_dir, 1, 1, "E2E test directory is missing")]

    violations: list[Violation] = []
    for path in sorted(target_dir.rglob("test_*.py")):
        relative_path = path.relative_to(root_path)
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(relative_path))
        except SyntaxError as exc:
            violations.append(
                Violation(relative_path, exc.lineno or 1, exc.offset or 1, f"cannot parse E2E test: {exc.msg}")
            )
            continue
        lines = source.splitlines()
        violations.extend(_function_violations(relative_path, tree, lines))
    return violations


def _function_violations(path: Path, tree: ast.Module, lines: list[str]) -> list[Violation]:
    violations: list[Violation] = []
    for function in _pytest_test_functions(tree):
        if _uses_safe_helper(function):
            continue
        for index, statement in enumerate(function.body):
            if not isinstance(statement, ast.For) or not _has_soft_success_exit(statement):
                continue
            if _line_allows_rule(lines, statement.lineno) or _has_explicit_fallback(function.body[index + 1 :]):
                continue
            violations.append(
                Violation(
                    path,
                    statement.lineno,
                    statement.col_offset + 1,
                    "soft locator loop can fall through when no candidate has count() > 0; "
                    "fail explicitly after the loop or use expect_any_attached",
                )
            )
    return violations


def _pytest_test_functions(tree: ast.Module) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return the module and class test functions pytest can collect."""
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and statement.name.startswith("test_"):
            functions.append(statement)
        elif isinstance(statement, ast.ClassDef) and statement.name.startswith("Test"):
            functions.extend(
                method
                for method in statement.body
                if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef) and method.name.startswith("test_")
            )
    return functions


def _uses_safe_helper(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_HELPERS
        for node in ast.walk(function)
    )


def _has_soft_success_exit(loop: ast.For) -> bool:
    for node in ast.walk(loop):
        if isinstance(node, ast.If) and _is_count_positive_if(node) and _contains_success_exit(node.body):
            return True
    return False


def _is_count_positive_if(node: ast.If) -> bool:
    return any(
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "count"
        and any(isinstance(operator, ast.Gt) for operator in _containing_comparison_operators(node.test, call))
        for call in ast.walk(node.test)
    )


def _containing_comparison_operators(test: ast.AST, call: ast.Call) -> list[ast.cmpop]:
    operators: list[ast.cmpop] = []
    for comparison in ast.walk(test):
        if isinstance(comparison, ast.Compare) and call in ast.walk(comparison):
            operators.extend(comparison.ops)
    return operators


def _contains_success_exit(statements: list[ast.stmt]) -> bool:
    return any(isinstance(node, ast.Return | ast.Continue) for statement in statements for node in ast.walk(statement))


def _line_allows_rule(lines: list[str], lineno: int) -> bool:
    return lineno <= len(lines) and line_allows_rule(parse_python_exemption(lines[lineno - 1]), RULE)


def _has_explicit_fallback(statements: list[ast.stmt]) -> bool:
    return any(_is_explicit_failure(statement) for statement in statements)


def _is_explicit_failure(statement: ast.stmt) -> bool:
    if isinstance(statement, ast.Raise):
        return True
    if isinstance(statement, ast.Assert):
        return isinstance(statement.test, ast.Constant) and statement.test.value is False
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return False
    call = statement.value
    return (
        isinstance(call.func, ast.Name)
        and call.func.id == "fail"
        or isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "pytest"
        and call.func.attr == "fail"
    )
