"""Interface Segregation Principle violations formatter for architecture checker."""

from collections import defaultdict
from typing import Any

from pydantic import BaseModel, ConfigDict
from rich.table import Table
from rich.text import Text

from scripts.packages.architecture_checker.formatters.base_formatter import BaseViolationFormatter
from scripts.packages.architecture_checker.models.violations import InterfaceSegregationViolation


class InterfaceData(BaseModel):
    """Structure for interface usage data."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    total_methods: int
    usecases: list[float]
    services: list[float]  # DomainService usage rates
    violations: list[InterfaceSegregationViolation]


class IspViolationsFormatter(BaseViolationFormatter):
    """Format Interface Segregation Principle violations for display."""

    def format(self, isp_violations: list[InterfaceSegregationViolation], isp_checker: Any) -> str:
        """Format Interface Segregation Principle violations and analysis."""
        lines: list[str] = []
        lines.append("INTERFACE SEGREGATION PRINCIPLE ANALYSIS")
        lines.append("")

        if not isp_checker:
            lines.append("ISP check not enabled.")
            return "\n".join(lines)

        # Create summary table
        table_output = self._create_summary_table(isp_violations, isp_checker)
        lines.append(table_output)
        lines.append("")

        # Add detailed violations if any
        detailed_output = self._create_detailed_violations(isp_violations)
        if detailed_output:
            lines.append(detailed_output)

        excluded_output = self._create_excluded_violations(isp_violations)
        if excluded_output:
            lines.append(excluded_output)

        non_excluded_violations = [v for v in isp_violations if not v.is_excluded]
        if non_excluded_violations:
            lines.append("Interface Segregation Principle Guidance:")
            lines.append("")
            lines.append("1. Split large interfaces into smaller, role-specific interfaces")
            lines.append("2. Group related methods that are used together")
            lines.append("3. Consider separate read/write interfaces (Query/Command separation)")
            lines.append("4. UseCases should only depend on the methods they actually use")
            lines.append("")
            lines.append("Example split for UserRepository:")
            lines.append("  - UserQueryRepository: get_user_by_id, list_users, count_users")
            lines.append("  - UserCommandRepository: create_user, update_user, delete_user")
            lines.append("  - UserAuthRepository: get_user_with_password_hash")

        return "\n".join(lines)

    def _create_summary_table(self, isp_violations: list[InterfaceSegregationViolation], isp_checker: Any) -> str:
        """Create summary table for all interfaces."""
        threshold = isp_checker.isp_threshold
        table = Table(
            title=f"Repository Interface Usage Analysis (Threshold: {threshold:.0f}%)",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("Interface", style="cyan", no_wrap=True)
        table.add_column("Methods", justify="right", style="blue")
        table.add_column("UseCases", justify="right", style="green")
        table.add_column("Services", justify="right", style="magenta")
        table.add_column("Violations", justify="right", style="yellow")
        table.add_column("Min Usage", justify="right", style="dim")
        table.add_column("Max Usage", justify="right", style="dim")
        table.add_column("Avg Usage", justify="right", style="dim")
        table.add_column("Status", justify="center")

        # Collect usage data for all interfaces
        interface_data = self._collect_interface_data(isp_violations, isp_checker)

        # Add rows to table
        for interface_name in sorted(interface_data.keys()):
            data = interface_data[interface_name]
            self._add_table_row(table, interface_name, data, threshold)

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def _collect_interface_data(
        self, isp_violations: list[InterfaceSegregationViolation], isp_checker: Any
    ) -> dict[str, InterfaceData]:
        """Collect usage data for all interfaces."""
        interface_data: dict[str, InterfaceData] = {}

        # Initialize with all interfaces from checker
        for interface_name, methods in sorted(isp_checker.repository_interfaces.items()):
            usecase_usage_rates = isp_checker.usecase_usages.get(interface_name, [])
            service_usage_rates = isp_checker.service_usages.get(interface_name, [])
            interface_data[interface_name] = InterfaceData(
                total_methods=len(methods),
                usecases=list(usecase_usage_rates),
                services=list(service_usage_rates),
                violations=[],
            )

        # Group violations by interface
        for v in isp_violations:
            if v.interface_name not in interface_data:
                interface_data[v.interface_name] = InterfaceData(
                    total_methods=0, usecases=[], services=[], violations=[]
                )
            interface_data[v.interface_name].violations.append(v)

        return interface_data

    def _add_table_row(self, table: Table, interface_name: str, data: InterfaceData, threshold: float) -> None:
        """Add a single row to the summary table."""
        all_violations = list(data.violations)
        non_excluded_violations = [v for v in all_violations if not v.is_excluded]
        violation_count = len(non_excluded_violations)
        usecase_count = len(data.usecases)
        service_count = len(data.services)
        has_excluded = len(all_violations) > len(non_excluded_violations)

        # Calculate usage statistics (combined)
        all_usages = data.usecases + data.services
        if all_usages:
            min_usage_str = self._format_usage_percentage(min(all_usages), threshold)
            max_usage_str = self._format_usage_percentage(max(all_usages), threshold)
            avg_usage = sum(all_usages) / len(all_usages)
            avg_usage_str = self._format_usage_percentage(avg_usage, threshold)
        else:
            min_usage_str = "-"
            max_usage_str = "-"
            avg_usage_str = "-"

        # Determine status
        status = self._determine_status(violation_count, usecase_count, service_count, has_excluded)

        # Add row
        total_methods_str = str(data.total_methods)
        table.add_row(
            interface_name,
            total_methods_str,
            str(usecase_count) if usecase_count > 0 else "-",
            str(service_count) if service_count > 0 else "-",
            str(violation_count) if violation_count > 0 else "0",
            min_usage_str,
            max_usage_str,
            avg_usage_str,
            status,
        )

    def _format_usage_percentage(self, usage: float, threshold: float) -> Text:
        """Format usage percentage with color coding."""
        if usage < threshold:
            return Text(f"❌ {usage:5.1f}%", style="red")
        return Text(f"✅ {usage:5.1f}%", style="green")

    def _determine_status(
        self, violation_count: int, usecase_count: int, service_count: int, has_excluded: bool
    ) -> Text:
        """Determine status text for interface."""
        if violation_count == 0 and usecase_count == 0 and service_count == 0:
            return Text("⚪ No usage", style="dim")
        if violation_count == 0 and has_excluded:
            return Text("⚪ Excluded", style="yellow")
        if violation_count == 0:
            return Text("✅ Healthy", style="green")
        return Text(f"❌ {violation_count}", style="red")

    def _create_detailed_violations(self, isp_violations: list[InterfaceSegregationViolation]) -> str:
        """Create detailed violation section."""
        non_excluded_violations = [v for v in isp_violations if not v.is_excluded]
        if not non_excluded_violations:
            return ""

        lines: list[str] = []
        lines.append("=" * 80)
        lines.append("DETAILED VIOLATIONS")
        lines.append("=" * 80)
        lines.append("")
        lines.append("UseCases that use only a small fraction of a repository interface's methods")
        lines.append("indicate that the interface may be too large and should be split:")
        lines.append("")

        # Group non-excluded violations by interface
        non_excluded_by_interface: dict[str, list[InterfaceSegregationViolation]] = defaultdict(list)
        for v in non_excluded_violations:
            non_excluded_by_interface[v.interface_name].append(v)

        for interface_name in sorted(non_excluded_by_interface.keys()):
            violations = non_excluded_by_interface[interface_name]
            lines.append(f"Interface: {interface_name}")
            lines.append(f"  Total methods: {violations[0].total_methods}")
            lines.append(f"  Violations: {len(violations)} UseCase(s)")
            lines.append("")

            for v in violations:
                rel_path = self._get_relative_path(v.file_path)
                usage_rate = v.usage_rate
                lines.append(f"    UseCase: {v.usecase_class}")
                lines.append(f"    File: {rel_path}")
                lines.append(f"    Usage: {len(v.used_methods)}/{v.total_methods} methods ({usage_rate:.1f}%)")
                lines.append(f"    Used methods: {self._format_used_methods(v)}")
                lines.append("")

            lines.append("")

        return "\n".join(lines)

    def _create_excluded_violations(self, isp_violations: list[InterfaceSegregationViolation]) -> str:
        """Create excluded violation section."""
        excluded_violations = [v for v in isp_violations if v.is_excluded]
        if not excluded_violations:
            return ""

        lines: list[str] = []

        table = Table(
            title="Excluded ISP Violations",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("Interface", style="cyan", no_wrap=True)
        table.add_column("UseCase", style="green")
        table.add_column("File", style="blue")
        table.add_column("Calls", justify="right", style="yellow")
        table.add_column("Usage", justify="right", style="yellow")
        table.add_column("Methods (count)", style="dim")

        for v in sorted(
            excluded_violations, key=lambda item: (item.interface_name, str(item.file_path), item.usecase_class)
        ):
            rel_path = str(self._get_relative_path(v.file_path))
            used_methods = self._format_used_methods(v)
            usage = f"{len(v.used_methods)}/{v.total_methods} ({v.usage_rate:.1f}%)"
            table.add_row(
                v.interface_name,
                v.usecase_class,
                rel_path,
                str(v.total_calls),
                usage,
                used_methods,
            )

        with self.console.capture() as capture:
            self.console.print(table)
        lines.append(capture.get())
        return "\n".join(lines)

    @staticmethod
    def _format_used_methods(violation: InterfaceSegregationViolation) -> str:
        """Format used methods with call counts."""
        if not violation.used_methods:
            return "-"
        if not violation.used_method_counts:
            return ", ".join(violation.used_methods)
        items = [f"{name} ({violation.used_method_counts.get(name, 0)})" for name in sorted(violation.used_methods)]
        return ", ".join(items)
