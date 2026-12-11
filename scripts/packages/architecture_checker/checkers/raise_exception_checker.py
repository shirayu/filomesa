"""Checker that enforces AppException usage in raise statements."""

from __future__ import annotations

import ast
import logging
from collections.abc import Iterable
from pathlib import Path

from scripts.packages.architecture_checker.models.config import RaiseCheckerConfig
from scripts.packages.architecture_checker.models.violations import RaiseExceptionViolation


class RaiseExceptionChecker:
    """AST-based checker that validates raised exception types."""

    _PYDANTIC_DECORATORS = {
        "field_validator",
        "model_validator",
        "root_validator",
        "validator",
    }

    def __init__(self, project_root: Path, config: RaiseCheckerConfig):
        self.project_root = project_root
        self.config = config
        self.violations: list[RaiseExceptionViolation] = []
        self.logger = logging.getLogger(__name__)

    def check_file(self, file_path: Path, tree: ast.AST, content: str) -> None:
        """Inspect a file for raise statements that violate the rules."""

        if not self.config.enforce_app_exception and not self.config.rules:
            return

        parent_map = self._build_parent_map(tree)
        validator_nodes = self._collect_pydantic_validators(tree)
        source_lines = content.splitlines()

        for node in ast.walk(tree):
            if isinstance(node, ast.Raise):
                self._evaluate_raise_node(node, file_path, parent_map, validator_nodes, source_lines)

    def get_violations(self) -> list[RaiseExceptionViolation]:
        """Return collected violations."""

        return self.violations

    def _evaluate_raise_node(
        self,
        node: ast.Raise,
        file_path: Path,
        parent_map: dict[ast.AST, ast.AST],
        validator_nodes: set[ast.AST],
        source_lines: list[str],
    ) -> None:
        exc_type = self._extract_exception_type(node)
        if not exc_type or exc_type == "AppException":
            return

        context = self._determine_context(node, parent_map, validator_nodes)
        is_allowed, reason = self.config.is_exception_allowed(exc_type, file_path, context)
        if is_allowed or not self.config.enforce_app_exception:
            return

        line_num = node.lineno
        code_line = source_lines[line_num - 1].strip() if 0 < line_num <= len(source_lines) else ""
        violation_reason = reason or self._build_reason(exc_type, context)
        violation = RaiseExceptionViolation(
            file_path=file_path,
            line_num=line_num,
            exception_type=exc_type,
            code=code_line,
            reason=violation_reason,
        )
        self.violations.append(violation)

        rel_path = self._relative_path(file_path)
        self.logger.warning(
            "Raise exception violation in %s:%s - %s",
            rel_path,
            line_num,
            violation_reason,
        )

    def _build_parent_map(self, tree: ast.AST) -> dict[ast.AST, ast.AST]:
        parent_map: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parent_map[child] = parent
        return parent_map

    def _collect_pydantic_validators(self, tree: ast.AST) -> set[ast.AST]:
        validator_nodes: set[ast.AST] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and self._has_pydantic_validator(node):
                validator_nodes.add(node)
        return validator_nodes

    def _has_pydantic_validator(self, node: ast.AST) -> bool:
        decorators: Iterable[ast.expr] = getattr(node, "decorator_list", [])
        for decorator in decorators:
            target = decorator
            if isinstance(target, ast.Call):
                target = target.func

            decorator_name: str | None = None
            if isinstance(target, ast.Name):
                decorator_name = target.id
            elif isinstance(target, ast.Attribute):
                decorator_name = target.attr

            if decorator_name in self._PYDANTIC_DECORATORS:
                return True

        return False

    def _determine_context(
        self,
        node: ast.Raise,
        parent_map: dict[ast.AST, ast.AST],
        validator_nodes: set[ast.AST],
    ) -> str | None:
        current: ast.AST | None = node
        while current in parent_map:
            current = parent_map[current]
            if current in validator_nodes:
                return "pydantic_validator"
        return None

    def _extract_exception_type(self, raise_node: ast.Raise) -> str | None:
        exc = raise_node.exc
        if exc is None:
            return None

        target = exc.func if isinstance(exc, ast.Call) else exc

        if isinstance(target, ast.Name):
            if target.id and target.id[0].isupper():
                return target.id
            return None

        if isinstance(target, ast.Attribute):
            if target.attr and target.attr[0].isupper():
                return target.attr
            return None

        return None

    def _build_reason(self, exception_type: str, context: str | None) -> str:
        if context == "pydantic_validator":
            return (
                f"{exception_type} is not permitted in Pydantic validators. "
                "Use AppException or allow it via config/backend/raise.json."
            )
        return f"Use AppException instead of {exception_type}"

    def _relative_path(self, file_path: Path) -> Path:
        try:
            return file_path.relative_to(self.project_root)
        except ValueError:
            return file_path
