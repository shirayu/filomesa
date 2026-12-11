"""Pattern statistics formatters for architecture checker (Aggregate, UoW, ISP, Raise)."""

from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

from scripts.packages.architecture_checker.models.config import RaiseCheckerConfig


class PatternStatisticsFormatter:
    """Format pattern-related statistics for display."""

    def __init__(
        self,
        project_root: Path,
        aggregate_checker: Any | None = None,
        uow_checker: Any | None = None,
        isp_checker: Any | None = None,
        raise_checker_config: RaiseCheckerConfig | None = None,
        raise_violations_count: int = 0,
    ):
        """Initialize pattern statistics formatter."""
        self.project_root = project_root
        self.aggregate_checker = aggregate_checker
        self.uow_checker = uow_checker
        self.isp_checker = isp_checker
        self.raise_checker_config = raise_checker_config
        self.raise_violations_count = raise_violations_count
        self.console = Console()

    def format_aggregate_statistics(self) -> str:
        """Format aggregate consistency statistics table."""
        if not self.aggregate_checker:
            return self._render_message_table(
                "DDD Aggregate Consistency",
                Text("Not configured - skipping aggregate checks", style="dim"),
            )

        table = self._build_aggregate_table()
        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def format_uow_statistics(self) -> str:
        """Format Unit of Work pattern statistics table."""
        title = "Unit of Work Pattern Statistics"
        table = Table(title=title, show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", justify="right", style="yellow")
        table.add_column("Status", justify="center")

        # Get statistics from checker
        total_usecases = 0
        usecases_with_multiple_repos = 0
        usecases_with_uow = 0

        if self.uow_checker:
            total_usecases = self.uow_checker.total_usecases_checked
            usecases_with_multiple_repos = self.uow_checker.usecases_with_multiple_repos
            usecases_with_uow = self.uow_checker.usecases_with_uow

        uow_violations_count = 0  # Will be passed from caller

        # Total UseCases checked
        table.add_row(
            "Total UseCases checked",
            str(total_usecases),
            Text("📊", style="blue"),
        )

        # UseCases using multiple repositories
        multi_repo_icon = "📝" if usecases_with_multiple_repos > 0 else "🚫"
        table.add_row(
            "UseCases with multiple repos",
            str(usecases_with_multiple_repos),
            Text(multi_repo_icon, style="yellow"),
        )

        # UseCases correctly using UoW
        uow_correct_icon = "✅" if usecases_with_uow > 0 else "🚫"
        uow_correct_style = "green" if usecases_with_uow > 0 else "dim"
        table.add_row(
            "UseCases using UoW correctly",
            str(usecases_with_uow),
            Text(uow_correct_icon, style=uow_correct_style),
        )

        # UseCases with violations
        status_icon = "✅" if uow_violations_count == 0 else "❌"
        status_style = "green" if uow_violations_count == 0 else "red"
        table.add_row(
            "UseCases with UoW violations",
            str(uow_violations_count),
            Text(status_icon, style=status_style),
        )

        # Capture table as string
        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    @staticmethod
    def _format_children(children: list[str]) -> str:
        if len(children) == 1:
            return f"1 ({children[0]})"
        children_names = ", ".join(children[:2])
        if len(children) > 2:
            children_names += f", +{len(children) - 2} more"
        return f"{len(children)} ({children_names})"

    @staticmethod
    def _aggregate_status_cells(violation_count: int) -> tuple[Text, Text]:
        if violation_count == 0:
            return Text("✅", style="green"), Text("🚫 (0)", style="green")
        return Text("❌", style="red"), Text(f"❌ ({violation_count})", style="red")

    def _render_message_table(self, title: str, message: Text) -> str:
        table = Table(title=title, show_header=True, header_style="bold magenta")
        table.add_column("Status", style="cyan")
        table.add_row(message)
        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def _build_aggregate_table(self) -> Table:
        assert self.aggregate_checker is not None
        table = Table(title="DDD Aggregate Consistency", show_header=True, header_style="bold magenta")
        table.add_column("Aggregate Root", style="cyan", no_wrap=True)
        table.add_column("Children", style="blue")
        table.add_column("Checked Files", justify="right", style="green")
        table.add_column("Violations", justify="center")
        table.add_column("Status", justify="center")

        aggregate_config = self.aggregate_checker.aggregate_config
        checked_file_count = self.aggregate_checker.get_checked_file_count()
        violations_by_aggregate = self.aggregate_checker.get_violations_by_aggregate()

        for aggregate_root, children in sorted(aggregate_config.aggregates.items()):
            children_display = self._format_children(children)
            violation_count = len(violations_by_aggregate.get(aggregate_root, []))
            status_icon, violations_display = self._aggregate_status_cells(violation_count)
            table.add_row(aggregate_root, children_display, str(checked_file_count), violations_display, status_icon)
        return table

    def format_isp_statistics(self, isp_violations: list[Any]) -> str:
        """Format Interface Segregation Principle statistics table."""
        table = Table(title="Interface Segregation Principle Statistics", show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan", no_wrap=True)
        table.add_column("Value", justify="right", style="yellow")
        table.add_column("Status", justify="center")

        # Count violations
        non_excluded_violations = [v for v in isp_violations if not v.is_excluded]
        excluded_violations = [v for v in isp_violations if v.is_excluded]
        non_excluded_count = len(non_excluded_violations)
        excluded_count = len(excluded_violations)

        # Threshold info (show first for context)
        if self.isp_checker:
            threshold_text = f"{self.isp_checker.isp_threshold:.0f}%"
            table.add_row("Violation threshold", threshold_text, "⚙️")

        # Repository interfaces scanned
        interface_count = len(self.isp_checker.repository_interfaces) if self.isp_checker else 0
        table.add_row("Repository interfaces scanned", str(interface_count), "ℹ️")

        # UseCases with violations (non-excluded)
        status_icon = "✅" if non_excluded_count == 0 else "❌"
        status_style = "green" if non_excluded_count == 0 else "red"
        table.add_row(
            "UseCases with ISP violations",
            str(non_excluded_count),
            Text(status_icon, style=status_style),
        )

        # UseCases with excluded violations
        if excluded_count > 0:
            table.add_row(
                "UseCases with excluded violations",
                str(excluded_count),
                Text("⚪", style="yellow"),
            )

        # Capture table as string
        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def format_uow_usage_statistics(self, uow_usage_violations: list[Any]) -> str:
        """Format Unit of Work usage statistics table."""
        uow_usage_title = "Unit of Work Usage Pattern Statistics"
        uow_usage_table = Table(title=uow_usage_title, show_header=True, header_style="bold yellow")
        uow_usage_table.add_column("UseCase", style="cyan", no_wrap=True)
        uow_usage_table.add_column("Status", justify="center")
        uow_usage_table.add_column("async with uow", justify="center")
        uow_usage_table.add_column("await commit()", justify="center")
        uow_usage_table.add_column("Reason", justify="left", style="dim")

        if not uow_usage_violations:
            self._add_successful_uow_usage_row(uow_usage_table)
        else:
            for violation in uow_usage_violations:
                self._add_uow_usage_row(uow_usage_table, violation)

        with self.console.capture() as capture:
            self.console.print(uow_usage_table)
        return capture.get()

    def format_raise_statistics(self) -> str:
        """Format statistics for the raise exception checker."""
        table = Table(title="Exception Handling Statistics", show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right", style="yellow")
        table.add_column("Status", justify="center")

        config = self.raise_checker_config
        enforcement_enabled = bool(config and config.enforce_app_exception)
        rules_count = len(config.rules) if config else 0
        violations_count = self.raise_violations_count

        enforcement_icon = "✅" if enforcement_enabled else "⚠️"
        enforcement_style = "green" if enforcement_enabled else "yellow"
        enforcement_value = "Enabled" if enforcement_enabled else "Disabled"
        if not config:
            enforcement_value = "Not configured"
            enforcement_icon = "⚠️"
            enforcement_style = "yellow"

        table.add_row("AppException enforcement", enforcement_value, Text(enforcement_icon, style=enforcement_style))
        table.add_row("Configured exception rules", str(rules_count), Text("ℹ️", style="blue"))

        violation_icon = "✅" if violations_count == 0 else "❌"
        violation_style = "green" if violations_count == 0 else "red"
        table.add_row("Raise violations", str(violations_count), Text(violation_icon, style=violation_style))

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    @staticmethod
    def _add_successful_uow_usage_row(uow_usage_table: Table) -> None:
        uow_usage_table.add_row(
            "All UseCases",
            Text("✅", style="green"),
            Text("✅", style="green"),
            Text("✅", style="green"),
            "All UseCases using UnitOfWork follow proper patterns",
        )

    @staticmethod
    def _add_uow_usage_row(uow_usage_table: Table, violation: Any) -> None:
        async_with_icon = "✅" if violation.has_async_with else "❌"
        async_with_style = "green" if violation.has_async_with else "red"

        commit_icon = "✅" if violation.has_commit else "❌"
        commit_style = "green" if violation.has_commit else "red"

        uow_usage_table.add_row(
            violation.class_name,
            Text("❌", style="red"),
            Text(async_with_icon, style=async_with_style),
            Text(commit_icon, style=commit_style),
            violation.reason,
        )
