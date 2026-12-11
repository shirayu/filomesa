"""Transaction pattern checker."""

import ast
import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.architecture_checker.models.violations import (
    TransactionPatternViolation,
    UnitOfWorkUsageViolation,
)


class TransactionViolationData(BaseModel):
    """Structure for transaction violation data."""

    model_config = ConfigDict(frozen=True)

    line_num: int
    method: str
    code: str


class UoWUsageViolationData(BaseModel):
    """Structure for UoW usage violation data."""

    model_config = ConfigDict(frozen=True)

    class_name: str
    has_async_with: bool
    has_commit: bool
    reason: str


class TransactionPatternChecker:
    """Checker for transaction management patterns.

    Repositories should not call commit() or rollback() directly.
    Transaction management should be handled at the UseCase layer.
    Repositories can call flush() to prepare data for persistence.

    UseCases that use UnitOfWorkInterface should:
    1. Use 'async with self._uow:' context manager
    2. Call 'await self._uow.commit()' on success
    """

    def __init__(self, project_root: Path):
        """Initialize the transaction pattern checker.

        Args:
            project_root: Root directory of the project
        """
        self.project_root = project_root
        self.violations: list[TransactionPatternViolation] = []
        self.uow_usage_violations: list[UnitOfWorkUsageViolation] = []
        self.logger = logging.getLogger(__name__)

    def check_file(self, file_path: Path, tree: ast.AST, content: str) -> None:
        """Check for inappropriate transaction management in repository layer.

        Args:
            file_path: Path to the file being checked
            tree: AST tree of the file
            content: File content as string
        """
        source_lines = content.split("\n")
        visitor = TransactionPatternVisitor(source_lines)
        visitor.visit(tree)

        for violation_data in visitor.violations:
            # Only count commit() and rollback() as violations in repositories
            # flush() is allowed as it prepares data without controlling transactions
            if violation_data.method in ("commit", "rollback"):
                violation = TransactionPatternViolation(
                    file_path=file_path,
                    line_num=violation_data.line_num,
                    method=violation_data.method,
                    code=violation_data.code,
                )
                self.violations.append(violation)

                self.logger.warning(
                    f"Transaction pattern violation in {file_path.relative_to(self.project_root)}:"
                    f"{violation_data.line_num} - "
                    f"Repository should not call {violation_data.method}()"
                )

    def check_usecase_uow_usage(self, file_path: Path, tree: ast.AST, content: str) -> None:
        """Check if UseCases using UnitOfWorkInterface use it correctly.

        Args:
            file_path: Path to the file being checked
            tree: AST tree of the file
            content: File content as string
        """
        # Only check files in usecase layer
        if "usecase" not in str(file_path):
            return

        # Check if file imports UnitOfWorkInterface
        has_uow_interface = "UnitOfWorkInterface" in content

        if not has_uow_interface:
            return
        visitor = UseCaseUoWVisitor()
        visitor.visit(tree)

        for violation_data in visitor.violations:
            violation = UnitOfWorkUsageViolation(
                file_path=file_path,
                class_name=violation_data.class_name,
                has_async_with=violation_data.has_async_with,
                has_commit=violation_data.has_commit,
                reason=violation_data.reason,
            )
            self.uow_usage_violations.append(violation)

    def get_violations(self) -> list[TransactionPatternViolation]:
        """Get all transaction pattern violations found."""
        return self.violations

    def get_uow_usage_violations(self) -> list[UnitOfWorkUsageViolation]:
        """Get all Unit of Work usage violations found."""
        return self.uow_usage_violations


class TransactionPatternVisitor(ast.NodeVisitor):
    """Detect commit/rollback usage inside repositories."""

    def __init__(self, source_lines: list[str]):
        self.source_lines = source_lines
        self.violations: list[TransactionViolationData] = []

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_function_body(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_function_body(node)
        self.generic_visit(node)

    def _check_function_body(self, node: ast.AST) -> None:
        for child in ast.walk(node):
            call_info = self._extract_call(child)
            if call_info:
                call_node, line_num = call_info
                self._evaluate_call(call_node, line_num)

    @staticmethod
    def _extract_call(child: ast.AST) -> tuple[ast.Call, int] | None:
        if isinstance(child, ast.Await) and isinstance(child.value, ast.Call):
            return child.value, child.lineno
        if isinstance(child, ast.Expr) and isinstance(child.value, ast.Call):
            return child.value, child.lineno
        return None

    def _evaluate_call(self, call_node: ast.Call, line_num: int) -> None:
        func = call_node.func
        if not isinstance(func, ast.Attribute):
            return
        if func.attr not in ("commit", "rollback", "flush"):
            return
        chain_str = self._build_attribute_chain(func.value)
        if self._is_system_flush(func.attr, chain_str):
            return
        if chain_str in ("self._db", "self._session"):
            code_line = self.source_lines[line_num - 1].strip() if line_num <= len(self.source_lines) else ""
            self.violations.append(TransactionViolationData(line_num=line_num, method=func.attr, code=code_line))

    @staticmethod
    def _build_attribute_chain(node: ast.expr) -> str:
        chain: list[str] = []
        current: ast.expr = node
        while isinstance(current, ast.Attribute):
            chain.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            chain.append(current.id)
        chain.reverse()
        return ".".join(chain)

    @staticmethod
    def _is_system_flush(method: str, chain_str: str) -> bool:
        return method == "flush" and chain_str in ("sys.stdout", "sys.stderr")


class UseCaseUoWVisitor(ast.NodeVisitor):
    """Detect incorrect UnitOfWork usage inside UseCase classes."""

    def __init__(self):
        self.violations: list[UoWUsageViolationData] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if "UseCase" not in node.name:
            return
        execute_method = self._find_execute_method(node)
        if not execute_method:
            return
        analyzer = UoWUsageAnalyzer()
        analyzer.visit(execute_method)
        violation = self._build_violation(node.name, analyzer)
        if violation:
            self.violations.append(violation)

    @staticmethod
    def _find_execute_method(node: ast.ClassDef) -> ast.AST | None:
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == "execute":
                return item
        return None

    @staticmethod
    def _build_violation(class_name: str, analyzer: UoWUsageAnalyzer) -> UoWUsageViolationData | None:
        if not analyzer.has_async_with:
            return UoWUsageViolationData(
                class_name=class_name,
                has_async_with=False,
                has_commit=analyzer.has_commit,
                reason=(
                    f"UseCase '{class_name}' uses UnitOfWorkInterface "
                    "but does not use 'async with self._uow:' context manager"
                ),
            )
        if not analyzer.has_commit:
            return UoWUsageViolationData(
                class_name=class_name,
                has_async_with=True,
                has_commit=False,
                reason=(
                    f"UseCase '{class_name}' uses 'async with self._uow:' but does not call 'await self._uow.commit()'"
                ),
            )
        return None


class UoWUsageAnalyzer(ast.NodeVisitor):
    """Analyze UnitOfWork usage patterns."""

    def __init__(self):
        self.has_async_with = False
        self.has_commit = False

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        for item in node.items:
            if self._is_self_uow(item.context_expr):
                self.has_async_with = True
        self.generic_visit(node)

    def visit_Await(self, node: ast.Await) -> None:
        if self._is_uow_commit_call(node):
            self.has_commit = True
        self.generic_visit(node)

    @staticmethod
    def _is_self_uow(expr: ast.AST) -> bool:
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            return expr.value.id == "self" and expr.attr in ["uow", "_uow"]
        return False

    def _is_uow_commit_call(self, node: ast.Await) -> bool:
        if not isinstance(node.value, ast.Call):
            return False
        func = node.value.func
        if not isinstance(func, ast.Attribute):
            return False
        if func.attr != "commit":
            return False
        return isinstance(func.value, ast.Attribute) and self._is_self_uow(func.value)
