"""Candidate detection helpers shared by the backend scanner and exemption inventory."""

import ast
from typing import Any

from scripts.packages.semantic_types.models import SemanticTypesPolicy

EXEMPTION_PREFIX = "lint: primitive-type-exempt -"
BLOCKING_PREFIXES = ("filomesa/domain/", "filomesa/usecase/")


def is_byte_size_name(name: str, policy: SemanticTypesPolicy) -> bool:
    return any(
        item.matches_name(name)
        for item in policy.identifiers
        if item.applies_to_backend and item.category == "byte_size"
    )


def valid_exemption_reason(reason: str, policy: SemanticTypesPolicy) -> bool:
    normalized = reason.lower()
    return len(reason) >= policy.exemption_reasons.minimum_length and not any(
        term.lower() in normalized for term in policy.exemption_reasons.forbidden_terms
    )


def is_candidate_name(name: str, policy: SemanticTypesPolicy) -> bool:
    return policy.is_candidate_name(name)


def annotation_text(node: ast.AST | None) -> str:
    return ast.unparse(node) if node is not None else "inferred"


def classification(name: str, policy: SemanticTypesPolicy) -> str:
    if any(item.applies_to_backend and item.matches_name(name) for item in policy.identifiers):
        return "domain"
    if any(matcher.matches(name) for matcher in policy.excluded_name_matchers):
        return "external"
    lowered = name.lower()
    if any(token in lowered for token in ("event", "step", "run", "interaction", "request")):
        return "local"
    if name == "id":
        return "false_positive"
    return "transport"


def target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        return [name for item in node.elts for name in target_names(item)]
    return []


def is_annotated_type_alias(node: ast.Assign) -> bool:
    if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
        return False
    name = node.targets[0].id
    return bool(
        name
        and name[0].isupper()
        and isinstance(node.value, ast.Subscript)
        and annotation_text(node.value.value) == "Annotated"
    )


class CandidateVisitor(ast.NodeVisitor):
    def __init__(self, file: str, policy: SemanticTypesPolicy) -> None:
        self.file = file
        self.policy = policy
        self.parents: list[str] = []
        self.items: list[dict[str, Any]] = []

    def _add(self, name: str, kind: str, annotation: str, line: int) -> None:
        if not is_candidate_name(name, self.policy):
            return
        self.items.append(
            {
                "classification": classification(name, self.policy),
                "declaration_kind": kind,
                "file": self.file,
                "line": line,
                "name": name,
                "resolved_type": annotation,
            }
        )

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.parents.append(f"class:{node.name}")
        self.generic_visit(node)
        self.parents.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.parents.append(f"function:{node.name}")
        arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        if node.args.vararg:
            arguments.append(node.args.vararg)
        if node.args.kwarg:
            arguments.append(node.args.kwarg)
        for argument in arguments:
            self._add(argument.arg, "parameter", annotation_text(argument.annotation), argument.lineno)
        for statement in node.body:
            self.visit(statement)
        self.parents.pop()

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        for name in target_names(node.target):
            kind = "property" if self.parents and self.parents[-1].startswith("class:") else "variable"
            self._add(name, kind, annotation_text(node.annotation), node.lineno)
        self.generic_visit(node.value) if node.value else None

    def visit_Assign(self, node: ast.Assign) -> None:
        if is_annotated_type_alias(node):
            return
        for target in node.targets:
            for name in target_names(target):
                self._add(name, "variable", "inferred", node.lineno)
        self.generic_visit(node.value)
