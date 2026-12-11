"""Base formatter for architecture checker violations."""

from pathlib import Path

from rich.console import Console


class BaseViolationFormatter:
    """Base class for violation formatters."""

    def __init__(self, project_root: Path):
        """Initialize base formatter."""
        self.project_root = project_root
        self.console = Console()

    def _get_relative_path(self, file_path: Path) -> Path:
        """Get relative path from project root."""
        try:
            return file_path.relative_to(self.project_root)
        except ValueError:
            return file_path
