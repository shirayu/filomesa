"""Raise exception violations formatter for architecture checker."""

from rich.table import Table

from scripts.packages.architecture_checker.formatters.base_formatter import BaseViolationFormatter
from scripts.packages.architecture_checker.models.violations import RaiseExceptionViolation


class RaiseViolationsFormatter(BaseViolationFormatter):
    """Format raise exception violations for display."""

    def format(self, raise_violations: list[RaiseExceptionViolation]) -> str:
        """Format detailed raise exception violations."""
        table = Table(title="Raise Exception Violations", show_header=True, header_style="bold red")
        table.add_column("File", style="cyan", overflow="fold")
        table.add_column("Line", justify="right", style="yellow")
        table.add_column("Exception", style="magenta")
        table.add_column("Expected", style="green")
        table.add_column("Code", style="white")
        table.add_column("Reason", style="red")

        for violation in sorted(raise_violations, key=lambda v: (str(v.file_path), v.line_num)):
            rel_path = self._get_relative_path(violation.file_path)
            table.add_row(
                str(rel_path),
                str(violation.line_num),
                violation.exception_type,
                violation.expected,
                violation.code,
                violation.reason,
            )

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()
