"""Ensure project code avoids forbidden Python modules and types."""

from __future__ import annotations

import argparse
import ast
import io
import os
import sys
from collections.abc import Iterable
from pathlib import Path

from .comment_checker import check_inline_ignore_comments
from .models import Violation
from .visitor import ForbiddenUsageVisitor

# Allow importing from this script when run from different locations
if __name__ != "__main__":
    # When imported as a module, ensure check_forbidden_usage package is importable
    _script_dir = Path(__file__).parent
    if str(_script_dir) not in sys.path:
        sys.path.insert(0, str(_script_dir))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fail if python files use forbidden modules or types.")
    parser.add_argument("roots", nargs="+", help="Directories or files to scan.")
    return parser.parse_args()


def iter_python_files(root: Path) -> Iterable[Path]:
    if root.is_file() and root.suffix == ".py":
        yield root
        return
    for path in root.rglob("*.py"):
        if path.is_file():
            yield path


def is_test_or_script_file(path: Path) -> bool:
    """Check if the file is a test file or script where print() is allowed."""
    if "tests/" in str(path) or path.name.startswith("test_"):
        return True
    if "scripts/" in str(path):
        return True
    return False


def check_forbidden_usage(path: Path, tree: ast.AST) -> list[Violation]:
    is_test_or_script = is_test_or_script_file(path)
    allow_print = is_test_or_script
    is_test = "tests/" in str(path) or path.name.startswith("test_")
    visitor = ForbiddenUsageVisitor(path, allow_print=allow_print, is_test_file=is_test)
    visitor.visit(tree)
    return visitor.violations


def check_file(path: Path) -> list[Violation]:
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [
            Violation(path=path, lineno=1, col_offset=0, message="unable to decode file with UTF-8"),
        ]

    try:
        tree = ast.parse(content, type_comments=True)
    except SyntaxError as exc:  # pragma: no cover - guardrail
        lineno = exc.lineno or 1
        col_offset = (exc.offset or 1) - 1
        return [
            Violation(path=path, lineno=lineno, col_offset=col_offset, message=f"failed to parse file: {exc.msg}"),
        ]

    violations = check_inline_ignore_comments(path, content, tree)
    violations.extend(check_forbidden_usage(path, tree))
    return violations


def main() -> int:
    """Main entry point for checking forbidden usage."""
    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass

    args = parse_args()
    roots = [Path(root).resolve() for root in args.roots]

    violations: list[Violation] = []
    for root in roots:
        for file_path in iter_python_files(root):
            violations.extend(check_file(file_path))

    if violations:
        for violation in violations:
            print(violation)
        print("Found forbidden usage.", file=sys.stderr)
        return 1

    print("No forbidden usage detected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
