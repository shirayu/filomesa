"""Check that queries joining ChatSession filter by ChatSession.user_id.

`ChatMessage.user_id` and `ChatSession.user_id` agree by application
convention only (no DB constraint enforces it). Existing owner-scoped
queries (chat_session.py, workflow_execution.py) consistently filter on
`ChatSession.user_id` directly rather than relying on a joined table's
`user_id` column. A repository function that joins ChatSession and accepts
a caller-supplied `user_id` but never filters `ChatSession.user_id`
against it is a latent authorization gap if the join-table assumption
ever breaks.

This is a lightweight static check limited to
filomesa/infrastructure/database/repositories/, matching the "domain
must not depend on infrastructure" boundary — the rule itself lives in a
script, not in application code.

False positives are expected (join paths are not fully traceable via
AST). Suppress with:
    # lint-ignore: chat-session-ownership-filter - <reason>
on the line containing the function definition.

Run:
  python scripts/lint/py/architecture/check_chat_session_ownership_filter.py
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


_TARGET_DIR = Path("filomesa/infrastructure/database/repositories")
_IGNORE_COMMENT = "lint-ignore: chat-session-ownership-filter"


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    file: Path
    function_name: str
    line: int

    def __str__(self) -> str:
        return (
            f"{self.file}:{self.line}  [{self.function_name}]  "
            "joins ChatSession but does not filter ChatSession.user_id against "
            "the user_id argument. Add ChatSession.user_id == <user_id> to .where(...), "
            "or suppress with '# lint-ignore: chat-session-ownership-filter - <reason>'."
        )


def _chat_session_local_names(tree: ast.Module) -> set[str]:
    """Return local names bound to the ChatSession model via import (including aliases)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "ChatSession":
                    names.add(alias.asname or alias.name)
    return names


def _call_func_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def _joins_chat_session(func_node: ast.AST, chat_session_names: set[str]) -> bool:
    """Return True if any .join(...)/.select_from(...) call references ChatSession."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        if _call_func_name(node) not in ("join", "select_from"):
            continue
        for arg in node.args:
            for sub in ast.walk(arg):
                if isinstance(sub, ast.Name) and sub.id in chat_session_names:
                    return True
    return False


def _is_user_id_param(name: str) -> bool:
    return name == "user_id"


def _has_chat_session_user_id_filter(func_node: ast.AST, chat_session_names: set[str], user_id_param: str) -> bool:
    """Return True if any .where(...)/.filter(...) call compares ChatSession.user_id to user_id_param."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        if _call_func_name(node) not in ("where", "filter"):
            continue
        for arg in list(node.args) + [kw.value for kw in node.keywords]:
            for sub in ast.walk(arg):
                if not isinstance(sub, ast.Compare):
                    continue
                if _compare_is_chat_session_user_id(sub, chat_session_names, user_id_param):
                    return True
    return False


def _compare_is_chat_session_user_id(compare: ast.Compare, chat_session_names: set[str], user_id_param: str) -> bool:
    operands = [compare.left, *compare.comparators]
    if len(operands) != 2:
        return False
    left, right = operands
    return (_is_chat_session_user_id_attr(left, chat_session_names) and _references_name(right, user_id_param)) or (
        _is_chat_session_user_id_attr(right, chat_session_names) and _references_name(left, user_id_param)
    )


def _unwrap_cast(node: ast.expr) -> ast.expr:
    """Unwrap `cast(SomeType, expr)` / `typing.cast(SomeType, expr)` down to `expr`."""
    if isinstance(node, ast.Call) and _call_func_name(node) == "cast" and len(node.args) == 2:
        return node.args[1]
    return node


def _is_chat_session_user_id_attr(node: ast.expr, chat_session_names: set[str]) -> bool:
    node = _unwrap_cast(node)
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "user_id"
        and isinstance(node.value, ast.Name)
        and node.value.id in chat_session_names
    )


def _references_name(node: ast.expr, name: str) -> bool:
    node = _unwrap_cast(node)
    return isinstance(node, ast.Name) and node.id == name


def _has_ignore_comment(source_lines: list[str], lineno: int) -> bool:
    """Check the function definition line and the line immediately preceding it."""
    for candidate in (lineno - 1, lineno - 2):
        if 0 <= candidate < len(source_lines) and _IGNORE_COMMENT in source_lines[candidate]:
            return True
    return False


def check_file(path: Path, root: Path) -> list[Violation]:
    source = (root / path).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    source_lines = source.splitlines()
    chat_session_names = _chat_session_local_names(tree)
    if not chat_session_names:
        return []

    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
            continue

        param_names = [arg.arg for arg in node.args.args] + [arg.arg for arg in node.args.kwonlyargs]
        user_id_params = [name for name in param_names if _is_user_id_param(name)]
        if not user_id_params:
            continue

        if not _joins_chat_session(node, chat_session_names):
            continue

        if _has_chat_session_user_id_filter(node, chat_session_names, user_id_params[0]):
            continue

        if _has_ignore_comment(source_lines, node.lineno):
            continue

        violations.append(Violation(file=path, function_name=node.name, line=node.lineno))

    return violations


def run_check(root: Path | None = None) -> list[Violation]:
    if root is None:
        root = _repo_root()
    target_dir = root / _TARGET_DIR
    violations: list[Violation] = []
    for path in sorted(target_dir.glob("*.py")):
        violations.extend(check_file(path.relative_to(root), root))
    return violations


def main() -> int:
    violations = run_check()
    if not violations:
        print("ChatSession ownership filter check passed.")
        return 0
    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
