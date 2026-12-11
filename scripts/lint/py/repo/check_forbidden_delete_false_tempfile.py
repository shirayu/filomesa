"""Detect `tempfile.NamedTemporaryFile`/`mkstemp` calls that leak files via `delete=False`.

A file created with `delete=False` (or `mkstemp`, which never auto-deletes) is
never cleaned up by Python itself. Left unchecked, this accumulates files in
the system temp directory (typically `/tmp`) across process restarts, and is
especially dangerous when the file holds sensitive data such as key material.

A violation is reported for:
- `tempfile.NamedTemporaryFile(..., delete=False, ...)` / bare `NamedTemporaryFile(...)`
  calls with `delete=False`.
- `tempfile.mkstemp(...)` / bare `mkstemp(...)` calls (no `delete` option exists;
  the caller is always responsible for removing the file).

Lines carrying a trailing `# lint: tempfile-exempt - <reason>` comment are skipped.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

FLAGGED_CALL_NAMES: frozenset[str] = frozenset({"NamedTemporaryFile", "mkstemp"})
EXEMPT_COMMENT_PREFIX = "# lint: tempfile-exempt -"


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _has_delete_false(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if keyword.arg == "delete" and isinstance(keyword.value, ast.Constant) and keyword.value.value is False:
            return True
    return False


def _is_exempted(source_lines: list[str], lineno: int) -> bool:
    line = source_lines[lineno - 1] if 0 < lineno <= len(source_lines) else ""
    return EXEMPT_COMMENT_PREFIX in line


class _TempfileVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, source_lines: list[str]) -> None:
        self._path = path
        self._source_lines = source_lines
        self.violations: list[Violation] = []

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802 - ast API naming
        name = _call_name(node)
        if name in FLAGGED_CALL_NAMES and not _is_exempted(self._source_lines, node.lineno):
            if name == "mkstemp" or _has_delete_false(node):
                self.violations.append(
                    Violation(
                        path=self._path,
                        line=node.lineno,
                        column=node.col_offset,
                        message=(
                            f"'{name}' call leaks a temp file that is never cleaned up; "
                            "use a `with`-scoped tempfile (delete=True, the default), remove the file "
                            "explicitly once it is no longer needed, or add "
                            "'# lint: tempfile-exempt - <reason>' if this is intentional."
                        ),
                    )
                )
        self.generic_visit(node)


def check_file(path: Path) -> list[Violation]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, line=1, column=0, message=f"failed to inspect file: {exc}")]

    source_lines = source.splitlines()
    visitor = _TempfileVisitor(path, source_lines)
    visitor.visit(tree)
    return visitor.violations


def run_check(targets: list[Path]) -> list[Violation]:
    violations: list[Violation] = []
    for target in targets:
        for py_file in sorted(target.rglob("*.py")):
            violations.extend(check_file(py_file))
    return violations


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("ERROR: usage: check_forbidden_delete_false_tempfile.py <dir> [<dir> ...]", file=sys.stderr)
        return 2

    targets = [Path(arg) for arg in args]
    for target in targets:
        if not target.is_dir():
            print(f"ERROR: target directory not found: {target}", file=sys.stderr)
            return 2

    violations = run_check(targets)

    if not violations:
        print("Forbidden delete=False tempfile check passed.")
        return 0

    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
