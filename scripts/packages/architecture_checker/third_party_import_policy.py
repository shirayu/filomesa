"""Third-party import policy for domain and use-case source files."""

import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

_ALLOWED_EXTERNAL_ROOTS = frozenset({"filomesa", "pydantic", "pydantic_core"})


class ScopedImportException(BaseModel):
    """One reviewed exception: a module prefix that a single file may import."""

    model_config = ConfigDict(frozen=True)

    path: str
    module_prefix: str
    reason: str


SCOPED_IMPORT_EXCEPTIONS: tuple[ScopedImportException, ...] = (
    ScopedImportException(
        path="domain/value_objects/chat_params.py",
        module_prefix="openai.types",
        reason="ChatParams validates OpenAI request params; the SDK types are the source of truth.",
    ),
)


class ImportPolicyIssue(BaseModel):
    """One import or source file that violates the approved domain/use-case dependency set."""

    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    package: str
    detail: str


def _imported_modules(node: ast.Import | ast.ImportFrom) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.module and node.level == 0:
        return [node.module]
    return []


def _is_allowed_module(module: str, relative_path: str) -> bool:
    root = module.partition(".")[0]
    if root in sys.stdlib_module_names or root in _ALLOWED_EXTERNAL_ROOTS:
        return True
    return any(
        exception.path == relative_path
        and (module == exception.module_prefix or module.startswith(f"{exception.module_prefix}."))
        for exception in SCOPED_IMPORT_EXCEPTIONS
    )


def _issues_in_file(path: Path, backend_path: Path) -> list[ImportPolicyIssue]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [
            ImportPolicyIssue(
                path=path,
                line=getattr(exc, "lineno", None) or 0,
                package="<unparsable>",
                detail=f"source could not be analyzed ({type(exc).__name__})",
            )
        ]
    relative_path = path.relative_to(backend_path).as_posix()
    return [
        ImportPolicyIssue(
            path=path,
            line=node.lineno,
            package=module,
            detail=f"unapproved third-party import '{module}'",
        )
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for module in _imported_modules(node)
        if not _is_allowed_module(module, relative_path)
    ]


def check_domain_usecase_imports(backend_path: Path) -> list[ImportPolicyIssue]:
    """Reject third-party imports except Pydantic and the reviewed scoped exceptions."""
    return [
        issue
        for layer in ("domain", "usecase")
        for path in sorted((backend_path / layer).rglob("*.py"))
        for issue in _issues_in_file(path, backend_path)
    ]
