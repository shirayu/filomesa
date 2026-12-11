"""Single file checking logic for architecture validation."""

from __future__ import annotations

import ast
import logging
from pathlib import Path

from scripts.packages.architecture_checker.checkers.aggregate_checker import AggregateChecker
from scripts.packages.architecture_checker.checkers.anemic_model_checker import AnemicDomainModelChecker
from scripts.packages.architecture_checker.checkers.base import BaseChecker
from scripts.packages.architecture_checker.checkers.dependency_checker import DependencyChecker
from scripts.packages.architecture_checker.checkers.interface_segregation_checker import (
    InterfaceSegregationChecker,
)
from scripts.packages.architecture_checker.checkers.raise_exception_checker import RaiseExceptionChecker
from scripts.packages.architecture_checker.checkers.transaction_checker import TransactionPatternChecker
from scripts.packages.architecture_checker.checkers.unit_of_work_checker import UnitOfWorkChecker
from scripts.packages.architecture_checker.file_checker_utils import (
    extend_unique,
    is_domain_entity,
    is_python_file,
    is_repository_path,
)
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DomainModelStatistics, LayerStatistics
from scripts.packages.architecture_checker.models.violations import (
    AggregateViolation,
    AnemicDomainModelViolation,
    DependencyViolation,
    InterfaceSegregationViolation,
    RaiseExceptionViolation,
    TransactionPatternViolation,
    UnitOfWorkViolation,
)


class FileChecker:
    """Handles single file checking logic."""

    def __init__(
        self,
        project_root: Path,
        base_checker: BaseChecker,
        dependency_checker: DependencyChecker,
        logger: logging.Logger,
    ):
        self.project_root = project_root
        self.base_checker = base_checker
        self.dependency_checker = dependency_checker
        self.logger = logger

    def check_file(
        self,
        file_path: Path,
        layer_stats: dict[LayerType, LayerStatistics],
        violations: list[DependencyViolation],
        transaction_checker: TransactionPatternChecker,
        anemic_model_checker: AnemicDomainModelChecker,
        aggregate_checker: AggregateChecker | None,
        uow_checker: UnitOfWorkChecker,
        isp_checker: InterfaceSegregationChecker | None,
        raise_checker: RaiseExceptionChecker | None,
        transaction_violations: list[TransactionPatternViolation],
        anemic_violations: list[AnemicDomainModelViolation],
        aggregate_violations: list[AggregateViolation],
        uow_violations: list[UnitOfWorkViolation],
        isp_violations: list[InterfaceSegregationViolation],
        raise_violations: list[RaiseExceptionViolation],
        domain_model_stats: DomainModelStatistics,
    ) -> None:
        """Check a single Python file for dependency violations."""
        if not is_python_file(file_path):
            return

        from_layer = self.base_checker.get_layer_from_path(file_path)
        if from_layer == LayerType.UNKNOWN:
            return

        self._increment_layer_statistics(from_layer, file_path, layer_stats)

        parse_result = self._parse_file(file_path)
        if not parse_result:
            return
        content, tree = parse_result

        self._run_layer_checks(
            file_path,
            content,
            tree,
            from_layer,
            transaction_checker,
            anemic_model_checker,
            aggregate_checker,
            uow_checker,
            isp_checker,
            raise_checker,
            transaction_violations,
            anemic_violations,
            aggregate_violations,
            uow_violations,
            isp_violations,
            raise_violations,
            domain_model_stats,
        )
        self._check_dependencies(file_path, from_layer, tree, layer_stats, violations)

    def _increment_layer_statistics(
        self, from_layer: LayerType, file_path: Path, layer_stats: dict[LayerType, LayerStatistics]
    ) -> None:
        if from_layer not in layer_stats:
            return
        layer_stats[from_layer].files += 1
        try:
            with open(file_path, encoding="utf-8") as file_handle:
                content = file_handle.read()
            loc = self.base_checker.count_lines_of_code(content)
            layer_stats[from_layer].lines_of_code += loc
        except (SyntaxError, UnicodeDecodeError) as exc:
            self.logger.warning(f"Could not parse {file_path.relative_to(self.project_root)}: {exc}")

    def _parse_file(self, file_path: Path) -> tuple[str, ast.AST] | None:
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()
            return content, ast.parse(content, filename=str(file_path))
        except (SyntaxError, UnicodeDecodeError) as exc:
            self.logger.warning(f"Could not parse {file_path.relative_to(self.project_root)}: {exc}")
        except Exception as exc:
            self.logger.error(f"Error processing {file_path.relative_to(self.project_root)}: {exc}")
        return None

    def _run_layer_checks(
        self,
        file_path: Path,
        content: str,
        tree: ast.AST,
        from_layer: LayerType,
        transaction_checker: TransactionPatternChecker,
        anemic_model_checker: AnemicDomainModelChecker,
        aggregate_checker: AggregateChecker | None,
        uow_checker: UnitOfWorkChecker,
        isp_checker: InterfaceSegregationChecker | None,
        raise_checker: RaiseExceptionChecker | None,
        transaction_violations: list[TransactionPatternViolation],
        anemic_violations: list[AnemicDomainModelViolation],
        aggregate_violations: list[AggregateViolation],
        uow_violations: list[UnitOfWorkViolation],
        isp_violations: list[InterfaceSegregationViolation],
        raise_violations: list[RaiseExceptionViolation],
        domain_model_stats: DomainModelStatistics,
    ) -> None:
        self._handle_raise_checker(file_path, tree, content, raise_checker, raise_violations)

        if from_layer == LayerType.INFRASTRUCTURE and is_repository_path(file_path):
            self._handle_transaction_checker(
                file_path,
                tree,
                content,
                transaction_checker,
                transaction_violations,
                aggregate_checker,
                aggregate_violations,
            )

        if from_layer == LayerType.USECASE:
            self._handle_usecase_checks(
                file_path,
                tree,
                content,
                transaction_checker,
                uow_checker,
                isp_checker,
                uow_violations,
                isp_violations,
            )

        # Check DomainService for interface usage (but not ISP violations)
        if from_layer == LayerType.DOMAIN and "/services/" in str(file_path):
            self._handle_domain_service_checks(file_path, tree, isp_checker, isp_violations)

        if from_layer == LayerType.DOMAIN and is_domain_entity(file_path):
            self._handle_anemic_model_checks(
                file_path, tree, anemic_model_checker, anemic_violations, domain_model_stats
            )

    def _handle_raise_checker(
        self,
        file_path: Path,
        tree: ast.AST,
        content: str,
        raise_checker: RaiseExceptionChecker | None,
        raise_violations: list[RaiseExceptionViolation],
    ) -> None:
        if not raise_checker:
            return
        raise_checker.check_file(file_path, tree, content)
        extend_unique(raise_violations, raise_checker.get_violations())

    def _handle_transaction_checker(
        self,
        file_path: Path,
        tree: ast.AST,
        content: str,
        transaction_checker: TransactionPatternChecker,
        transaction_violations: list[TransactionPatternViolation],
        aggregate_checker: AggregateChecker | None,
        aggregate_violations: list[AggregateViolation],
    ) -> None:
        transaction_checker.check_file(file_path, tree, content)
        extend_unique(transaction_violations, transaction_checker.get_violations())

        if aggregate_checker:
            aggregate_checker.check_file(file_path, tree)
            extend_unique(aggregate_violations, aggregate_checker.get_violations())

    def _handle_usecase_checks(
        self,
        file_path: Path,
        tree: ast.AST,
        content: str,
        transaction_checker: TransactionPatternChecker,
        uow_checker: UnitOfWorkChecker,
        isp_checker: InterfaceSegregationChecker | None,
        uow_violations: list[UnitOfWorkViolation],
        isp_violations: list[InterfaceSegregationViolation],
    ) -> None:
        transaction_checker.check_usecase_uow_usage(file_path, tree, content)
        uow_checker.check_file(file_path, tree)
        extend_unique(uow_violations, uow_checker.get_violations())

        if isp_checker:
            isp_checker.check_file(file_path, tree)
            extend_unique(isp_violations, isp_checker.get_violations())

    def _handle_domain_service_checks(
        self,
        file_path: Path,
        tree: ast.AST,
        isp_checker: InterfaceSegregationChecker | None,
        isp_violations: list[InterfaceSegregationViolation],
    ) -> None:
        # DomainServices are checked for usage statistics but not ISP violations
        if isp_checker:
            isp_checker.check_file(file_path, tree)
            # Note: violations are collected but DomainServices don't create ISP violations
            # due to is_usecase=False in ClassVisitor

    def _handle_anemic_model_checks(
        self,
        file_path: Path,
        tree: ast.AST,
        anemic_model_checker: AnemicDomainModelChecker,
        anemic_violations: list[AnemicDomainModelViolation],
        domain_model_stats: DomainModelStatistics,
    ) -> None:
        anemic_model_checker.check_file(file_path, tree)
        new_violations = [
            violation for violation in anemic_model_checker.get_violations() if violation not in anemic_violations
        ]
        for violation in new_violations:
            anemic_violations.append(violation)
            domain_model_stats.total_entities += 1
            domain_model_stats.anemic_entities += 1

    def _check_dependencies(
        self,
        file_path: Path,
        from_layer: LayerType,
        tree: ast.AST,
        layer_stats: dict[LayerType, LayerStatistics],
        violations: list[DependencyViolation],
    ) -> None:
        imports = self.base_checker.extract_imports_from_ast(tree)
        for line_num, import_name in imports:
            to_layer = self.base_checker.get_imported_layer(import_name)
            if from_layer in layer_stats:
                layer_stats[from_layer].dependencies.increment(to_layer)
            if self.dependency_checker.is_violation(from_layer, to_layer):
                self._add_dependency_violation(
                    file_path, from_layer, line_num, import_name, to_layer, layer_stats, violations
                )

    def _add_dependency_violation(
        self,
        file_path: Path,
        from_layer: LayerType,
        line_num: int,
        import_name: str,
        to_layer: LayerType,
        layer_stats: dict[LayerType, LayerStatistics],
        violations: list[DependencyViolation],
    ) -> None:
        violation_type = f"{from_layer.value} → {to_layer.value}"
        violations.append(
            DependencyViolation(
                file_path=file_path,
                line_num=line_num,
                import_statement=import_name,
                violation_type=violation_type,
            )
        )
        if from_layer in layer_stats:
            layer_stats[from_layer].violations += 1
        self.logger.warning(
            f"Dependency violation in {file_path.relative_to(self.project_root)}:{line_num} "
            f"- {import_name} ({violation_type})"
        )
