"""Detect hardcoded `/tmp` path literals in Python test files.

A literal `/tmp` (or `/tmp/...`) string easily gets mistaken for a real,
writable location. Even when the value is only used as a mock/stub attribute
and never touches the filesystem, it invites confusion with the system temp
directory and with actual `tempfile`-based fixtures (`tmp_path`, `tmp_path_factory`).

Tests that need a real temporary directory should use the `tmp_path` /
`tmp_path_factory` pytest fixtures. Tests that only need a placeholder path
value (e.g. for a mocked attribute) should use a clearly non-existent path
such as `/nonexistent/...` instead of `/tmp/...`.

A violation is reported for any string constant equal to `/tmp` or starting
with `/tmp/`, found anywhere in a test file's AST (string literals, f-string
parts, etc.).

Lines carrying a trailing `# lint: tmp-path-exempt - <reason>` comment are skipped.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

EXEMPT_COMMENT_PREFIX = "# lint: tmp-path-exempt -"


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


_TMP_ROOT = "/" + "tmp"  # lint: tmp-path-exempt - detector pattern, not a real path


def _is_tmp_literal(value: object) -> bool:
    return isinstance(value, str) and (value == _TMP_ROOT or value.startswith(_TMP_ROOT + "/"))


def _is_exempted(source_lines: list[str], lineno: int) -> bool:
    line = source_lines[lineno - 1] if 0 < lineno <= len(source_lines) else ""
    return EXEMPT_COMMENT_PREFIX in line


class _TmpPathVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, source_lines: list[str]) -> None:
        self._path = path
        self._source_lines = source_lines
        self.violations: list[Violation] = []

    def visit_Constant(self, node: ast.Constant) -> None:  # noqa: N802 - ast API naming
        if _is_tmp_literal(node.value) and not _is_exempted(self._source_lines, node.lineno):
            self.violations.append(
                Violation(
                    path=self._path,
                    line=node.lineno,
                    column=node.col_offset,
                    message=(
                        f"hardcoded '{node.value}' path literal; use the tmp_path/tmp_path_factory "
                        "pytest fixture for real filesystem access, or a clearly non-existent path "
                        "such as '/nonexistent/...' for placeholder/mock values, or add "
                        "'# lint: tmp-path-exempt - <reason>' if this is intentional."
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
    visitor = _TmpPathVisitor(path, source_lines)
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
        print("ERROR: usage: check_hardcoded_tmp_path.py <dir> [<dir> ...]", file=sys.stderr)
        return 2

    targets = [Path(arg) for arg in args]
    for target in targets:
        if not target.is_dir():
            print(f"ERROR: target directory not found: {target}", file=sys.stderr)
            return 2

    violations = run_check(targets)

    if not violations:
        print("Hardcoded /tmp path check passed.")
        return 0

    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
