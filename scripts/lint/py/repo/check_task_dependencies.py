#!/usr/bin/env python3
"""Check Taskfile.yml and ci.yml for missing or incorrect dependencies.

This script audits task definitions and CI cache configurations to ensure
all necessary files are tracked in sources/generates and cache keys.
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from scripts.packages.dependency_checker.ci_checker import CIChecker
from scripts.packages.dependency_checker.taskfile_checker import TaskfileChecker


class DependencyAuditor:
    """Audit task and CI cache dependencies."""

    def __init__(
        self,
        project_root: Path,
        broad_patterns: list[str] | None = None,
    ) -> None:
        """Initialize auditor.

        Args:
            project_root: Project root directory
            broad_patterns: Patterns to flag as overly broad
        """
        self.project_root = project_root
        self.console = Console()
        self.taskfile_checker = TaskfileChecker(project_root, broad_patterns)
        self.ci_checker = CIChecker(project_root)

    @property
    def violations(self) -> list[str]:
        """Get combined violations from all checkers."""
        return self.taskfile_checker.violations + self.ci_checker.violations

    @property
    def warnings(self) -> list[str]:
        """Get combined warnings from all checkers."""
        return self.taskfile_checker.warnings + self.ci_checker.warnings

    def check_taskfile(self) -> None:
        """Check Taskfile.yml for missing dependencies."""
        self.taskfile_checker.check()

    def check_ci_cache(self) -> None:
        """Check CI cache configurations for missing files."""
        self.ci_checker.check()

    def audit(self) -> bool:
        """Run full audit.

        Returns:
            True if no violations or warnings found, False otherwise
        """
        self.console.print(
            Panel.fit(
                "🔍 Auditing Taskfile and CI Cache Dependencies",
                style="bold cyan",
                border_style="cyan",
            )
        )
        self.console.print()

        self.check_taskfile()
        self.check_ci_cache()

        violations = self.violations
        warnings = self.warnings

        success = len(violations) == 0 and len(warnings) == 0

        if violations:
            self._print_violations(violations)

        if warnings:
            self._print_warnings(warnings)

        if success:
            self.console.print(
                Panel.fit(
                    "✅ No issues found! All dependencies are properly configured.",
                    style="bold green",
                    border_style="green",
                )
            )

        return success

    def _print_violations(self, violations: list[str]) -> None:
        """Print violations in a formatted table."""
        table = Table(title="❌ Violations Found", style="red", show_header=False, box=None)
        table.add_column("Icon", style="red", width=3)
        table.add_column("Message", style="red")

        for violation in violations:
            table.add_row("•", violation)

        self.console.print()
        self.console.print(table)
        self.console.print()

    def _print_warnings(self, warnings: list[str]) -> None:
        """Print warnings in a formatted table."""
        table = Table(title="⚠️  Warnings", style="yellow", show_header=False, box=None)
        table.add_column("Icon", style="yellow", width=3)
        table.add_column("Message", style="yellow")

        for warning in warnings:
            table.add_row("•", warning)

        self.console.print()
        self.console.print(table)
        self.console.print()


def run_check(project_root: Path) -> bool:
    auditor = DependencyAuditor(project_root)
    return auditor.audit()


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Audit Taskfile and CI cache dependencies")
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path.cwd(),
        help="Project root directory (default: current directory)",
    )

    args = parser.parse_args()

    success = run_check(args.project_root)

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
