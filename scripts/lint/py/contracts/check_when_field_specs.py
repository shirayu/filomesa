"""Detect literal tuple assignments to *_VALUES constants in workflow_when_fields.py.

All *_VALUES constants must be derived from a StrEnum via _enum_values(...) to
keep the Python source as the single source of truth. Hardcoded string tuples
are reported as violations.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

TARGET_FILE = Path("filomesa/domain/value_objects/workflow_when_fields.py")

KNOWN_LIMITATIONS = """
Known limitations:
  - Only inspects the single target file; does not follow imports.
"""


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


def _is_literal_tuple(node: ast.expr) -> bool:
    """Return True if node is a tuple containing at least one string constant."""
    if not isinstance(node, ast.Tuple):
        return False
    return any(isinstance(elt, ast.Constant) and isinstance(elt.value, str) for elt in node.elts)


def check_file(path: Path) -> list[Violation]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, line=1, column=0, message=f"failed to parse file: {exc}")]

    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name):
                continue
            if not target.id.endswith("_VALUES"):
                continue
            if _is_literal_tuple(node.value):
                violations.append(
                    Violation(
                        path=path,
                        line=node.lineno,
                        column=node.col_offset,
                        message=(
                            f"{target.id} is a literal string tuple; "
                            "derive it from a StrEnum via _enum_values(...) instead."
                        ),
                    )
                )
    return violations


def run_check() -> list[Violation]:
    root = _repo_root()
    target = root / TARGET_FILE
    if not target.is_file():
        return [Violation(path=target, line=1, column=0, message="target file not found")]
    return check_file(target)


def main() -> int:
    print(KNOWN_LIMITATIONS.strip())
    violations = run_check()
    if not violations:
        print("when-field-specs check passed.")
        return 0
    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
