"""Violation formatter for displaying architecture violations."""

from pathlib import Path
from typing import Any

from scripts.packages.architecture_checker.formatters.dependency_violations_formatter import (
    DependencyViolationsFormatter,
)
from scripts.packages.architecture_checker.formatters.layer_statistics_formatter import (
    LayerStatisticsFormatter,
)
from scripts.packages.architecture_checker.formatters.pattern_statistics_formatter import (
    PatternStatisticsFormatter,
)
from scripts.packages.architecture_checker.formatters.pattern_violations_formatter import (
    PatternViolationsFormatter,
)
from scripts.packages.architecture_checker.formatters.transaction_statistics_formatter import (
    TransactionStatisticsFormatter,
)
from scripts.packages.architecture_checker.formatters.unused_repository_violations_formatter import (
    UnusedRepositoryViolationsFormatter,
)
from scripts.packages.architecture_checker.models.config import ArchitectureConfig, RaiseCheckerConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import LayerStatistics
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


class ViolationFormatter:
    """Format architecture violations for display."""

    def __init__(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        test_config: ArchitectureConfig | None,
        layer_stats: dict[LayerType, LayerStatistics],
        test_layer_stats: dict[LayerType, LayerStatistics],
        violations: list[DependencyViolation],
        test_violations: list[DependencyViolation],
        transaction_violations: list[TransactionPatternViolation],
        uow_usage_violations: list[UnitOfWorkUsageViolation],
        anemic_violations: list[AnemicDomainModelViolation],
        anemic_threshold: int,
        aggregate_violations: list[AggregateViolation] | None = None,
        aggregate_checker: Any | None = None,
        uow_violations: list[UnitOfWorkViolation] | None = None,
        uow_checker: Any | None = None,
        isp_violations: list[InterfaceSegregationViolation] | None = None,
        isp_checker: Any | None = None,
        raise_violations: list[RaiseExceptionViolation] | None = None,
        raise_checker_config: RaiseCheckerConfig | None = None,
        unused_repo_violations: list[UnusedRepositoryInterfaceViolation] | None = None,
    ):
        """Initialize formatter."""
        self.project_root = project_root
        self.config = config
        self.test_config = test_config
        self.layer_stats = layer_stats
        self.test_layer_stats = test_layer_stats
        self.violations = violations
        self.test_violations = test_violations
        self.transaction_violations = transaction_violations
        self.uow_usage_violations = uow_usage_violations
        self.anemic_violations = anemic_violations
        self.anemic_threshold = anemic_threshold
        self.aggregate_violations = aggregate_violations or []
        self.aggregate_checker = aggregate_checker
        self.uow_violations = uow_violations or []
        self.uow_checker = uow_checker
        self.isp_violations = isp_violations or []
        self.isp_checker = isp_checker
        self.raise_violations = raise_violations or []
        self.raise_checker_config = raise_checker_config
        self.unused_repo_violations = unused_repo_violations or []

        # Initialize specialized formatters
        self.layer_stats_formatter = LayerStatisticsFormatter(
            project_root=project_root,
            config=config,
            test_config=test_config,
            layer_stats=layer_stats,
            test_layer_stats=test_layer_stats,
        )
        self.transaction_stats_formatter = TransactionStatisticsFormatter(
            project_root=project_root,
            config=config,
            transaction_violations=transaction_violations,
            anemic_violations=anemic_violations,
            anemic_threshold=anemic_threshold,
        )
        self.pattern_stats_formatter = PatternStatisticsFormatter(
            project_root=project_root,
            aggregate_checker=aggregate_checker,
            uow_checker=uow_checker,
            isp_checker=isp_checker,
            raise_checker_config=raise_checker_config,
            raise_violations_count=len(self.raise_violations),
        )
        self.dependency_violations_formatter = DependencyViolationsFormatter(project_root=project_root)
        self.pattern_violations_formatter = PatternViolationsFormatter(project_root=project_root)
        self.unused_repo_formatter = UnusedRepositoryViolationsFormatter(project_root=project_root)

    def format_all(self) -> str:
        """Format all violation tables and statistics."""
        output_lines: list[str] = []

        # Main statistics table
        output_lines.append(self.layer_stats_formatter.format_main_statistics())

        # Test statistics table (if available)
        if self.test_config and self.test_layer_stats:
            output_lines.append("")
            output_lines.append(self.layer_stats_formatter.format_test_statistics())

        # Transaction pattern statistics
        output_lines.append("")
        output_lines.append(self.transaction_stats_formatter.format_transaction_statistics())

        # Unit of Work usage statistics
        output_lines.append("")
        output_lines.append(self.pattern_stats_formatter.format_uow_usage_statistics(self.uow_usage_violations))

        # Domain model health statistics
        output_lines.append("")
        output_lines.append(self.transaction_stats_formatter.format_domain_model_statistics())

        # Aggregate consistency statistics
        output_lines.append("")
        output_lines.append(self.pattern_stats_formatter.format_aggregate_statistics())

        # Unit of Work pattern statistics
        output_lines.append("")
        output_lines.append(self.pattern_stats_formatter.format_uow_statistics())

        # Interface Segregation Principle statistics
        output_lines.append("")
        output_lines.append(self.pattern_stats_formatter.format_isp_statistics(self.isp_violations))

        # Exception handling statistics
        output_lines.append("")
        output_lines.append(self.pattern_stats_formatter.format_raise_statistics())

        # Repository interface registration statistics
        output_lines.append("")
        output_lines.append(self.unused_repo_formatter.format_statistics(self.unused_repo_violations))

        # Check if there are any violations (excluding excluded ISP violations)
        non_excluded_isp_violations = (
            [v for v in self.isp_violations if not v.is_excluded] if self.isp_violations else []
        )
        total_violations = (
            len(self.violations)
            + len(self.test_violations)
            + len(self.transaction_violations)
            + len(self.uow_usage_violations)
            + len(self.anemic_violations)
            + len(self.aggregate_violations)
            + len(self.uow_violations)
            + len(self.raise_violations)
            + len(non_excluded_isp_violations)
            + len(self.unused_repo_violations)
        )
        if total_violations == 0:
            has_excluded_isp = any(v.is_excluded for v in self.isp_violations)
            if has_excluded_isp:
                output_lines.append("")
                output_lines.append(
                    self.pattern_violations_formatter.format_isp_violations(self.isp_violations, self.isp_checker)
                )
            output_lines.append("")
            output_lines.append("✅ No Clean Architecture dependency violations found in main or test code.")
            output_lines.append(
                "⚠️ Note: This tool checks import dependencies and repository transaction patterns. "
                + "Other implementation-level violations may exist."
            )
            return "\n".join(output_lines)

        # Show violations
        output_lines.append("")
        output_lines.append("❌ Clean Architecture dependency violations found:")
        output_lines.append("")

        # Main code violations
        if self.violations:
            output_lines.append(self.dependency_violations_formatter.format_main_code_violations(self.violations))

        # Test code violations
        if self.test_violations:
            output_lines.append("")
            output_lines.append(self.dependency_violations_formatter.format_test_code_violations(self.test_violations))

        # Transaction pattern violations
        if self.transaction_violations:
            output_lines.append("")
            output_lines.append(
                self.dependency_violations_formatter.format_transaction_violations(self.transaction_violations)
            )

        # Anemic domain model violations
        if self.anemic_violations:
            output_lines.append("")
            output_lines.append(
                self.dependency_violations_formatter.format_anemic_violations(
                    self.anemic_violations, self.anemic_threshold
                )
            )

        # Aggregate consistency violations
        if self.aggregate_violations:
            output_lines.append("")
            output_lines.append(
                self.pattern_violations_formatter.format_aggregate_violations(self.aggregate_violations)
            )

        # Unit of Work pattern violations
        if self.uow_violations:
            output_lines.append("")
            output_lines.append(self.pattern_violations_formatter.format_uow_violations(self.uow_violations))

        # Interface Segregation Principle violations
        if self.isp_violations:
            output_lines.append("")
            output_lines.append(
                self.pattern_violations_formatter.format_isp_violations(self.isp_violations, self.isp_checker)
            )

        # Raise exception violations
        if self.raise_violations:
            output_lines.append("")
            output_lines.append(self.pattern_violations_formatter.format_raise_violations(self.raise_violations))

        # Unused repository interface violations
        if self.unused_repo_violations:
            output_lines.append("")
            output_lines.append(self.unused_repo_formatter.format(self.unused_repo_violations))

        # Summary
        output_lines.append("")
        output_lines.append(
            self.dependency_violations_formatter.format_summary(
                self.violations,
                self.test_violations,
                self.transaction_violations,
                self.anemic_violations,
                self.raise_violations,
            )
        )

        return "\n".join(output_lines)
