from contextlib import contextmanager
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.prompt import Confirm, Prompt
from rich.status import Status
from rich.text import Text


class RichConsole:
    """Enhanced console with Rich formatting capabilities."""

    def __init__(self):
        self.console = Console()

    def print_success(self, message: str, title: str | None = None) -> None:
        """Print success message with green styling."""
        if title:
            panel = Panel(
                Text(message, style="green"),
                title=title,
                title_align="left",
                border_style="green",
            )
            self.console.print(panel)
        else:
            self.console.print(f"✅ {message}", style="green")

    def print_error(self, message: str, title: str | None = None) -> None:
        """Print error message with red styling."""
        if title:
            panel = Panel(
                Text(message, style="red"),
                title=title,
                title_align="left",
                border_style="red",
            )
            self.console.print(panel)
        else:
            self.console.print(f"❌ {message}", style="red")

    def print_warning(self, message: str, title: str | None = None) -> None:
        """Print warning message with yellow styling."""
        if title:
            panel = Panel(
                Text(message, style="yellow"),
                title=title,
                title_align="left",
                border_style="yellow",
            )
            self.console.print(panel)
        else:
            self.console.print(f"⚠️  {message}", style="yellow")

    def print_info(self, message: str, title: str | None = None) -> None:
        """Print info message with blue styling."""
        if title:
            panel = Panel(
                Text(message, style="blue"),
                title=title,
                title_align="left",
                border_style="blue",
            )
            self.console.print(panel)
        else:
            self.console.print(f"ℹ️  {message}", style="blue")

    def print_header(self, title: str, subtitle: str | None = None) -> None:
        """Print a formatted header section."""
        text = Text(title, style="bold cyan")
        if subtitle:
            text.append(f"\n{subtitle}", style="dim")

        panel = Panel(
            text,
            title_align="center",
            border_style="cyan",
            padding=(1, 2),
        )
        self.console.print(panel)

    def confirm_action(self, message: str, default: bool = False) -> bool:
        """Show confirmation prompt with Rich styling."""
        return Confirm.ask(message, default=default, console=self.console)

    def get_input(self, prompt: str, password: bool = False, default: str | None = None) -> str:
        """Get user input with Rich styling."""
        result = Prompt.ask(prompt, password=password, default=default, console=self.console)
        return result or ""

    def print_table_row(self, key: str, value: str, key_style: str = "cyan", value_style: str = "white") -> None:
        """Print a formatted key-value pair."""
        self.console.print(f"{key}: ", style=key_style, end="")
        self.console.print(value, style=value_style)

    def print_separator(self) -> None:
        """Print a visual separator line."""
        self.console.print("─" * 50, style="dim")

    def print_plain(
        self,
        message: str,
        style: str | None = None,
        end: str = "\n",
        *,
        markup: bool = True,
        highlight: bool | None = None,
    ) -> None:
        """Print plain message with optional styling."""
        self.console.print(message, style=style, end=end, markup=markup, highlight=highlight)

    @contextmanager
    def status(self, message: str, spinner: str = "dots"):
        """Context manager for status display with spinner."""
        with Status(message, console=self.console, spinner=spinner) as status:
            yield status

    @contextmanager
    def progress(self, **kwargs: Any):
        """Context manager for progress display."""
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
            console=self.console,
            **kwargs,
        ) as progress:
            yield progress

    def create_progress_task(self, progress: Progress, description: str, total: int | None = None):
        """Create a progress task."""
        return progress.add_task(description, total=total)


# Global instance for consistent usage across the application
rich_console = RichConsole()
