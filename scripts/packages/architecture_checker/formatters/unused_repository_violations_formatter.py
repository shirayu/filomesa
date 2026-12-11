"""Unused repository interface violations formatter for architecture checker."""

from rich.table import Table

from scripts.packages.architecture_checker.formatters.base_formatter import BaseViolationFormatter
from scripts.packages.architecture_checker.models.violations import (
    RepositoryInterfaceRegistrationIssue,
    UnusedRepositoryInterfaceViolation,
)


class UnusedRepositoryViolationsFormatter(BaseViolationFormatter):
    """Format unused repository interface violations for display."""

    def format(self, violations: list[UnusedRepositoryInterfaceViolation]) -> str:
        lines: list[str] = []
        lines.append("=" * 80)
        lines.append("REPOSITORY INTERFACE REGISTRATION VIOLATIONS")
        lines.append("=" * 80)
        lines.append("")
        lines.append("Each repository Protocol interface must be exactly one of:")
        lines.append("")
        lines.append("- registered as a property on UnitOfWorkInterface")
        lines.append("- annotated with '# lint: uow-exempt' for direct-DI interfaces")
        lines.append("")
        lines.append("Do not combine both classifications on the same interface.")
        lines.append("")
        lines.append("Context: repository Protocol interfaces are normally registered as properties on")
        lines.append("UnitOfWorkInterface, or annotated with '# lint: uow-exempt' (for interfaces")
        lines.append("injected directly into UseCases, e.g. file-system or read-only repos).")
        lines.append("")

        for v in sorted(violations, key=lambda x: str(x.file_path)):
            rel_path = self._get_relative_path(v.file_path)
            lines.append(f"  File:      {rel_path}")
            lines.append(f"  Interface: {v.interface_name}")
            lines.append(f"  Issue:     {v.reason}")
            lines.append("")

        lines.append("=" * 80)
        lines.append("How to fix:")
        lines.append("")
        lines.append("  Option A - add to UnitOfWorkInterface:")
        lines.append("      @property")
        lines.append("      def my_repo(self) -> MyRepositoryInterface: ...")
        lines.append("")
        lines.append("  Option B - mark as exempt (direct DI, no transaction needed):")
        lines.append("      # lint: uow-exempt - <reason>")
        lines.append("      class MyRepositoryInterface(Protocol): ...")
        lines.append("")
        lines.append("  If both are present, remove one classification and update call sites to match.")
        lines.append("=" * 80)

        return "\n".join(lines)

    def format_statistics(self, violations: list[UnusedRepositoryInterfaceViolation]) -> str:
        table = Table(
            title="Repository Interface Registration Statistics",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("Interface", style="cyan", no_wrap=True)
        table.add_column("File", style="blue", overflow="fold")
        table.add_column("Status", justify="center")

        for v in sorted(violations, key=lambda x: x.interface_name):
            rel_path = self._get_relative_path(v.file_path)
            status = "dual registered/exempt"
            if v.issue == RepositoryInterfaceRegistrationIssue.UNREGISTERED:
                status = "unregistered"
            table.add_row(v.interface_name, str(rel_path), f"❌ {status}")

        if not violations:
            table.add_row("All interfaces", "—", "✅")

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()
