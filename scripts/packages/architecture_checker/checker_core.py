"""Core checker functionality for main code validation."""

from __future__ import annotations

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
from scripts.packages.architecture_checker.file_checker import FileChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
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


class CoreChecker:
    """Handles main code file checking logic."""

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
        self.file_checker = FileChecker(project_root, base_checker, dependency_checker, logger)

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
        self.file_checker.check_file(
            file_path,
            layer_stats,
            violations,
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

    def validate_directory_structure(self, config: ArchitectureConfig) -> list[str]:
        """Validate that all required directories and subdirectories exist."""
        missing_items: list[str] = []

        # Check for unauthorized items
        unauthorized_items: list[str] = self._check_unauthorized_items(config)
        if unauthorized_items:
            for unauthorized_item in unauthorized_items:
                missing_items.append(f"Unauthorized item found: {unauthorized_item}")

        for _, layer_config in config.layers.items():
            # Check main layer directory
            if not layer_config.path.exists():
                missing_items.append(f"Layer directory: {layer_config.path}")
                continue

            # Check required subdirectories
            for subdir in layer_config.required_subdirectories:
                subdir_path = layer_config.path / subdir
                if not subdir_path.exists():
                    missing_items.append(f"Required subdirectory: {subdir_path}")

        return missing_items

    def _check_unauthorized_items(self, config: ArchitectureConfig) -> list[str]:
        """Check for directories and files that are not part of Clean Architecture."""
        unauthorized_items: list[str] = []

        # Get allowed directory names from layer configuration
        allowed_dirs: set[str] = set()
        for layer_config in config.layers.values():
            allowed_dirs.add(layer_config.directory_name)

        # Add allowed cache directory
        allowed_dirs.add("__pycache__")

        # Only allow __init__.py and __main__.py files in backend root
        allowed_files: set[str] = {"__init__.py", "__main__.py"}

        # Check all items in backend directory
        if config.backend_root.exists():
            for item in config.backend_root.iterdir():
                if item.is_dir() and item.name not in allowed_dirs:
                    unauthorized_items.append(item.name)
                elif item.is_file() and item.name not in allowed_files:
                    unauthorized_items.append(item.name)

        return unauthorized_items

    def check_all_files(
        self,
        config: ArchitectureConfig,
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
        """Check all Python files in the layer directories."""
        all_python_files: list[Path] = []

        for layer_type, layer_config in config.layers.items():
            if not layer_config.path.exists():
                self.logger.warning(f"{layer_type.value} directory does not exist: {layer_config.path}")
                continue

            self.logger.debug(f"Checking {layer_type.value} layer in {layer_config.path}")
            layer_files: list[Path] = list(layer_config.path.rglob("*.py"))
            all_python_files.extend(layer_files)

        total_files = len([f for f in all_python_files if f.name != "__init__.py"])
        self.logger.debug(f"Found {total_files} Python files to check across all layers")

        checked_files = 0
        for file_path in all_python_files:
            if file_path.name == "__init__.py":
                continue

            self.logger.debug(f"Checking file: {file_path.relative_to(self.project_root)}")
            self.check_file(
                file_path,
                layer_stats,
                violations,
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
            checked_files += 1

        self.logger.debug(f"Checked {checked_files} files")

        # Log layer statistics with dependencies
        self.logger.debug("Layer statistics:")
        for layer_type in sorted(config.layers.keys(), key=lambda x: x.value):
            stats = layer_stats[layer_type]
            self.logger.debug(f"  {layer_type.value}: {stats.files} files, {stats.violations} violations")

            # Log dependencies for this layer
            dep_counts = stats.dependencies.get_non_zero_counts()
            if dep_counts:
                self.logger.debug(f"    Dependencies: {', '.join(dep_counts)}")
            else:
                self.logger.debug("    Dependencies: none")
