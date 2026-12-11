"""Pattern violation formatters for architecture checker (Aggregate, UoW, ISP, Raise)."""

from pathlib import Path
from typing import Any

from scripts.packages.architecture_checker.formatters.aggregate_violations_formatter import (
    AggregateViolationsFormatter,
)
from scripts.packages.architecture_checker.formatters.isp_violations_formatter import IspViolationsFormatter
from scripts.packages.architecture_checker.formatters.raise_violations_formatter import (
    RaiseViolationsFormatter,
)
from scripts.packages.architecture_checker.formatters.uow_violations_formatter import UowViolationsFormatter
from scripts.packages.architecture_checker.models.violations import (
    AggregateViolation,
    InterfaceSegregationViolation,
    RaiseExceptionViolation,
    UnitOfWorkViolation,
)


class PatternViolationsFormatter:
    """Format pattern-related violations for display."""

    def __init__(self, project_root: Path):
        """Initialize pattern violations formatter."""
        self.project_root = project_root
        self._aggregate_formatter = AggregateViolationsFormatter(project_root)
        self._uow_formatter = UowViolationsFormatter(project_root)
        self._isp_formatter = IspViolationsFormatter(project_root)
        self._raise_formatter = RaiseViolationsFormatter(project_root)

    def format_aggregate_violations(self, aggregate_violations: list[AggregateViolation]) -> str:
        """Format aggregate consistency violations table."""
        return self._aggregate_formatter.format(aggregate_violations)

    def format_uow_violations(self, uow_violations: list[UnitOfWorkViolation]) -> str:
        """Format Unit of Work pattern violations table."""
        return self._uow_formatter.format(uow_violations)

    def format_isp_violations(self, isp_violations: list[InterfaceSegregationViolation], isp_checker: Any) -> str:
        """Format Interface Segregation Principle violations and analysis."""
        return self._isp_formatter.format(isp_violations, isp_checker)

    def format_raise_violations(self, raise_violations: list[RaiseExceptionViolation]) -> str:
        """Format detailed raise exception violations."""
        return self._raise_formatter.format(raise_violations)
