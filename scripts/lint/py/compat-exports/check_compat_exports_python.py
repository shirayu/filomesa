"""Detect Python package `__init__.py` files that only re-export symbols.

A package `__init__.py` module is flagged when its body is made up entirely of:
- `from .x import Y` / `from pkg.x import Y` statements,
- a module docstring,
- `__all__` assignment,
- `from __future__ import ...`,

and it contains no other statement (function/class definitions, other
assignments, side-effecting calls, etc).

Such a module is a pure package-level re-export facade. Some are necessary
(layer/public-API boundaries, hiding a private implementation module), but
many accumulate as compatibility debt for old import paths. This check does
not delete anything; a facade found by this check must either be removed
(preferred) or carry a reasoned exemption comment as the first non-docstring
line of the file:

    # lint: compat-export-ok - <reason>
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

EXEMPT_COMMENT_PREFIX = "# lint: compat-export-ok -"


class Violation:
    __slots__ = ("path", "message")

    def __init__(self, path: Path, message: str) -> None:
        self.path = path
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def _is_module_docstring(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


def _is_all_assignment(node: ast.stmt) -> bool:
    if isinstance(node, ast.AnnAssign):
        target = node.target
        return isinstance(target, ast.Name) and target.id == "__all__"
    if isinstance(node, ast.Assign):
        return len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "__all__"
    return False


def _is_future_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and node.module == "__future__"


def _is_reexport_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and not _is_future_import(node)


def _is_facade_body(body: list[ast.stmt]) -> bool:
    has_reexport = False
    for node in body:
        if _is_module_docstring(node) or _is_all_assignment(node) or _is_future_import(node):
            continue
        if _is_reexport_import(node):
            has_reexport = True
            continue
        return False
    return has_reexport


def _docstring_end_index(tree: ast.Module) -> int:
    if not tree.body or not _is_module_docstring(tree.body[0]):
        return 0
    return getattr(tree.body[0], "end_lineno", tree.body[0].lineno) or 0


def _is_exempted(source_lines: list[str], tree: ast.Module) -> bool:
    for line in source_lines[_docstring_end_index(tree) :]:
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith(EXEMPT_COMMENT_PREFIX):
            return False
        reason = stripped[len(EXEMPT_COMMENT_PREFIX) :].strip()
        return len(reason) > 0
    return False


def check_file(path: Path) -> list[Violation]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, message=f"failed to inspect file: {exc}")]

    if not _is_facade_body(tree.body):
        return []

    source_lines = source.splitlines()
    if _is_exempted(source_lines, tree):
        return []

    return [
        Violation(
            path=path,
            message=(
                "package facade with no implementation of its own (only imports/__all__); "
                "remove it and have callers import the owning submodule directly, or add "
                "'# lint: compat-export-ok - <reason>' as the first non-docstring line if it is "
                "a necessary layer/public-API boundary."
            ),
        )
    ]


def run_check(targets: list[Path]) -> list[Violation]:
    violations: list[Violation] = []
    for target in targets:
        for py_file in sorted(target.rglob("__init__.py")):
            violations.extend(check_file(py_file))
    return violations


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("ERROR: usage: check_compat_exports_python.py <dir> [<dir> ...]", file=sys.stderr)
        return 2

    targets = [Path(arg) for arg in args]
    for target in targets:
        if not target.is_dir():
            print(f"ERROR: target directory not found: {target}", file=sys.stderr)
            return 2

    violations = run_check(targets)

    if not violations:
        print("Compat exports (Python) check passed.")
        return 0

    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
