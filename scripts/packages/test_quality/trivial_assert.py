"""Detect Python assertions that cannot fail.

`assert True` and `assert 1` do not observe application behavior, so they are
never meaningful test assertions.  This module owns the AST rule; its thin
CLI entrypoint only renders the findings.
"""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.violation import Violation

RULE = "allow-trivial-assert"


def run_check(root: Path | None = None, tests_dir: Path = Path("tests")) -> list[Violation]:
    """Return every non-exempt `assert True` or `assert 1` in Python test files."""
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
            if not isinstance(node, ast.Assert) or not is_trivial_assertion(node.test):
                continue
            source_line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
            if line_allows_rule(parse_python_exemption(source_line), RULE):
                continue
            violations.append(
                Violation(relative_path, node.lineno, node.col_offset + 1, "test assertion is always true")
            )
    return violations


def iter_test_files(tests_dir: Path) -> list[Path]:
    if not tests_dir.is_dir():
        return []
    return sorted(
        path for path in tests_dir.rglob("*.py") if path.name.startswith("test_") or path.name.endswith("_test.py")
    )


def is_trivial_assertion(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and (node.value is True or (type(node.value) is int and node.value == 1))
