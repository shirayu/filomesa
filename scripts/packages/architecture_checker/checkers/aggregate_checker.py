"""Aggregate consistency checker for DDD patterns."""

import ast
import logging
import re
from collections import defaultdict
from pathlib import Path

from scripts.packages.architecture_checker.models.config import AggregateConfig
from scripts.packages.architecture_checker.models.violations import AggregateViolation


class AggregateChecker:
    """Checker for DDD aggregate consistency violations.

    Ensures that child entities are not directly manipulated
    (saved/deleted) outside of their aggregate root.
    """

    def __init__(self, project_root: Path, aggregate_config: AggregateConfig):
        """Initialize the aggregate checker.

        Args:
            project_root: Root directory of the project
            aggregate_config: Configuration defining aggregate roots and children
        """
        self.project_root = project_root
        self.aggregate_config = aggregate_config
        self.violations: list[AggregateViolation] = []
        self.checked_files: set[Path] = set()
        self.logger = logging.getLogger(__name__)

    def check_file(self, file_path: Path, tree: ast.AST) -> None:
        """Check for aggregate consistency violations in repository implementations.

        Args:
            file_path: Path to the file being checked
            tree: AST tree of the file
        """
        # Record that we checked this file
        self.checked_files.add(file_path)

        visitor = RepositoryMethodVisitor(self.aggregate_config, file_path)
        visitor.visit(tree)

        # Collect violations from visitor
        for violation in visitor.violations:
            if violation not in self.violations:
                self.violations.append(violation)
                self.logger.warning(
                    f"Aggregate violation in {file_path.relative_to(self.project_root)}:{violation.line_num} "
                    f"- {violation.method_name} ({violation.violation_type}): {violation.reason}"
                )

    def get_violations(self) -> list[AggregateViolation]:
        """Get all aggregate consistency violations found.

        Returns:
            List of aggregate violations
        """
        return self.violations

    def get_checked_file_count(self) -> int:
        """Get the number of repository files checked.

        Returns:
            Number of files checked
        """
        return len(self.checked_files)

    def get_violations_by_aggregate(self) -> dict[str, list[AggregateViolation]]:
        """Get violations grouped by aggregate root.

        Returns:
            Dictionary mapping aggregate root name to list of violations
        """
        violations_by_aggregate = defaultdict[str, list[AggregateViolation]](list)
        for violation in self.violations:
            aggregate_root = violation.aggregate_root
            violations_by_aggregate[aggregate_root].append(violation)
        return dict(violations_by_aggregate)


class RepositoryMethodVisitor(ast.NodeVisitor):
    """Inspect repository methods for aggregate consistency issues."""

    def __init__(self, aggregate_config: AggregateConfig, file_path: Path):
        self.aggregate_config = aggregate_config
        self.file_path = file_path
        self.violations: list[AggregateViolation] = []

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_method(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_method(node)
        self.generic_visit(node)

    def _check_method(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        method_name = node.name
        if method_name.startswith("_"):
            return
        self._check_save_operation(node, method_name)
        self._check_delete_operation(node, method_name)

    def _check_save_operation(self, node: ast.AST, method_name: str) -> None:
        entity_name = self._extract_entity_from_method(
            method_name, ["save", "create", "add", "insert", "persist", "store"]
        )
        if entity_name and self.aggregate_config.is_child_entity(entity_name):
            aggregate_root = self.aggregate_config.get_aggregate_root(entity_name) or "Unknown"
            self.violations.append(self._build_violation(node, method_name, entity_name, aggregate_root, "direct_save"))

    def _check_delete_operation(self, node: ast.AST, method_name: str) -> None:
        entity_name = self._extract_entity_from_method(method_name, ["delete", "remove", "destroy"])
        if entity_name and self.aggregate_config.is_child_entity(entity_name):
            aggregate_root = self.aggregate_config.get_aggregate_root(entity_name) or "Unknown"
            self.violations.append(
                self._build_violation(node, method_name, entity_name, aggregate_root, "direct_delete")
            )

    def _extract_entity_from_method(self, method_name: str, prefixes: list[str]) -> str | None:
        entity_name = self._extract_snake_case_entity(method_name, prefixes)
        if entity_name:
            return entity_name
        return self._extract_camel_case_entity(method_name, prefixes)

    def _extract_snake_case_entity(self, method_name: str, prefixes: list[str]) -> str | None:
        for prefix in prefixes:
            # regex: justified - extracts the entity name suffix from a repository method name like "delete_user"
            match = re.match(f"^{prefix}_(.+)$", method_name, re.IGNORECASE)
            if not match:
                continue
            entity_part = match.group(1)
            entity_name = "".join(word.capitalize() for word in entity_part.split("_"))
            return self._resolve_entity_name(entity_name)
        return None

    def _extract_camel_case_entity(self, method_name: str, prefixes: list[str]) -> str | None:
        for prefix in prefixes:
            if not method_name.lower().startswith(prefix.lower()):
                continue
            entity_part = method_name[len(prefix) :]
            if entity_part and entity_part[0].isupper():
                return self._resolve_entity_name(entity_part)
        return None

    def _resolve_entity_name(self, entity_name: str) -> str | None:
        if self.aggregate_config.is_child_entity(entity_name):
            return entity_name
        for children in self.aggregate_config.aggregates.values():
            for child in children:
                if child.endswith(entity_name):
                    return child
        return entity_name

    def _build_violation(
        self, node: ast.AST, method_name: str, entity_name: str, aggregate_root: str, violation_type: str
    ) -> AggregateViolation:
        action = "persisted" if violation_type == "direct_save" else "deleted"
        line_num = getattr(node, "lineno", 0)
        return AggregateViolation(
            file_path=self.file_path,
            line_num=line_num,
            method_name=method_name,
            entity_name=entity_name,
            aggregate_root=aggregate_root,
            violation_type=violation_type,
            reason=(
                f"Child entity '{entity_name}' should only be {action} through "
                f"its aggregate root '{aggregate_root}', not directly via '{method_name}'"
            ),
        )
