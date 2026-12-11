"""Find SQL strings passed directly to database execution APIs."""

from __future__ import annotations

import ast
from pathlib import Path

from pydantic import BaseModel, ConfigDict

_EXECUTION_METHODS = frozenset({"execute", "exec_driver_sql", "executemany", "fetch", "fetchrow", "fetchval"})
_EXEMPTION = "lint: raw-sql-exempt -"
_GENERIC_REASONS = frozenset(
    {
        "database specific",
        "db specific",
        "necessary",
        "needed",
        "postgresql",
        "postgres specific",
        "raw sql needed",
        "required",
    }
)


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _called_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_text_call(node: ast.expr) -> bool:
    return isinstance(node, ast.Call) and _called_name(node.func) == "text"


def _is_string_expression(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, (ast.Add, ast.Mod))
    if isinstance(node, ast.Call):
        return _is_text_call(node) or (isinstance(node.func, ast.Attribute) and node.func.attr == "format")
    return False


def _reason_for_line(source_lines: list[str], line: int) -> str | None:
    if line < 2:
        return None
    comment = source_lines[line - 2].strip()
    marker = comment.find(_EXEMPTION)
    if marker < 0:
        return None
    reason = comment[marker + len(_EXEMPTION) :].strip()
    normalized = " ".join(reason.lower().replace("-", " ").split())
    if len(reason) < 16 or normalized in _GENERIC_REASONS:
        return ""
    return reason


def _has_loop_exemption(
    node: ast.Call,
    parent_map: dict[ast.AST, ast.AST],
    source_lines: list[str],
) -> bool:
    current: ast.AST | None = node
    while current is not None:
        current = parent_map.get(current)
        if isinstance(current, ast.For | ast.AsyncFor | ast.While):
            return _reason_for_line(source_lines, current.lineno) is not None and bool(
                _reason_for_line(source_lines, current.lineno)
            )
    return False


def check_file(path: Path, root: Path) -> list[Violation]:
    source_path = root / path
    try:
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, line=1, message=f"failed to inspect file: {exc}")]

    source_lines = source.splitlines()
    parent_map = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _called_name(node.func) not in _EXECUTION_METHODS or not node.args:
            continue
        if not _is_string_expression(node.args[0]):
            continue

        reason = _reason_for_line(source_lines, node.lineno)
        if reason is not None and reason:
            continue
        if reason is None and _has_loop_exemption(node, parent_map, source_lines):
            continue
        detail = "missing" if reason is None else "invalid"
        method = _called_name(node.func) or "execute"
        violations.append(
            Violation(
                path=path,
                line=node.lineno,
                message=(
                    f"{method} receives a SQL string; "
                    f"use a SQLAlchemy expression or add a concrete {_EXEMPTION} <reason> immediately above "
                    f"the call ({detail} exemption)"
                ),
            )
        )
    return violations


def _python_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for target in (root / "filomesa", root / "database_migrations"):
        if target.is_file() and target.suffix == ".py":
            files.append(target.relative_to(root))
        elif target.is_dir():
            files.extend(
                path.relative_to(root)
                for path in target.rglob("*.py")
                if not any(part.startswith(".") for part in path.parts)
                and "tests" not in path.parts
                and not path.name.startswith("test_")
            )
    return sorted(files)


def run_check(root: Path) -> list[Violation]:
    return [violation for path in _python_files(root) for violation in check_file(path, root)]
