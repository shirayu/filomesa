"""Unit of Work pattern checker for UseCase layer."""

import ast
import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.architecture_checker.models.violations import UnitOfWorkViolation


class UoWViolationData(BaseModel):
    """Structure for UoW violation data."""

    model_config = ConfigDict(frozen=True)

    class_name: str
    method_name: str
    repositories: list[str]
    reason: str


class RepositoryUsageAnalyzer(ast.NodeVisitor):
    """Collect repository and UnitOfWork usage information inside a method."""

    REPOSITORY_KEYWORDS = {"repository", "repo", "query", "command", "store", "dao", "persistence"}
    WRITE_METHODS = {"upsert", "save", "update", "delete", "create", "remove", "insert", "add"}
    UOW_NAMES = {"uow", "_uow"}

    def __init__(self):
        self.repositories_used: set[str] = set()
        self.uow_repos_accessed: set[str] = set()
        self.has_uow_usage = False
        self.has_write_operations = False

    def visit_Call(self, node: ast.Call) -> None:
        call_attr = self._get_attribute(node.func)
        if call_attr:
            self._handle_call_attribute(call_attr)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        for item in node.items:
            attr = self._get_attribute(item.context_expr)
            if attr:
                self._mark_uow_from_chain(attr)
        self.generic_visit(node)

    def visit_Await(self, node: ast.Await) -> None:
        call_attr = self._get_call_attribute(node.value)
        if call_attr:
            self._mark_uow_commit(call_attr)
        self.generic_visit(node)

    def _handle_call_attribute(self, attr: ast.Attribute) -> None:
        self._record_repository_usage(attr)
        self._record_uow_usage(attr)

    def _record_repository_usage(self, attr: ast.Attribute) -> None:
        repo_name = self._extract_self_attribute(attr.value)
        if not repo_name:
            return
        if self._is_repository_name(repo_name):
            self.repositories_used.add(repo_name)
            if attr.attr in self.WRITE_METHODS:
                self.has_write_operations = True

    def _record_uow_usage(self, attr: ast.Attribute) -> None:
        chain = self._extract_self_chain(attr.value)
        if not chain:
            return
        if chain[0] in self.UOW_NAMES:
            self.has_uow_usage = True
            if len(chain) > 1:
                self.uow_repos_accessed.add(chain[1])

    def _mark_uow_from_chain(self, attr: ast.Attribute) -> None:
        chain = self._extract_self_chain(attr)
        if chain and chain[0] in self.UOW_NAMES:
            self.has_uow_usage = True

    def _mark_uow_commit(self, attr: ast.Attribute) -> None:
        if attr.attr != "commit":
            return
        chain = self._extract_self_chain(attr.value)
        if chain and chain[0] in self.UOW_NAMES:
            self.has_uow_usage = True

    @staticmethod
    def _get_attribute(node: ast.AST) -> ast.Attribute | None:
        return node if isinstance(node, ast.Attribute) else None

    @staticmethod
    def _get_call_attribute(node: ast.AST) -> ast.Attribute | None:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            return node.func
        return None

    @staticmethod
    def _extract_self_attribute(node: ast.AST) -> str | None:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            return node.attr
        return None

    @staticmethod
    def _extract_self_chain(node: ast.AST) -> list[str] | None:
        chain: list[str] = []
        current = node
        while isinstance(current, ast.Attribute):
            chain.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name) and current.id == "self":
            return list(reversed(chain))
        return None

    def _is_repository_name(self, name: str) -> bool:
        lowered = name.lower()
        return any(keyword in lowered for keyword in self.REPOSITORY_KEYWORDS)


class UseCaseVisitor(ast.NodeVisitor):
    """AST visitor that records UnitOfWork violations inside UseCase classes."""

    def __init__(self):
        self.violations: list[UoWViolationData] = []
        self.usecases_checked = 0
        self.usecases_with_multiple_repos = 0
        self.usecases_with_uow = 0

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if "UseCase" not in node.name:
            return
        self.usecases_checked += 1
        execute_method = self._find_execute_method(node)
        if not execute_method:
            return
        analyzer = RepositoryUsageAnalyzer()
        analyzer.visit(execute_method)
        violation = self._build_violation(node.name, analyzer)
        if violation:
            self.violations.append(violation)

    def _find_execute_method(self, node: ast.ClassDef) -> ast.AST | None:
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == "execute":
                return item
        return None

    def _build_violation(self, class_name: str, analyzer: RepositoryUsageAnalyzer) -> UoWViolationData | None:
        total_repos = len(analyzer.repositories_used) + len(analyzer.uow_repos_accessed)
        requires_uow = self._requires_uow(analyzer, total_repos)
        if not requires_uow:
            return None

        if total_repos >= 2:
            self.usecases_with_multiple_repos += 1

        if analyzer.has_uow_usage:
            self.usecases_with_uow += 1
            return None

        if len(analyzer.repositories_used) < 2 and not analyzer.has_write_operations:
            return None

        reason = self._build_reason(analyzer)
        return UoWViolationData(
            class_name=class_name,
            method_name="execute",
            repositories=sorted(analyzer.repositories_used),
            reason=reason,
        )

    @staticmethod
    def _requires_uow(analyzer: RepositoryUsageAnalyzer, total_repos: int) -> bool:
        return total_repos >= 2 or (analyzer.has_write_operations and len(analyzer.repositories_used) > 0)

    @staticmethod
    def _build_reason(analyzer: RepositoryUsageAnalyzer) -> str:
        if len(analyzer.repositories_used) >= 2:
            return (
                f"UseCase uses {len(analyzer.repositories_used)} different repositories "
                f"({', '.join(sorted(analyzer.repositories_used))}) "
                "but does not use UnitOfWork pattern for transaction management"
            )
        return (
            f"UseCase performs write operations via repository "
            f"({', '.join(sorted(analyzer.repositories_used))}) "
            "but does not use UnitOfWork pattern for transaction management"
        )


class UnitOfWorkChecker:
    """Checker for Unit of Work pattern in UseCase layer.

    UseCases that use multiple repositories should use UnitOfWork pattern
    to ensure transaction atomicity. This checker detects UseCases that:
    1. Call methods on 2 or more different repository instances
    2. Do not use UnitOfWorkInterface (no async with uow, no uow.commit())
    """

    def __init__(self, project_root: Path):
        """Initialize the Unit of Work checker.

        Args:
            project_root: Root directory of the project
        """
        self.project_root = project_root
        self.violations: list[UnitOfWorkViolation] = []
        self.total_usecases_checked = 0
        self.usecases_with_multiple_repos = 0
        self.usecases_with_uow = 0
        self.logger = logging.getLogger(__name__)

    def check_file(self, file_path: Path, tree: ast.AST) -> None:
        """Check for Unit of Work pattern violations in UseCase layer.

        Args:
            file_path: Path to the file being checked
            tree: AST tree of the file
        """
        visitor = UseCaseVisitor()
        visitor.visit(tree)

        # Update statistics
        self.total_usecases_checked += visitor.usecases_checked
        self.usecases_with_multiple_repos += visitor.usecases_with_multiple_repos
        self.usecases_with_uow += visitor.usecases_with_uow

        # Record violations
        for violation_data in visitor.violations:
            violation = UnitOfWorkViolation(
                file_path=file_path,
                class_name=violation_data.class_name,
                method_name=violation_data.method_name,
                repositories_used=violation_data.repositories,
                reason=violation_data.reason,
            )
            self.violations.append(violation)

            self.logger.warning(
                f"Unit of Work violation in {file_path.relative_to(self.project_root)}:"
                f"{violation_data.class_name}.{violation_data.method_name} - "
                f"{violation_data.reason}"
            )

    def get_violations(self) -> list[UnitOfWorkViolation]:
        """Get all Unit of Work violations found.

        Returns:
            List of Unit of Work violations
        """
        return self.violations
