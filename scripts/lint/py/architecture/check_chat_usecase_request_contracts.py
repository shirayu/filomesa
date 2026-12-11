"""Check chat use-case request contracts that must mirror API requirements."""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from filomesa.infrastructure.console import rich_console


class RequiredField(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    class_name: str
    field_name: str


class Issue(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    message: str


REQUIRED_FIELDS: tuple[RequiredField, ...] = (
    RequiredField(
        path=Path("filomesa/usecase/chat/send_chat_message.py"),
        class_name="SendChatMessageUseCaseRequest",
        field_name="assistant_message_id",
    ),
    RequiredField(
        path=Path("filomesa/usecase/chat/continue_assistant_message_contract.py"),
        class_name="ContinueAssistantMessageUseCaseRequest",
        field_name="assistant_message_id",
    ),
)

CONTINUATION_USECASE_PATH = Path("filomesa/usecase/chat/continue_assistant_message.py")


def _find_class(tree: ast.Module, class_name: str) -> ast.ClassDef | None:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node
    return None


def _find_field(class_node: ast.ClassDef, field_name: str) -> ast.AnnAssign | None:
    for statement in class_node.body:
        if not isinstance(statement, ast.AnnAssign):
            continue
        target = statement.target
        if isinstance(target, ast.Name) and target.id == field_name:
            return statement
    return None


def _check_required_field(root: Path, required: RequiredField) -> list[Issue]:
    path = root / required.path
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as error:
        return [Issue(path=required.path, line=1, message=f"CHATUSECASE001: failed to read file: {error}")]

    try:
        tree = ast.parse(source, filename=str(required.path))
    except SyntaxError as error:
        return [
            Issue(
                path=required.path,
                line=error.lineno or 1,
                message=f"CHATUSECASE001: failed to parse file: {error.msg}",
            )
        ]

    class_node = _find_class(tree, required.class_name)
    if class_node is None:
        return [Issue(path=required.path, line=1, message=f"CHATUSECASE001: missing class {required.class_name}")]

    field = _find_field(class_node, required.field_name)
    if field is None:
        return [
            Issue(
                path=required.path,
                line=class_node.lineno,
                message=f"CHATUSECASE001: {required.class_name}.{required.field_name} is missing",
            )
        ]

    if field.value is not None:
        message = (
            f"CHATUSECASE001: {required.class_name}.{required.field_name} must be required; "
            "remove defaults and Field(default_factory=...)"
        )
        return [
            Issue(
                path=required.path,
                line=field.lineno,
                message=message,
            )
        ]
    return []


def _is_assistant_prefix(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id == "assistant_prefix"


def _is_stream_state_content(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "content"
        and isinstance(node.value, ast.Name)
        and node.value.id == "stream_state"
    )


def _flatten_add_operands(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [*_flatten_add_operands(node.left), *_flatten_add_operands(node.right)]
    return [node]


def _contains_direct_prefix_concat(node: ast.AST) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        operands = _flatten_add_operands(node)
        return any(_is_assistant_prefix(operand) for operand in operands) and any(
            _is_stream_state_content(operand) for operand in operands
        )
    if isinstance(node, ast.JoinedStr):
        values = [value.value for value in node.values if isinstance(value, ast.FormattedValue)]
        return any(_is_assistant_prefix(value) for value in values) and any(
            _is_stream_state_content(value) for value in values
        )
    return False


def _check_continuation_prefix_merge(root: Path) -> list[Issue]:
    path = root / CONTINUATION_USECASE_PATH
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as error:
        return [Issue(path=CONTINUATION_USECASE_PATH, line=1, message=f"CHATUSECASE002: failed to read file: {error}")]

    try:
        tree = ast.parse(source, filename=str(CONTINUATION_USECASE_PATH))
    except SyntaxError as error:
        return [
            Issue(
                path=CONTINUATION_USECASE_PATH,
                line=error.lineno or 1,
                message=f"CHATUSECASE002: failed to parse file: {error.msg}",
            )
        ]

    issues: list[Issue] = []
    for node in ast.walk(tree):
        if _contains_direct_prefix_concat(node):
            issues.append(
                Issue(
                    path=CONTINUATION_USECASE_PATH,
                    line=getattr(node, "lineno", 1),
                    message=(
                        "CHATUSECASE002: assistant continuation must merge assistant_prefix and "
                        "stream_state.content through merge_continuation_prefix_parts()"
                    ),
                )
            )
    return issues


def run_check(root: Path = Path(".")) -> list[Issue]:
    """Return chat use-case request contract issues."""
    issues: list[Issue] = []
    for required in REQUIRED_FIELDS:
        issues.extend(_check_required_field(root, required))
    issues.extend(_check_continuation_prefix_merge(root))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Check chat use-case request contracts.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    issues = run_check(args.root.resolve())
    if issues:
        for issue in issues:
            rich_console.print_error(f"{issue.path}:{issue.line}: {issue.message}")
        return 1
    rich_console.print_success("Chat use-case request contracts OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
