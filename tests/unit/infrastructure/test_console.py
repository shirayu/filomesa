"""Tests for the Rich console infrastructure."""

from __future__ import annotations

from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console
from rich.progress import Progress
from rich.status import Status

from filomesa.infrastructure.console import RichConsole


@pytest.fixture
def console() -> RichConsole:
    """Create a RichConsole instance for testing."""
    return RichConsole()


@pytest.fixture
def mock_rich_console() -> MagicMock:
    """Create a mock for rich.console.Console."""
    return MagicMock(spec=Console)


class TestPrintMethods:
    """Test cases for print methods."""

    def test_print_success_without_title(self, console: RichConsole) -> None:
        """Test print_success without title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_success("Operation completed")

        result = output.getvalue()
        assert "Operation completed" in result

    def test_print_success_with_title(self, console: RichConsole) -> None:
        """Test print_success with title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_success("All tasks done", title="Success")

        result = output.getvalue()
        assert "All tasks done" in result
        assert "Success" in result

    def test_print_error_without_title(self, console: RichConsole) -> None:
        """Test print_error without title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_error("Something went wrong")

        result = output.getvalue()
        assert "Something went wrong" in result

    def test_print_error_with_title(self, console: RichConsole) -> None:
        """Test print_error with title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_error("Failed to connect", title="Error")

        result = output.getvalue()
        assert "Failed to connect" in result
        assert "Error" in result

    def test_print_warning_without_title(self, console: RichConsole) -> None:
        """Test print_warning without title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_warning("This might be an issue")

        result = output.getvalue()
        assert "This might be an issue" in result

    def test_print_warning_with_title(self, console: RichConsole) -> None:
        """Test print_warning with title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_warning("Low disk space", title="Warning")

        result = output.getvalue()
        assert "Low disk space" in result
        assert "Warning" in result

    def test_print_info_without_title(self, console: RichConsole) -> None:
        """Test print_info without title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_info("System is ready")

        result = output.getvalue()
        assert "System is ready" in result

    def test_print_info_with_title(self, console: RichConsole) -> None:
        """Test print_info with title."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_info("Version 1.0.0", title="Information")

        result = output.getvalue()
        assert "Version 1.0.0" in result
        assert "Information" in result

    def test_print_header_without_subtitle(self, console: RichConsole) -> None:
        """Test print_header without subtitle."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_header("Welcome")

        result = output.getvalue()
        assert "Welcome" in result

    def test_print_header_with_subtitle(self, console: RichConsole) -> None:
        """Test print_header with subtitle."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_header("Welcome", subtitle="Version 2.0")

        result = output.getvalue()
        assert "Welcome" in result
        assert "Version 2.0" in result

    def test_print_table_row(self, console: RichConsole) -> None:
        """Test print_table_row."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_table_row("Username", "admin")

        result = output.getvalue()
        assert "Username" in result
        assert "admin" in result

    def test_print_separator(self, console: RichConsole) -> None:
        """Test print_separator."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_separator()

        result = output.getvalue()
        assert "─" in result

    def test_print_plain_without_style(self, console: RichConsole) -> None:
        """Test print_plain without style."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_plain("Plain message")

        result = output.getvalue()
        assert "Plain message" in result

    def test_print_plain_with_style(self, console: RichConsole) -> None:
        """Test print_plain with style."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_plain("Styled message", style="bold red")

        result = output.getvalue()
        assert "Styled message" in result

    def test_print_plain_can_disable_markup_and_highlight(
        self, console: RichConsole, mock_rich_console: MagicMock
    ) -> None:
        """Test print_plain can preserve output without Rich formatting."""
        console.console = mock_rich_console

        console.print_plain("generation:token", markup=False, highlight=False)

        mock_rich_console.print.assert_called_once_with(
            "generation:token", style=None, end="\n", markup=False, highlight=False
        )

    def test_print_plain_respects_custom_end(self, console: RichConsole) -> None:
        """Test print_plain supports suppressing the trailing newline."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        console.print_plain("hello", end="")
        console.print_plain("world", end="")

        result = output.getvalue()
        assert "hello" in result
        assert "world" in result
        assert "\n" not in result


class TestInteractiveMethods:
    """Test cases for interactive input methods."""

    @patch("filomesa.infrastructure.console.Confirm.ask")
    def test_confirm_action_default_false(self, mock_confirm: MagicMock, console: RichConsole) -> None:
        """Test confirm_action with default False."""
        mock_confirm.return_value = False

        result = console.confirm_action("Are you sure?", default=False)

        assert result is False
        mock_confirm.assert_called_once_with("Are you sure?", default=False, console=console.console)

    @patch("filomesa.infrastructure.console.Confirm.ask")
    def test_confirm_action_default_true(self, mock_confirm: MagicMock, console: RichConsole) -> None:
        """Test confirm_action with default True."""
        mock_confirm.return_value = True

        result = console.confirm_action("Continue?", default=True)

        assert result is True
        mock_confirm.assert_called_once_with("Continue?", default=True, console=console.console)

    @patch("filomesa.infrastructure.console.Prompt.ask")
    def test_get_input_normal(self, mock_prompt: MagicMock, console: RichConsole) -> None:
        """Test get_input for normal text."""
        mock_prompt.return_value = "test_user"

        result = console.get_input("Enter username")

        assert result == "test_user"
        mock_prompt.assert_called_once_with("Enter username", password=False, default=None, console=console.console)

    @patch("filomesa.infrastructure.console.Prompt.ask")
    def test_get_input_password(self, mock_prompt: MagicMock, console: RichConsole) -> None:
        """Test get_input for password."""
        mock_prompt.return_value = "secret123"

        result = console.get_input("Enter password", password=True)

        assert result == "secret123"
        mock_prompt.assert_called_once_with("Enter password", password=True, default=None, console=console.console)

    @patch("filomesa.infrastructure.console.Prompt.ask")
    def test_get_input_with_default(self, mock_prompt: MagicMock, console: RichConsole) -> None:
        """Test get_input with default value."""
        mock_prompt.return_value = "default_value"

        result = console.get_input("Enter name", default="default_value")

        assert result == "default_value"
        mock_prompt.assert_called_once_with(
            "Enter name", password=False, default="default_value", console=console.console
        )

    @patch("filomesa.infrastructure.console.Prompt.ask")
    def test_get_input_returns_empty_string_on_none(self, mock_prompt: MagicMock, console: RichConsole) -> None:
        """Test get_input returns empty string when prompt returns None."""
        mock_prompt.return_value = None

        result = console.get_input("Enter optional value")

        assert result == ""


class TestContextManagers:
    """Test cases for context manager methods."""

    def test_status_context_manager(self, console: RichConsole) -> None:
        """Test status context manager."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        with console.status("Processing...") as status:
            assert isinstance(status, Status)

    def test_status_context_manager_with_custom_spinner(self, console: RichConsole) -> None:
        """Test status context manager with custom spinner."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        with console.status("Loading...", spinner="arc") as status:
            assert isinstance(status, Status)

    def test_progress_context_manager(self, console: RichConsole) -> None:
        """Test progress context manager."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        with console.progress() as progress:
            assert isinstance(progress, Progress)

    def test_create_progress_task(self, console: RichConsole) -> None:
        """Test create_progress_task."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        with console.progress() as progress:
            task_id = console.create_progress_task(progress, "Downloading...", total=100)
            assert task_id is not None

    def test_create_progress_task_without_total(self, console: RichConsole) -> None:
        """Test create_progress_task without total."""
        output = StringIO()
        console.console = Console(file=output, force_terminal=True)

        with console.progress() as progress:
            task_id = console.create_progress_task(progress, "Processing...")
            assert task_id is not None


class TestGlobalInstance:
    """Test cases for the global rich_console instance."""

    def test_global_instance_exists(self) -> None:
        """Test that global rich_console instance exists."""
        from filomesa.infrastructure.console import rich_console

        assert isinstance(rich_console, RichConsole)

    def test_global_instance_has_console(self) -> None:
        """Test that global instance has console attribute."""
        from filomesa.infrastructure.console import rich_console

        assert hasattr(rich_console, "console")
        assert isinstance(rich_console.console, Console)
