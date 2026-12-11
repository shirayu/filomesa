"""Check inline ignore comments for required metadata."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from pathlib import Path

from .models import Violation

# regex: justified - extracts the pyright diagnostic code and trailing reason text from an inline ignore comment
PYRIGHT_IGNORE_PATTERN = re.compile(
    r"#\s*pyright:\s*ignore(?P<detail>\[[^\]]+])?(?P<reason>[^\n]*)",
)
# regex: justified - matches forbidden bare "type: ignore" comments regardless of an attached diagnostic code
TYPE_IGNORE_PATTERN = re.compile(r"#\s*type:\s*ignore(?:\[[^\]]+])?")


def _iter_comment_matches(
    pattern: re.Pattern[str],
    segment: str,
    base_line: int,
    base_col: int,
    seen_positions: set[tuple[int, int, str]],
) -> Iterable[tuple[int, int, re.Match[str]]]:
    for match in pattern.finditer(segment):
        before = segment[: match.start()]
        line_offset = before.count("\n")
        if line_offset == 0:
            lineno = base_line
            col_offset = base_col + len(before)
        else:
            lineno = base_line + line_offset
            col_offset = len(before.split("\n")[-1])

        position_key = (lineno, col_offset, pattern.pattern)
        if position_key in seen_positions:
            continue
        seen_positions.add(position_key)
        yield lineno, col_offset, match


def check_inline_ignore_comments(path: Path, content: str, tree: ast.AST) -> list[Violation]:
    """Detect forbidden inline ignore directives and enforce metadata requirements."""

    if "pyright: ignore" not in content and "type: ignore" not in content:
        return []

    violations: list[Violation] = []
    seen_positions: set[tuple[int, int, str]] = set()
    source_lines = content.encode().splitlines(keepends=True)

    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue

        base_line = getattr(node, "lineno", None)
        base_col = getattr(node, "col_offset", 0)
        end_line = getattr(node, "end_lineno", None)
        end_col = getattr(node, "end_col_offset", None)
        if base_line is None or end_line is None or end_col is None:
            continue

        statement_lines = source_lines[base_line - 1 : end_line]
        if not statement_lines:
            continue
        statement_lines[0] = statement_lines[0][base_col:]
        statement_lines[-1] = statement_lines[-1][: end_col - (base_col if base_line == end_line else 0)]
        segment = b"".join(statement_lines).decode()
        if "pyright: ignore" not in segment and "type: ignore" not in segment:
            continue

        violations.extend(_collect_pyright_violations(path, segment, base_line, base_col, seen_positions))
        violations.extend(_collect_type_ignore_violations(path, segment, base_line, base_col, seen_positions))

    return violations


def _collect_pyright_violations(
    path: Path, segment: str, base_line: int, base_col: int, seen_positions: set[tuple[int, int, str]]
) -> list[Violation]:
    pyright_violations: list[Violation] = []
    for lineno, col_offset, match in _iter_comment_matches(
        PYRIGHT_IGNORE_PATTERN, segment, base_line, base_col, seen_positions
    ):
        detail = match.group("detail")
        reason = (match.group("reason") or "").strip()

        if not detail:
            pyright_violations.append(
                Violation(
                    path=path,
                    lineno=lineno,
                    col_offset=col_offset,
                    message="pyright: ignore must target a specific diagnostic "
                    "like '# pyright: ignore[reportUnknownArgumentType]'.",
                )
            )
            continue

        if reason.startswith("#"):
            reason = reason[1:].strip()

        if not reason:
            pyright_violations.append(
                Violation(
                    path=path,
                    lineno=lineno,
                    col_offset=col_offset,
                    message="pyright: ignore must include a justification comment after the diagnostic, "
                    "e.g. '# pyright: ignore[reportUnknownArgumentType]  # reason for suppression'.",
                )
            )
    return pyright_violations


def _collect_type_ignore_violations(
    path: Path, segment: str, base_line: int, base_col: int, seen_positions: set[tuple[int, int, str]]
) -> list[Violation]:
    type_ignore_violations: list[Violation] = []
    for lineno, col_offset, _match in _iter_comment_matches(
        TYPE_IGNORE_PATTERN, segment, base_line, base_col, seen_positions
    ):
        type_ignore_violations.append(
            Violation(
                path=path,
                lineno=lineno,
                col_offset=col_offset,
                message="type: ignore is forbidden; use an explicit "
                "'pyright: ignore[...]  # reason' suppression instead.",
            )
        )
    return type_ignore_violations
