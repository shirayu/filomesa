"""Architecture checker facade for coordinating multiple checkers."""

import logging
from pathlib import Path

from scripts.packages.architecture_checker.checker_core import CoreChecker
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
from scripts.packages.architecture_checker.checkers.unused_repository_checker import UnusedRepositoryChecker
from scripts.packages.architecture_checker.formatters.violation_formatter import ViolationFormatter
from scripts.packages.architecture_checker.models.config import (
    AggregateConfig,
    ArchitectureConfig,
    RaiseCheckerConfig,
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
    UnitOfWorkUsageViolation,
    UnitOfWorkViolation,
    UnusedRepositoryInterfaceViolation,
)
from scripts.packages.architecture_checker.test_layer_checker import UnitTestLayerChecker


class ArchitectureDependencyChecker:
    """Checks Clean Architecture dependency rules."""

    def __init__(
        self,
        config: ArchitectureConfig,
        anemic_threshold: int = 1,
        aggregate_config: AggregateConfig | None = None,
        isp_threshold: float = 30.0,
        check_isp: bool = False,
        isp_excluded_interfaces: list[str] | None = None,
        raise_checker_config: RaiseCheckerConfig | None = None,
    ):
        self.config = config
        self.project_root = config.backend_root.parent
        self.violations: list[DependencyViolation] = []
        self.transaction_violations: list[TransactionPatternViolation] = []
        self.uow_usage_violations: list[UnitOfWorkUsageViolation] = []
        self.anemic_violations: list[AnemicDomainModelViolation] = []
        self.aggregate_violations: list[AggregateViolation] = []
        self.uow_violations: list[UnitOfWorkViolation] = []
        self.isp_violations: list[InterfaceSegregationViolation] = []
        self.raise_violations: list[RaiseExceptionViolation] = []
        self.unused_repo_violations: list[UnusedRepositoryInterfaceViolation] = []
        self.domain_model_stats = DomainModelStatistics()
        self.anemic_threshold = anemic_threshold
        self.aggregate_config = aggregate_config
        self.check_isp = check_isp
        self.raise_checker_config = raise_checker_config
        self.layer_stats: dict[LayerType, LayerStatistics] = {
            layer_type: LayerStatistics() for layer_type in config.layers.keys()
        }
        # Test-specific attributes
        self.test_config: ArchitectureConfig | None = None
        self.test_violations: list[DependencyViolation] = []
        self.test_layer_stats: dict[LayerType, LayerStatistics] = {}
        self.logger = logging.getLogger(__name__)

        # Initialize checkers
        self.base_checker = BaseChecker(config)
        self.dependency_checker = DependencyChecker(config)
        self.transaction_checker = TransactionPatternChecker(self.project_root)
        self.anemic_model_checker = AnemicDomainModelChecker(self.project_root, anemic_threshold)
        self.aggregate_checker = AggregateChecker(self.project_root, aggregate_config) if aggregate_config else None
        self.uow_checker = UnitOfWorkChecker(self.project_root)
        self.unused_repo_checker = UnusedRepositoryChecker(
            self.project_root,
            config.layers[LayerType.DOMAIN].path,
        )
        self.isp_checker = (
            InterfaceSegregationChecker(
                self.project_root,
                config.layers[LayerType.DOMAIN].path,
                isp_threshold,
                isp_excluded_interfaces,
            )
            if check_isp
            else None
        )
        self.raise_checker = (
            RaiseExceptionChecker(self.project_root, raise_checker_config) if raise_checker_config else None
        )

        # Initialize helper checkers
        self.core_checker = CoreChecker(
            self.project_root,
            self.base_checker,
            self.dependency_checker,
            self.logger,
        )
        self.test_checker = UnitTestLayerChecker(
            self.project_root,
            self.base_checker,
            config.package_name,
            self.logger,
        )

    @classmethod
    def create_with_config(
        cls,
        backend_root: Path,
        package_name: str,
        domain_name: str = "domain",
        usecase_name: str = "usecase",
        infrastructure_name: str = "infrastructure",
        presentation_name: str = "presentation",
        application_name: str | None = None,
        anemic_threshold: int = 1,
        aggregate_config: AggregateConfig | None = None,
        isp_threshold: float = 30.0,
        check_isp: bool = False,
        isp_excluded_interfaces: list[str] | None = None,
        raise_checker_config: RaiseCheckerConfig | None = None,
    ) -> ArchitectureDependencyChecker:
        """Create checker with Clean Architecture configuration."""
        config = ArchitectureConfig.create_clean_architecture(
            backend_root,
            package_name,
            domain_name,
            usecase_name,
            infrastructure_name,
            presentation_name,
            application_name,
        )
        return cls(
            config,
            anemic_threshold,
            aggregate_config,
            isp_threshold,
            check_isp,
            isp_excluded_interfaces,
            raise_checker_config,
        )

    def check_file(self, file_path: Path) -> None:
        """Check a single Python file for dependency violations."""
        self.core_checker.check_file(
            file_path,
            self.layer_stats,
            self.violations,
            self.transaction_checker,
            self.anemic_model_checker,
            self.aggregate_checker,
            self.uow_checker,
            self.isp_checker,
            self.raise_checker,
            self.transaction_violations,
            self.anemic_violations,
            self.aggregate_violations,
            self.uow_violations,
            self.isp_violations,
            self.raise_violations,
            self.domain_model_stats,
        )

    def validate_directory_structure(self) -> list[str]:
        """Validate that all required directories and subdirectories exist."""
        return self.core_checker.validate_directory_structure(self.config)

    def check_all_files(self) -> None:
        """Check all Python files in the layer directories."""
        self.core_checker.check_all_files(
            self.config,
            self.layer_stats,
            self.violations,
            self.transaction_checker,
            self.anemic_model_checker,
            self.aggregate_checker,
            self.uow_checker,
            self.isp_checker,
            self.raise_checker,
            self.transaction_violations,
            self.anemic_violations,
            self.aggregate_violations,
            self.uow_violations,
            self.isp_violations,
            self.raise_violations,
            self.domain_model_stats,
        )
        self.unused_repo_checker.check()
        self.unused_repo_violations.extend(self.unused_repo_checker.get_violations())

    def setup_test_config(
        self,
        tests_root: Path,
        domain_name: str = "domain",
        usecase_name: str = "usecase",
        infrastructure_name: str = "infrastructure",
        presentation_name: str = "presentation",
        application_name: str | None = None,
    ) -> None:
        """Setup test architecture configuration."""
        self.test_layer_stats = self.test_checker.setup_test_config(
            tests_root,
            domain_name,
            usecase_name,
            infrastructure_name,
            presentation_name,
            application_name,
        )
        self.test_config = self.test_checker.test_config

    def check_test_file(self, file_path: Path) -> None:
        """Check a single test Python file for dependency violations."""
        self.test_checker.check_test_file(file_path, self.test_layer_stats, self.test_violations)

    def validate_test_directory_structure(self) -> list[str]:
        """Validate that all required test directories and subdirectories exist."""
        return self.test_checker.validate_test_directory_structure()

    def check_all_test_files(self) -> None:
        """Check all Python test files in the test directories."""
        self.test_checker.check_all_test_files(self.test_layer_stats, self.test_violations)

    def format_violations(self) -> str:
        """Format violations for display."""
        formatter = ViolationFormatter(
            self.project_root,
            self.config,
            self.test_config,
            self.layer_stats,
            self.test_layer_stats,
            self.violations,
            self.test_violations,
            self.transaction_violations,
            self.uow_usage_violations,
            self.anemic_violations,
            self.anemic_threshold,
            self.aggregate_violations,
            self.aggregate_checker,
            self.uow_violations,
            self.uow_checker,
            self.isp_violations,
            self.isp_checker,
            self.raise_violations,
            self.raise_checker_config,
            self.unused_repo_violations,
        )
        return formatter.format_all()
