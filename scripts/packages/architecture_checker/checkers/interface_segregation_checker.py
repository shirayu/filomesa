"""Interface Segregation Principle checker."""

import ast
import logging
from collections import defaultdict
from pathlib import Path

from scripts.packages.architecture_checker.checkers._interface_segregation_ast import (
    ClassInterfaceUsage,
    ClassVisitor,
)
from scripts.packages.architecture_checker.checkers._interface_segregation_registry import (
    RepositoryInterfaceRegistry,
)
from scripts.packages.architecture_checker.models.violations import InterfaceSegregationViolation


class InterfaceSegregationChecker:
    """Checker for Interface Segregation Principle violations.

    Detects when UseCases use only a small fraction of repository interface methods,
    indicating that the interface may be too large and should be split.
    """

    def __init__(
        self,
        project_root: Path,
        domain_path: Path,
        isp_threshold: float = 30.0,
        excluded_interfaces: list[str] | None = None,
    ):
        """Initialize the interface segregation checker.

        Args:
            project_root: Root directory of the project
            domain_path: Path to the domain layer directory
            isp_threshold: Minimum usage percentage before violation (default: 30%)
            excluded_interfaces: List of interface names to exclude from ISP checks
        """
        self.project_root = project_root
        self.domain_path = domain_path
        self.isp_threshold = isp_threshold
        self.excluded_interfaces = set(excluded_interfaces or [])
        self.violations: list[InterfaceSegregationViolation] = []
        self.logger = logging.getLogger(__name__)

        # Cache of repository interfaces and their methods
        self.repository_interfaces: dict[str, list[str]] = {}
        # All usage statistics (including non-violations)
        self.all_usages: dict[str, list[float]] = defaultdict(list)
        # Separate tracking for UseCases and DomainServices
        self.usecase_usages: dict[str, list[float]] = defaultdict(list)
        self.service_usages: dict[str, list[float]] = defaultdict(list)
        # UoW property to interface mapping (extracted from UnitOfWorkInterface)
        self.uow_property_mapping: dict[str, str] = {}
        registry = RepositoryInterfaceRegistry(domain_path=self.domain_path, logger=self.logger)
        registry.scan()
        self.repository_interfaces = registry.repository_interfaces
        self.uow_property_mapping = registry.uow_property_mapping

    def check_file(self, file_path: Path, tree: ast.AST) -> None:
        """Check a UseCase or DomainService file for interface segregation violations.

        Args:
            file_path: Path to the UseCase or DomainService file
            tree: AST tree of the file
        """
        # Determine if this is a UseCase or DomainService based on path
        is_usecase = "/usecase/" in str(file_path)
        visitor = ClassVisitor(self.repository_interfaces, self.uow_property_mapping, is_usecase)
        visitor.visit(tree)
        for class_usage in visitor.classes:
            self._record_usage(file_path, class_usage)

    def _record_usage(self, file_path: Path, class_usage: ClassInterfaceUsage) -> None:
        for interface_name, used_method_counts in class_usage.interface_usage.items():
            total_methods = len(self.repository_interfaces[interface_name])
            used_methods = sorted(used_method_counts.keys())
            used_count = len(used_methods)
            total_calls = sum(used_method_counts.values())
            usage_rate = (used_count / total_methods) * 100 if total_methods > 0 else 0
            self.all_usages[interface_name].append(usage_rate)

            # Track separately for UseCases and DomainServices
            if class_usage.is_usecase:
                self.usecase_usages[interface_name].append(usage_rate)
            else:
                self.service_usages[interface_name].append(usage_rate)

            # Only check ISP violations for UseCases, not DomainServices
            if not class_usage.is_usecase:
                continue

            is_excluded = interface_name in self.excluded_interfaces
            if usage_rate >= self.isp_threshold:
                continue

            violation = InterfaceSegregationViolation(
                file_path=file_path,
                usecase_class=class_usage.class_name,
                interface_name=interface_name,
                total_methods=total_methods,
                used_methods=used_methods,
                used_method_counts=used_method_counts,
                total_calls=total_calls,
                reason=f"UseCase uses only {used_count}/{total_methods} methods ({usage_rate:.1f}%) "
                f"of {interface_name}. Consider splitting the interface into smaller, "
                f"more focused interfaces.",
                is_excluded=is_excluded,
            )
            self.violations.append(violation)

            if not is_excluded:
                self.logger.warning(
                    f"ISP violation in {file_path.relative_to(self.project_root)}: "
                    f"{class_usage.class_name} uses {used_count}/{total_methods} methods ({usage_rate:.1f}%) "
                    f"of {interface_name}"
                )

    def get_violations(self) -> list[InterfaceSegregationViolation]:
        """Get all interface segregation violations found.

        Returns:
            List of interface segregation violations
        """
        return self.violations

    def get_interface_summary(self) -> dict[str, int]:
        """Get summary of repository interfaces and their method counts.

        Returns:
            Dictionary mapping interface names to method counts
        """
        return {name: len(methods) for name, methods in self.repository_interfaces.items()}
