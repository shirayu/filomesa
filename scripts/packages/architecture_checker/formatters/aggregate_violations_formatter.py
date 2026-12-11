"""Aggregate violations formatter for architecture checker."""

from collections import defaultdict

from scripts.packages.architecture_checker.formatters.base_formatter import BaseViolationFormatter
from scripts.packages.architecture_checker.models.violations import AggregateViolation


class AggregateViolationsFormatter(BaseViolationFormatter):
    """Format aggregate consistency violations for display."""

    def format(self, aggregate_violations: list[AggregateViolation]) -> str:
        """Format aggregate consistency violations table."""
        lines: list[str] = []
        lines.append("=" * 80)
        lines.append("DDD AGGREGATE CONSISTENCY VIOLATIONS")
        lines.append("=" * 80)
        lines.append("")

        # Group by violation type
        violations_by_type: dict[str, list[AggregateViolation]] = defaultdict(list)
        for v in aggregate_violations:
            violations_by_type[v.violation_type].append(v)

        for violation_type in sorted(violations_by_type.keys()):
            violations = violations_by_type[violation_type]

            if violation_type == "direct_save":
                header = "Direct Save/Create Operations on Child Entities"
                description = (
                    "Child entities should only be persisted through their aggregate root to maintain consistency."
                )
            elif violation_type == "direct_delete":
                header = "Direct Delete Operations on Child Entities"
                description = (
                    "Child entities should only be deleted through their aggregate root "
                    "to maintain referential integrity."
                )
            else:
                header = f"Violations: {violation_type}"
                description = "Unknown violation type"

            lines.append(f"{header} ({len(violations)} violation(s))")
            lines.append("-" * 80)
            lines.append(description)
            lines.append("")

            for v in violations:
                rel_path = self._get_relative_path(v.file_path)
                lines.append(f"  File: {rel_path}:{v.line_num}")
                lines.append(f"  Method: {v.method_name}")
                lines.append(f"  Entity: {v.entity_name} (child of {v.aggregate_root})")
                lines.append(f"  Issue: {v.reason}")
                lines.append("")

        lines.append("=" * 80)
        lines.append("DDD Aggregate Pattern Guidance:")
        lines.append("")
        lines.append("1. All modifications to child entities should go through the aggregate root")
        lines.append("2. Repository methods should only save/delete aggregate roots")
        lines.append("3. Cascade operations handle child entities automatically")
        lines.append("")
        lines.append("Example: Instead of save_message(), add message to ChatSession and save the session")
        lines.append("=" * 80)

        return "\n".join(lines)
