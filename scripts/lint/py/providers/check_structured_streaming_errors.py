"""Detect lossy exception stringification and final-metadata leakage in streaming error emitters."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


TARGET_FILES = (Path("filomesa/infrastructure/providers/streaming_handler.py"),)


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    column: int
    message: str


def _is_str_of_name(node: ast.AST, exception_name: str) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "str"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id == exception_name
    )


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


# Names of callables that must not be called inside an except block because they
# emit normal final-metadata (finish_reason etc.) which signals success to clients.
_FINAL_METADATA_EMITTERS: frozenset[str] = frozenset({"build_final_metadata"})

# String literals that, when yielded inside an except block, signal a normal
# completion to the client and must be forbidden.
_FORBIDDEN_YIELD_SUBSTRINGS: tuple[str, ...] = ('"finish_reason": "stop"', "finish_reason: stop")


def _contains_forbidden_yield_string(node: ast.Expr) -> bool:
    """Return True if the expression is a yield of a string that looks like final metadata."""
    if not isinstance(node.value, ast.Yield):
        return False
    val = node.value.value
    if not isinstance(val, ast.Constant) or not isinstance(val.value, str):
        return False
    return any(forbidden in val.value for forbidden in _FORBIDDEN_YIELD_SUBSTRINGS)


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: Path) -> None:
        self._path = path
        self.violations: list[Violation] = []
        self._exception_names: list[str] = []
        self._in_except: bool = False

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:  # noqa: N802
        prev_in_except = self._in_except
        self._in_except = True
        if node.name:
            self._exception_names.append(node.name)
            for statement in node.body:
                self.visit(statement)
            self._exception_names.pop()
        else:
            self.generic_visit(node)
        self._in_except = prev_in_except

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        if self._in_except:
            name = _call_name(node)
            if name in _FINAL_METADATA_EMITTERS:
                self.violations.append(
                    Violation(
                        path=self._path,
                        line=node.lineno,
                        column=node.col_offset,
                        message=(
                            f"'{name}' must not be called inside an except block; "
                            "final metadata signals success and must not appear on error/timeout paths"
                        ),
                    )
                )

        if not self._exception_names:
            self.generic_visit(node)
            return

        name = _call_name(node)
        if name not in {"_format_stream_error", "StreamingErrorDetail"}:
            self.generic_visit(node)
            return

        for exception_name in self._exception_names:
            message_arg = node.args[0] if name == "_format_stream_error" and node.args else None
            if message_arg is not None and _is_str_of_name(message_arg, exception_name):
                self.violations.append(
                    Violation(
                        path=self._path,
                        line=node.lineno,
                        column=node.col_offset,
                        message=(
                            "streaming error emitter must not use str(exception) as detail; preserve structured fields"
                        ),
                    )
                )
                break

            for keyword in node.keywords:
                if keyword.arg == "detail" and _is_str_of_name(keyword.value, exception_name):
                    self.violations.append(
                        Violation(
                            path=self._path,
                            line=node.lineno,
                            column=node.col_offset,
                            message=(
                                "streaming error emitter must not use str(exception) "
                                "as detail; preserve structured fields"
                            ),
                        )
                    )
                    break

        self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> None:  # noqa: N802
        if self._in_except and _contains_forbidden_yield_string(node):
            self.violations.append(
                Violation(
                    path=self._path,
                    line=node.lineno,
                    column=node.col_offset,
                    message=(
                        "final-metadata string (finish_reason: stop) must not be yielded inside an except block; "
                        "it signals success and must not appear on error/timeout paths"
                    ),
                )
            )
        self.generic_visit(node)


def check_file(path: Path) -> list[Violation]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, line=1, column=0, message=f"failed to inspect file: {exc}")]

    visitor = _Visitor(path)
    visitor.visit(tree)
    return visitor.violations


def run_check(root: Path | None = None) -> list[Violation]:
    resolved_root = root if root is not None else _repo_root()
    violations: list[Violation] = []
    for relative_path in TARGET_FILES:
        violations.extend(check_file(resolved_root / relative_path))
    return violations


def main() -> int:
    violations = run_check()

    if not violations:
        print("Structured streaming error check passed.")
        return 0

    for violation in violations:
        print(f"{violation.path}:{violation.line}:{violation.column} {violation.message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
