"""Check that asyncio.shield calls are paired with an explicit timeout guard."""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

EXEMPTION = "lint: shield-timeout-exempt -"
DEFAULT_TARGETS = (Path("filomesa"),)


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


class _ImportNames:
    def __init__(self) -> None:
        self.asyncio_names: set[str] = {"asyncio"}
        self.shield_names: set[str] = set()
        self.wait_for_names: set[str] = set()


def _collect_import_names(tree: ast.Module) -> _ImportNames:
    names = _ImportNames()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "asyncio":
                    names.asyncio_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "asyncio":
            for alias in node.names:
                local_name = alias.asname or alias.name
                if alias.name == "shield":
                    names.shield_names.add(local_name)
                elif alias.name == "wait_for":
                    names.wait_for_names.add(local_name)
    return names


def _call_name(call: ast.Call, names: _ImportNames) -> str | None:
    func = call.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id in names.asyncio_names and func.attr in {"shield", "wait_for"}:
            return func.attr
    if isinstance(func, ast.Name):
        if func.id in names.shield_names:
            return "shield"
        if func.id in names.wait_for_names:
            return "wait_for"
    return None


def _is_shield_call(node: ast.AST, names: _ImportNames) -> bool:
    return isinstance(node, ast.Call) and _call_name(node, names) == "shield"


def _is_wait_for_call(node: ast.AST, names: _ImportNames) -> bool:
    return isinstance(node, ast.Call) and _call_name(node, names) == "wait_for"


def _wait_for_has_timeout(call: ast.Call) -> bool:
    timeout_expr: ast.expr | None = call.args[1] if len(call.args) >= 2 else None
    for keyword in call.keywords:
        if keyword.arg == "timeout":
            timeout_expr = keyword.value
            break
    return timeout_expr is not None and not (isinstance(timeout_expr, ast.Constant) and timeout_expr.value is None)


def _has_inner_wait_for(shield_call: ast.Call, names: _ImportNames) -> bool:
    if not shield_call.args:
        return False
    inner_call = shield_call.args[0]
    return (
        isinstance(inner_call, ast.Call) and _is_wait_for_call(inner_call, names) and _wait_for_has_timeout(inner_call)
    )


def _is_first_arg(node: ast.AST, parent: ast.Call) -> bool:
    return bool(parent.args) and parent.args[0] is node


def _has_outer_wait_for(shield_call: ast.Call, parent_map: dict[ast.AST, ast.AST], names: _ImportNames) -> bool:
    parent = parent_map.get(shield_call)
    return (
        isinstance(parent, ast.Call)
        and _is_wait_for_call(parent, names)
        and _is_first_arg(shield_call, parent)
        and _wait_for_has_timeout(parent)
    )


def _has_exemption(source_lines: list[str], lineno: int) -> bool:
    line = source_lines[lineno - 1] if lineno <= len(source_lines) else ""
    marker_index = line.find(EXEMPTION)
    if marker_index < 0:
        return False
    return bool(line[marker_index + len(EXEMPTION) :].strip())


class _ShieldVisitor(ast.NodeVisitor):
    def __init__(
        self, path: Path, source_lines: list[str], names: _ImportNames, parent_map: dict[ast.AST, ast.AST]
    ) -> None:
        self._path = path
        self._source_lines = source_lines
        self._names = names
        self._parent_map = parent_map
        self.violations: list[Violation] = []

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        if not _is_shield_call(node, self._names):
            self.generic_visit(node)
            return

        if _has_inner_wait_for(node, self._names) or _has_outer_wait_for(node, self._parent_map, self._names):
            self.generic_visit(node)
            return

        if _has_exemption(self._source_lines, node.lineno):
            self.generic_visit(node)
            return

        self.violations.append(
            Violation(
                path=self._path,
                line=node.lineno,
                column=node.col_offset,
                message=(
                    "`asyncio.shield` must be guarded by `asyncio.wait_for`; use "
                    "`asyncio.shield(asyncio.wait_for(..., timeout=...))`, "
                    "`asyncio.wait_for(asyncio.shield(...), timeout=...)`, or "
                    "`# lint: shield-timeout-exempt - <reason>`."
                ),
            )
        )
        self.generic_visit(node)


def _parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def check_file(path: Path) -> list[Violation]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [Violation(path=path, line=1, column=0, message=f"failed to inspect file: {exc}")]

    visitor = _ShieldVisitor(
        path=path,
        source_lines=source.splitlines(),
        names=_collect_import_names(tree),
        parent_map=_parent_map(tree),
    )
    visitor.visit(tree)
    return visitor.violations


def _iter_python_files(targets: tuple[Path, ...]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        if target.is_file() and target.suffix == ".py":
            files.append(target)
        elif target.is_dir():
            files.extend(path for path in target.rglob("*.py") if not any(part.startswith(".") for part in path.parts))
    return sorted(set(files))


def run_check(targets: tuple[Path, ...] = DEFAULT_TARGETS) -> list[Violation]:
    violations: list[Violation] = []
    for path in _iter_python_files(targets):
        violations.extend(check_file(path))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check asyncio.shield calls have timeout guards.")
    parser.add_argument("targets", nargs="*", type=Path, default=list(DEFAULT_TARGETS))
    args = parser.parse_args(argv)

    violations = run_check(tuple(args.targets))
    if not violations:
        print("Async shield timeout check passed.")
        return 0

    for violation in violations:
        print(violation)
    return 1


if __name__ == "__main__":
    sys.exit(main())
