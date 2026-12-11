"""Check chat use cases keep user-owned ID lookups owner-scoped.

This guard is intentionally narrow. It does not try to prove authorization for
all resources; it catches easy regressions where chat use cases fetch
user-owned sessions/messages by ID without using the owner-scoped helper or
session-scoped message lookup.

Broaden this only after another resource family has owner-scoped repository
methods, migrated normal use cases, and documented ID-only exceptions. A broad
`get_*_by_id` ban would incorrectly catch authentication, admin/maintenance,
provider configuration, workflow preset, and user identity paths.

Suppress a reviewed false positive with:
    # lint-ignore: chat-usecase-owner-scope - <reason>
on the line containing the function definition.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.ast_utils import attribute_path as _attribute_path


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


_TARGET_DIR = Path("filomesa/usecase/chat")
_IGNORE_COMMENT = "lint-ignore: chat-usecase-owner-scope"


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    file: Path
    function_name: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}  [{self.function_name}]  {self.message}"


def _calls_attr(func_node: ast.AST, suffix: tuple[str, ...]) -> bool:
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        path = _attribute_path(node.func)
        if path[-len(suffix) :] == suffix:
            return True
    return False


def _has_ignore_comment(source_lines: list[str], lineno: int) -> bool:
    for candidate in (lineno - 1, lineno - 2):
        if 0 <= candidate < len(source_lines) and _IGNORE_COMMENT in source_lines[candidate]:
            return True
    return False


def _check_function(path: Path, node: ast.AsyncFunctionDef | ast.FunctionDef) -> list[Violation]:
    violations: list[Violation] = []
    uses_raw_session_lookup = _calls_attr(node, ("chat_session_query", "get_session_by_id"))
    has_session_owner_guard = _calls_attr(node, ("get_session_for_user",)) or _calls_attr(
        node,
        ("chat_session_query", "get_session_by_id_for_user"),
    )
    if uses_raw_session_lookup and not has_session_owner_guard:
        violations.append(
            Violation(
                file=path,
                function_name=node.name,
                line=node.lineno,
                message=(
                    "uses chat_session_query.get_session_by_id without get_session_for_user "
                    "or get_session_by_id_for_user"
                ),
            )
        )

    uses_raw_message_lookup = _calls_attr(
        node,
        ("chat_message_query", "get_message_by_id"),
    ) or _calls_attr(
        node,
        ("chat_message_by_id_query", "get_message_by_id"),
    )
    has_message_session_guard = _calls_attr(node, ("chat_message_query", "get_message_in_session")) or _calls_attr(
        node,
        ("chat_message_by_id_query", "get_message_in_session"),
    )
    if uses_raw_message_lookup and not has_message_session_guard:
        violations.append(
            Violation(
                file=path,
                function_name=node.name,
                line=node.lineno,
                message="uses get_message_by_id without get_message_in_session",
            )
        )
    return violations


def check_file(path: Path, root: Path) -> list[Violation]:
    source = (root / path).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    source_lines = source.splitlines()
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
            continue
        if _has_ignore_comment(source_lines, node.lineno):
            continue
        violations.extend(_check_function(path, node))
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
        print("Chat use case owner-scope check passed.")
        return 0
    for violation in violations:
        print(violation)
    return 1


if __name__ == "__main__":
    sys.exit(main())
