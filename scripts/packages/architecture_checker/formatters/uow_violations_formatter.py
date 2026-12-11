"""Unit of Work violations formatter for architecture checker."""

from scripts.packages.architecture_checker.formatters.base_formatter import BaseViolationFormatter
from scripts.packages.architecture_checker.models.violations import UnitOfWorkViolation


class UowViolationsFormatter(BaseViolationFormatter):
    """Format Unit of Work pattern violations for display."""

    def format(self, uow_violations: list[UnitOfWorkViolation]) -> str:
        """Format Unit of Work pattern violations table."""
        lines: list[str] = []
        lines.append("=" * 80)
        lines.append("UNIT OF WORK PATTERN VIOLATIONS")
        lines.append("=" * 80)
        lines.append("")
        lines.append("UseCases that use multiple repositories should use UnitOfWork pattern to ensure")
        lines.append("transaction atomicity. The following UseCases violate this pattern:")
        lines.append("")

        for v in uow_violations:
            rel_path = self._get_relative_path(v.file_path)
            lines.append(f"  File: {rel_path}")
            lines.append(f"  Class: {v.class_name}")
            lines.append(f"  Method: {v.method_name}")
            lines.append(f"  Repositories used: {', '.join(v.repositories_used)}")
            lines.append(f"  Issue: {v.reason}")
            lines.append("")

        lines.append("=" * 80)
        lines.append("Unit of Work Pattern Guidance:")
        lines.append("")
        lines.append("1. Inject UnitOfWorkInterface instead of individual repositories")
        lines.append("2. Use 'async with uow:' to manage transaction lifecycle")
        lines.append("3. Access repositories via uow properties (e.g., uow.chat, uow.user)")
        lines.append("4. Call 'await uow.commit()' explicitly when all operations succeed")
        lines.append("5. Rollback happens automatically on exception")
        lines.append("")
        lines.append("Example:")
        lines.append("  async def execute(self, request):")
        lines.append("      async with self._uow:")
        lines.append("          user = await self._uow.user.get_user(...)")
        lines.append("          api_key = await self._uow.api_key.create_key(...)")
        lines.append("          await self._uow.commit()")
        lines.append("=" * 80)

        return "\n".join(lines)
