"""Check that all SQLModel ForeignKey definitions have an explicit ondelete rule.

Every FK must appear in one of two allowlists:
  REQUIRED_CASCADE  — FKs that must use ON DELETE CASCADE
  REQUIRED_SET_NULL — FKs that must use ON DELETE SET NULL

A FK found in neither list is reported as a violation, forcing a deliberate
decision before the new FK can be merged.  Adding a FK to ALLOWED_NO_ACTION
is intentionally not provided; use one of the two lists above.

Run:
  python scripts/lint/py/architecture/check_fk_delete_rules.py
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


# ---------------------------------------------------------------------------
# Allowlists — every FK in the codebase must appear in exactly one list.
# Key: (file_stem, class_name, field_name)
# ---------------------------------------------------------------------------

# These FKs must specify ondelete="CASCADE".
REQUIRED_CASCADE: frozenset[tuple[str, str, str]] = frozenset(
    {
        # user-owned data: deleted when the user is deleted
        ("user_models", "UserSetting", "user_id"),
        ("user_models", "UserWorkflow", "user_id"),
        ("user_models", "ApiKey", "created_by"),
        ("chat_models", "ChatSession", "user_id"),
        ("chat_models", "ChatMessage", "session_id"),
        ("chat_models", "ChatMessage", "user_id"),
        ("auth_models", "RefreshSession", "user_id"),
        ("auth_models", "AuthSession", "user_id"),
        ("user_models", "LocalCredential", "user_id"),
        ("user_models", "FederatedIdentity", "user_id"),
        # session-owned workflow history: deleted when the chat session is deleted
        ("workflow_models", "WorkflowExecution", "session_id"),
        ("workflow_models", "WorkflowExecution", "action_id"),
        ("workflow_models", "WorkflowExecutionStep", "execution_id"),
    }
)

# These FKs must specify ondelete="SET NULL".
REQUIRED_SET_NULL: frozenset[tuple[str, str, str]] = frozenset(
    {
        # self-referential lineage links: cleared when the source message is deleted
        ("chat_models", "ChatMessage", "continuation_source_message_id"),
        ("chat_models", "ChatMessage", "edited_source_message_id"),
        ("chat_models", "ChatMessage", "parent_chat_message_id"),
        # self-referential rotation chain: cleared when predecessor token is deleted
        ("auth_models", "RefreshSession", "rotated_from_id"),
        # access-session linkage is cleared if the refresh session row is removed
        ("auth_models", "AuthSession", "refresh_session_id"),
    }
)

# FKs managed by the application layer (not DB-level cascade).
# New entries here require an explicit comment explaining why.
ALLOWED_NO_ACTION: frozenset[tuple[str, str, str]] = frozenset(
    {
        # workflow execution history preserves the epoch identity that admitted
        # the append; epoch rows are append-only operator control state.
        ("workflow_models", "WorkflowExecution", "action_write_epoch_id"),
    }
)

_MODEL_FILES: tuple[Path, ...] = (
    Path("filomesa/infrastructure/database/auth_models.py"),
    Path("filomesa/infrastructure/database/user_models.py"),
    Path("filomesa/infrastructure/database/chat_models.py"),
    Path("filomesa/infrastructure/database/workflow_models.py"),
)


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    file: Path
    class_name: str
    field_name: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}  [{self.class_name}.{self.field_name}]  {self.message}"


# ---------------------------------------------------------------------------
# AST helpers
# ---------------------------------------------------------------------------


def _get_ondelete(call_node: ast.Call) -> str | None:
    """Return the ondelete= string from a ForeignKey(...) call, or None."""
    for kw in call_node.keywords:
        if kw.arg == "ondelete" and isinstance(kw.value, ast.Constant):
            return str(kw.value.value).upper()
    return None


def _contains_foreignkey(node: ast.expr) -> tuple[bool, str | None]:
    """Return (has_fk, ondelete_value) by walking an expression."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name == "ForeignKey":
                return True, _get_ondelete(child)
    return False, None


def _uses_plain_foreign_key_shorthand(node: ast.expr) -> bool:
    """Return True if Field(foreign_key="...") shorthand is used (no ondelete)."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
    if name != "Field":
        return False
    for kw in node.keywords:
        if kw.arg == "foreign_key":
            return True
    return False


# ---------------------------------------------------------------------------
# Core check
# ---------------------------------------------------------------------------


def check_file(path: Path, root: Path) -> list[Violation]:
    source = (root / path).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    violations: list[Violation] = []
    file_stem = path.stem

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        class_name = node.name

        for item in node.body:
            if not isinstance(item, ast.AnnAssign):
                continue
            if not isinstance(item.target, ast.Name):
                continue
            field_name = item.target.id
            value = item.value
            if value is None:
                continue

            key = (file_stem, class_name, field_name)

            # Case 1: plain Field(foreign_key="...") shorthand — always a violation
            if _uses_plain_foreign_key_shorthand(value):
                violations.append(
                    Violation(
                        file=path,
                        class_name=class_name,
                        field_name=field_name,
                        message=(
                            "uses Field(foreign_key=...) shorthand which cannot specify ondelete. "
                            "Use sa_column=Column(ForeignKey(..., ondelete=...)) instead."
                        ),
                    )
                )
                continue

            has_fk, ondelete = _contains_foreignkey(value)
            if not has_fk:
                continue

            # Case 2: FK with explicit ondelete — validate against allowlists
            if ondelete is not None:
                if ondelete == "CASCADE" and key not in REQUIRED_CASCADE:
                    violations.append(
                        Violation(
                            file=path,
                            class_name=class_name,
                            field_name=field_name,
                            message="has ondelete='CASCADE' but is not in REQUIRED_CASCADE allowlist.",
                        )
                    )
                elif ondelete == "SET NULL" and key not in REQUIRED_SET_NULL:
                    violations.append(
                        Violation(
                            file=path,
                            class_name=class_name,
                            field_name=field_name,
                            message="has ondelete='SET NULL' but is not in REQUIRED_SET_NULL allowlist.",
                        )
                    )
                continue

            # Case 3: FK with no ondelete — must be in ALLOWED_NO_ACTION
            if key not in ALLOWED_NO_ACTION:
                violations.append(
                    Violation(
                        file=path,
                        class_name=class_name,
                        field_name=field_name,
                        message=(
                            "ForeignKey has no ondelete rule and is not in any allowlist. "
                            "Add to REQUIRED_CASCADE, REQUIRED_SET_NULL, or ALLOWED_NO_ACTION "
                            "with a comment explaining why."
                        ),
                    )
                )

    return violations


def run_check(root: Path | None = None) -> list[Violation]:
    if root is None:
        root = _repo_root()
    violations: list[Violation] = []
    for path in _MODEL_FILES:
        violations.extend(check_file(path, root))
    return violations


def main() -> int:
    violations = run_check()
    if not violations:
        print("FK delete-rule check passed.")
        return 0
    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
