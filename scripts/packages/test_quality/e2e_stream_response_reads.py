"""Detect unbounded reads on Playwright stream responses in E2E tests."""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.violation import Violation

RULE = "allow-e2e-stream-body-read"
E2E_TEST_DIR = Path("tests/e2e")


def run_check(root: Path | None = None, test_dir: Path = E2E_TEST_DIR) -> list[Violation]:
    """Report blocking stream reads and return only independently found issues."""
    root_path = root or repo_root()
    target_dir = root_path / test_dir
    if not target_dir.is_dir():
        return [Violation(test_dir, 1, 1, "E2E test directory is missing")]

    violations: list[Violation] = []
    for path in sorted(target_dir.rglob("*.py")):
        relative_path = path.relative_to(root_path)
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(relative_path))
        except SyntaxError as exc:
            violations.append(
                Violation(relative_path, exc.lineno or 1, exc.offset or 1, f"cannot parse E2E test: {exc.msg}")
            )
            continue
        violations.extend(_find_violations(relative_path, source.splitlines(), tree))
    return violations


def _find_violations(path: Path, lines: list[str], tree: ast.Module) -> list[Violation]:
    violations: list[Violation] = []
    for function in _functions(tree):
        response_names = _playwright_response_parameters(function)
        for node in ast.walk(function):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr == "finished":
                violations.append(
                    Violation(
                        path,
                        node.lineno,
                        node.col_offset + 1,
                        "do not wait on an active Playwright response with finished(); "
                        "observe a bounded terminal contract",
                    )
                )
            elif (
                node.func.attr == "text"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in response_names
                and not _allows_body_read(lines, function, node)
            ):
                violations.append(
                    Violation(
                        path,
                        node.lineno,
                        node.col_offset + 1,
                        "do not read an active Playwright stream response body; "
                        "use bounded diagnostics or an explicit terminal parser",
                    )
                )
    return violations


def _functions(tree: ast.Module) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]


def _playwright_response_parameters(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    parameters = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
    return {
        parameter.arg
        for parameter in parameters
        if parameter.annotation is not None and _is_response_annotation(parameter.annotation)
    }


def _is_response_annotation(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.Name):
        return annotation.id == "Response"
    if isinstance(annotation, ast.Attribute):
        return annotation.attr == "Response"
    if isinstance(annotation, ast.Constant):
        return annotation.value == "Response"
    return False


def _allows_body_read(lines: list[str], function: ast.FunctionDef | ast.AsyncFunctionDef, node: ast.Call) -> bool:
    for line_number in (function.lineno, node.lineno):
        if line_number <= len(lines) and line_allows_rule(parse_python_exemption(lines[line_number - 1]), RULE):
            return True
    return False
