"""Dependency violation formatters for architecture checker."""

from collections import defaultdict
from pathlib import Path

from rich.console import Console
from rich.table import Table

from scripts.packages.architecture_checker.models.violations import (
    AnemicDomainModelViolation,
    DependencyViolation,
    RaiseExceptionViolation,
    TransactionPatternViolation,
)


class DependencyViolationsFormatter:
    """Format dependency-related violations for display."""

    def __init__(self, project_root: Path):
        """Initialize dependency violations formatter."""
        self.project_root = project_root
        self.console = Console()

    def format_main_code_violations(self, violations: list[DependencyViolation]) -> str:
        """Format main code violations."""
        violations_by_file = defaultdict[Path, list[DependencyViolation]](list)
        for violation in violations:
            violations_by_file[violation.file_path].append(violation)

        output_lines = ["🏗️ Main Code Violations:", ""]

        for file_path, file_violations in violations_by_file.items():
            relative_path = file_path.relative_to(self.project_root)

            violations_table = Table(title=f"📁 {relative_path}", show_header=True, header_style="bold red")
            violations_table.add_column("Line", justify="right", style="yellow")
            violations_table.add_column("Import Statement", style="cyan")
            violations_table.add_column("Violation Type", style="red")

            for violation in file_violations:
                violations_table.add_row(
                    str(violation.line_num), violation.import_statement, f"{violation.violation_type} (not allowed)"
                )

            with self.console.capture() as capture:
                self.console.print(violations_table)
            output_lines.append(capture.get())

        return "\n".join(output_lines)

    def format_test_code_violations(self, test_violations: list[DependencyViolation]) -> str:
        """Format test code violations."""
        test_violations_by_file = defaultdict[Path, list[DependencyViolation]](list)
        for violation in test_violations:
            test_violations_by_file[violation.file_path].append(violation)

        output_lines = ["🧪 Test Code Violations:", ""]

        for file_path, file_violations in test_violations_by_file.items():
            relative_path = file_path.relative_to(self.project_root)

            test_violations_table = Table(title=f"📁 {relative_path}", show_header=True, header_style="bold blue")
            test_violations_table.add_column("Line", justify="right", style="yellow")
            test_violations_table.add_column("Import Statement", style="cyan")
            test_violations_table.add_column("Violation Type", style="red")

            for violation in file_violations:
                test_violations_table.add_row(
                    str(violation.line_num), violation.import_statement, f"{violation.violation_type} (not allowed)"
                )

            with self.console.capture() as capture:
                self.console.print(test_violations_table)
            output_lines.append(capture.get())

        return "\n".join(output_lines)

    def format_transaction_violations(self, transaction_violations: list[TransactionPatternViolation]) -> str:
        """Format transaction pattern violations."""
        transaction_violations_by_file = defaultdict[Path, list[TransactionPatternViolation]](list)
        for violation in transaction_violations:
            transaction_violations_by_file[violation.file_path].append(violation)

        output_lines = [
            "⚠️ Transaction Pattern Violations:",
            "",
            "- Repositories should NOT call commit() or rollback() directly.",
            "- Presentation layer should NOT call commit(), rollback(), or flush().",
            "- Transaction management should be handled at the UseCase layer.",
            "",
        ]

        for file_path, file_violations in transaction_violations_by_file.items():
            relative_path = file_path.relative_to(self.project_root)

            violations_table = Table(title=f"📁 {relative_path}", show_header=True, header_style="bold red")
            violations_table.add_column("Line", justify="right", style="yellow")
            violations_table.add_column("Method", style="red")
            violations_table.add_column("Code", style="cyan")

            for violation in file_violations:
                violations_table.add_row(str(violation.line_num), violation.method, violation.code)

            with self.console.capture() as capture:
                self.console.print(violations_table)
            output_lines.append(capture.get())

        return "\n".join(output_lines)

    def format_anemic_violations(
        self, anemic_violations: list[AnemicDomainModelViolation], anemic_threshold: int
    ) -> str:
        """Format anemic domain model violations."""
        anemic_violations_by_file = defaultdict[Path, list[AnemicDomainModelViolation]](list)
        for violation in anemic_violations:
            anemic_violations_by_file[violation.file_path].append(violation)

        output_lines = [
            "❌ Anemic Domain Model Violations:",
            "",
            "- Domain entities should contain business logic, not just properties and data.",
            "- Consider moving business logic from UseCase layer to these entities.",
            f"- Current threshold: business methods <= {anemic_threshold} is considered anemic.",
            "",
        ]

        for file_path, file_violations in anemic_violations_by_file.items():
            relative_path = file_path.relative_to(self.project_root)

            violations_table = Table(title=f"📁 {relative_path}", show_header=True, header_style="bold cyan")
            violations_table.add_column("Entity", style="cyan")
            violations_table.add_column("Fields/Props", justify="right", style="blue")
            violations_table.add_column("Business Methods", justify="right", style="yellow")
            violations_table.add_column("Reason", style="dim")

            for violation in file_violations:
                violations_table.add_row(
                    violation.class_name,
                    str(violation.property_count),
                    str(violation.business_method_count),
                    violation.reason,
                )

            with self.console.capture() as capture:
                self.console.print(violations_table)
            output_lines.append(capture.get())

        return "\n".join(output_lines)

    def format_summary(
        self,
        violations: list[DependencyViolation],
        test_violations: list[DependencyViolation],
        transaction_violations: list[TransactionPatternViolation],
        anemic_violations: list[AnemicDomainModelViolation],
        raise_violations: list[RaiseExceptionViolation],
    ) -> str:
        """Format summary of violations."""
        violations_by_file = defaultdict[Path, list[DependencyViolation]](list)
        for violation in violations:
            violations_by_file[violation.file_path].append(violation)

        test_violations_by_file = defaultdict[Path, list[DependencyViolation]](list)
        for violation in test_violations:
            test_violations_by_file[violation.file_path].append(violation)

        transaction_violations_by_file = defaultdict[Path, list[TransactionPatternViolation]](list)
        for violation in transaction_violations:
            transaction_violations_by_file[violation.file_path].append(violation)

        anemic_violations_by_file = defaultdict[Path, list[AnemicDomainModelViolation]](list)
        for violation in anemic_violations:
            anemic_violations_by_file[violation.file_path].append(violation)

        raise_violations_by_file = defaultdict[Path, list[RaiseExceptionViolation]](list)
        for violation in raise_violations:
            raise_violations_by_file[violation.file_path].append(violation)

        main_files = len(violations_by_file)
        main_violations = len(violations)
        test_files = len(test_violations_by_file)
        test_violations_count = len(test_violations)
        transaction_files = len(transaction_violations_by_file)
        transaction_violations_count = len(transaction_violations)
        anemic_files = len(anemic_violations_by_file)
        anemic_violations_count = len(anemic_violations)
        raise_files = len(raise_violations_by_file)
        raise_violations_count = len(raise_violations)

        summary_parts: list[str] = []
        if main_violations > 0:
            summary_parts.append(f"{main_files} main code files with {main_violations} import violations")
        if test_violations_count > 0:
            summary_parts.append(f"{test_files} test files with {test_violations_count} import violations")
        if transaction_violations_count > 0:
            summary_parts.append(
                f"{transaction_files} repository files with {transaction_violations_count} transaction violations"
            )
        if anemic_violations_count > 0:
            summary_parts.append(
                f"{anemic_files} domain entity files with {anemic_violations_count} anemic model violations"
            )
        if raise_violations_count > 0:
            summary_parts.append(f"{raise_files} files with {raise_violations_count} raise exception violations")

        if summary_parts:
            return f"📊 Summary: Found {' and '.join(summary_parts)}."
        else:
            total_files = main_files + test_files + transaction_files + anemic_files + raise_files
            total_violations_count = (
                main_violations
                + test_violations_count
                + transaction_violations_count
                + anemic_violations_count
                + raise_violations_count
            )
            return f"📊 Summary: Found {total_files} files with {total_violations_count} total violations."
