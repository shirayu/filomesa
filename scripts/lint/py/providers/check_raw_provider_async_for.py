"""Detect raw `async for` over upstream iterators in provider streaming code.

Provider streaming methods must wrap upstream iterators with a per-read timeout
(e.g. asyncio.timeout / asyncio.wait_for) to prevent stalled streams from
blocking the event loop indefinitely.

A violation is reported when an async function in a provider file contains a
plain `async for` loop whose iterable is not a known-safe source.

Safe iterable sources (not flagged):
- Calls whose function/method name is in SAFE_ITER_SOURCES — these are
  known-timeout-guarded generators or utility generators that process
  pre-read text rather than raw upstream sockets.
- Any `async for` inside a function that itself uses asyncio.timeout or
  asyncio.wait_for (the function manages its own deadline).
- Functions whose own name is in SAFE_ITER_SOURCES (they are the utility
  generators — flagging them would be circular).
- Lines carrying a trailing `# lint: allow-raw-async-for - <reason>` comment.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


TARGET_DIR = Path("filomesa/infrastructure/providers")

# Names of callables whose return value is already timeout-guarded, OR utility
# generators that process pre-read text/lines rather than the raw upstream socket.
# An `async for x in <name>(...)` loop is never flagged.
# A function whose own name is in this set is also never flagged (it IS the safe generator).
SAFE_ITER_SOURCES: frozenset[str] = frozenset(
    {
        # Handler-layer stream_chat — already wraps reads with asyncio.timeout
        "stream_chat",
        # Internal method that delegates to asyncio.timeout-guarded reads
        "_stream_response",
        # Utility generators: operate on pre-read text/lines, not raw sockets
        "iter_sse_events",
        "iter_json_array_payloads",
        # SSE line reader — wraps aiter_lines() with asyncio.timeout internally
        "_iter_lines_with_timeout",
    }
)

TIMEOUT_CALL_NAMES: frozenset[str] = frozenset({"timeout", "wait_for"})


def _has_timeout_guard(func_node: ast.AsyncFunctionDef) -> bool:
    """Return True if the function body uses asyncio.timeout / asyncio.wait_for."""
    for node in ast.walk(func_node):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in TIMEOUT_CALL_NAMES:
                return True
            if isinstance(func, ast.Name) and func.id in TIMEOUT_CALL_NAMES:
                return True
    return False


def _iter_call_name(iter_node: ast.expr) -> str | None:
    """Return the function/method name used as the iterable in `async for`, if any."""
    if not isinstance(iter_node, ast.Call):
        return None
    func = iter_node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _get_inline_allowance(source_lines: list[str], lineno: int) -> bool:
    line = source_lines[lineno - 1] if lineno <= len(source_lines) else ""
    return line_allows_rule(parse_python_exemption(line), "allow-raw-async-for")


class Violation:
    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


class _DirectAsyncForCollector(ast.NodeVisitor):
    """Collect `async for` nodes that are direct children of a given function scope."""

    def __init__(self) -> None:
        self.nodes: list[ast.AsyncFor] = []

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:  # noqa: N802
        self.nodes.append(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        # Stop descent into nested async functions.
        pass

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        pass


class _ProviderVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, source_lines: list[str]) -> None:
        self._path = path
        self._source_lines = source_lines
        self.violations: list[Violation] = []

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        # Skip functions that are themselves known-safe generators.
        if node.name in SAFE_ITER_SOURCES:
            self.generic_visit(node)
            return

        # Skip functions that manage their own timeouts.
        if _has_timeout_guard(node):
            self.generic_visit(node)
            return

        collector = _DirectAsyncForCollector()
        for child in ast.iter_child_nodes(node):
            collector.visit(child)

        for async_for in collector.nodes:
            if _get_inline_allowance(self._source_lines, async_for.lineno):
                continue
            iter_name = _iter_call_name(async_for.iter)
            if iter_name in SAFE_ITER_SOURCES:
                continue
            self.violations.append(
                Violation(
                    path=self._path,
                    line=async_for.lineno,
                    column=async_for.col_offset,
                    message=(
                        f"raw `async for` in '{node.name}' without a timeout guard; "
                        "wrap the upstream iterator with asyncio.timeout() / asyncio.wait_for(), "
                        "or route through a known-safe generator (see SAFE_ITER_SOURCES in the script), "
                        "or add '# lint: allow-raw-async-for - <reason>' if this is intentionally safe."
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
    visitor = _ProviderVisitor(path, source_lines)
    visitor.visit(tree)
    return visitor.violations


def run_check(target: Path = _repo_root() / TARGET_DIR) -> list[Violation]:
    violations: list[Violation] = []
    for py_file in sorted(target.glob("*.py")):
        violations.extend(check_file(py_file))
    return violations


def main() -> int:
    root = _repo_root()
    target = root / TARGET_DIR

    if not target.is_dir():
        print(f"ERROR: target directory not found: {target}", file=sys.stderr)
        return 2

    violations = run_check(target)

    if not violations:
        print("Raw provider async-for check passed.")
        return 0

    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
