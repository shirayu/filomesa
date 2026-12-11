"""Tests for the logging infrastructure."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import MagicMock, Mock, patch

from rich.console import Console
from rich.logging import RichHandler

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.infrastructure.logging import (
    CONSOLE,
    ExtraFieldsFormatter,
    _build_console,
    _resolve_log_level,
    _resolve_rich_log_format,
    get_logger,
    setup_logging,
)


class TestSetupLogging:
    """Test cases for setup_logging function."""

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_default_level(self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock) -> None:
        """Test setup_logging with default INFO level."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging()

        mock_rich_handler_class.assert_called_once_with(console=CONSOLE, show_path=False)
        assert logging.root.level == logging.INFO
        mock_handler.setFormatter.assert_called_once()

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_custom_level(self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock) -> None:
        """Test setup_logging with custom DEBUG level."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging(log_level=logging.DEBUG)

        assert logging.root.level == logging.DEBUG

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_warning_level(self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock) -> None:
        """Test setup_logging with WARNING level."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging(log_level=logging.WARNING)

        assert logging.root.level == logging.WARNING

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_sets_formatter(self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock) -> None:
        """Test that setup_logging configures formatter."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging()

        # Verify setFormatter was called
        assert mock_handler.setFormatter.called
        formatter = mock_handler.setFormatter.call_args[0][0]
        assert formatter._fmt == "%(name)s - %(message)s"
        assert formatter.datefmt == "%Y-%m-%d %H:%M:%S"

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_suppresses_httpx2_logs(
        self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock
    ) -> None:
        """Test that setup_logging suppresses httpx2 logs."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging()

        httpx_logger = logging.getLogger("httpx2")
        httpcore_logger = logging.getLogger("httpcore2")

        assert httpx_logger.level == logging.WARNING
        assert httpcore_logger.level == logging.WARNING

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_routes_uvicorn_logs_to_root(
        self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock
    ) -> None:
        """Test that uvicorn logs propagate to the shared root handler."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler
        uvicorn_logger = logging.getLogger("uvicorn")
        uvicorn_logger.addHandler(Mock())
        uvicorn_logger.propagate = False

        setup_logging(log_level=logging.DEBUG)

        assert uvicorn_logger.handlers == []
        assert uvicorn_logger.propagate is True
        assert uvicorn_logger.level == logging.DEBUG

    def test_setup_logging_only_runs_once(self) -> None:
        """Test that setup_logging doesn't reconfigure if already setup."""
        # Setup logging with a handler already present
        existing_handler = Mock(spec=RichHandler)
        with patch("logging.root.handlers", [existing_handler]):
            with patch("filomesa.infrastructure.logging.RichHandler") as mock_rich_handler:
                setup_logging(log_level=logging.DEBUG)

                # RichHandler should not be instantiated
                mock_rich_handler.assert_not_called()

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_uses_rich_handler(
        self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock
    ) -> None:
        """Test that setup_logging uses RichHandler."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging()

        mock_rich_handler_class.assert_called_once_with(console=CONSOLE, show_path=False)

    @patch("filomesa.infrastructure.logging.RichHandler")
    @patch("logging.root.handlers", new_callable=list)
    def test_setup_logging_handler_has_console(
        self, mock_handlers: list[Any], mock_rich_handler_class: MagicMock
    ) -> None:
        """Test that RichHandler is configured with CONSOLE."""
        del mock_handlers  # side-effect fixture: patches logging.root.handlers to an empty list
        mock_handler = Mock()
        mock_rich_handler_class.return_value = mock_handler

        setup_logging()

        # Verify RichHandler was called with CONSOLE
        mock_rich_handler_class.assert_called_once_with(console=CONSOLE, show_path=False)

    def test_resolve_rich_log_format_simplifies_default_format(self) -> None:
        """Default database format should not duplicate Rich time and level columns."""
        assert _resolve_rich_log_format(SystemConfigDefaults.LOGGING_FORMAT) == "%(name)s - %(message)s"

    def test_resolve_rich_log_format_preserves_custom_format(self) -> None:
        """Custom logging formats remain operator-controlled."""
        assert _resolve_rich_log_format("%(levelname)s:%(message)s") == "%(levelname)s:%(message)s"


class TestExtraFieldsFormatter:
    """Regression coverage for surfacing `extra=` payloads that plain Formatter drops."""

    def test_format_appends_extra_fields(self) -> None:
        """Structured fields passed via `extra=` must appear in the rendered line."""
        formatter = ExtraFieldsFormatter(fmt="%(name)s - %(message)s")
        record = logging.LogRecord(
            name="test.module",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Error in stream chat",
            args=(),
            exc_info=None,
        )
        record.error_code = "OPENAI_TIMEOUT"
        record.context = {"phase": "first-token"}

        rendered = formatter.format(record)

        assert "Error in stream chat" in rendered
        assert "error_code='OPENAI_TIMEOUT'" in rendered
        assert "context={'phase': 'first-token'}" in rendered

    def test_format_without_extra_fields_is_unchanged(self) -> None:
        """Records without `extra=` fields must render exactly like the base Formatter."""
        formatter = ExtraFieldsFormatter(fmt="%(name)s - %(message)s")
        record = logging.LogRecord(
            name="test.module",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Plain message",
            args=(),
            exc_info=None,
        )

        assert formatter.format(record) == "test.module - Plain message"

    def test_format_includes_exception_traceback(self) -> None:
        """`exc_info` must still render the original exception's traceback."""
        formatter = ExtraFieldsFormatter(fmt="%(name)s - %(message)s")
        try:
            raise ValueError("upstream boom")
        except ValueError:
            import sys

            record = logging.LogRecord(
                name="test.module",
                level=logging.ERROR,
                pathname=__file__,
                lineno=1,
                msg="Error in stream chat",
                args=(),
                exc_info=sys.exc_info(),
            )

        rendered = formatter.format(record)

        assert "ValueError: upstream boom" in rendered

    def test_setup_logging_uses_extra_fields_formatter(self) -> None:
        """`setup_logging` must install the extra-fields-aware formatter, not a plain one."""
        with (
            patch("filomesa.infrastructure.logging.RichHandler") as mock_rich_handler_class,
            patch("logging.root.handlers", new_callable=list),
        ):
            mock_handler = Mock()
            mock_rich_handler_class.return_value = mock_handler

            setup_logging()

            formatter = mock_handler.setFormatter.call_args[0][0]
            assert isinstance(formatter, ExtraFieldsFormatter)


class TestGetLogger:
    """Test cases for get_logger function."""

    def test_get_logger_returns_logger(self) -> None:
        """Test that get_logger returns a Logger instance."""
        logger = get_logger("test.module")

        assert isinstance(logger, logging.Logger)
        assert logger.name == "test.module"

    def test_get_logger_different_names(self) -> None:
        """Test that different names return different loggers."""
        logger1 = get_logger("module.one")
        logger2 = get_logger("module.two")

        assert logger1 is not logger2
        assert logger1.name == "module.one"
        assert logger2.name == "module.two"

    def test_get_logger_same_name_returns_same_instance(self) -> None:
        """Test that same name returns the same logger instance."""
        logger1 = get_logger("same.module")
        logger2 = get_logger("same.module")

        assert logger1 is logger2

    def test_get_logger_with_package_name(self) -> None:
        """Test get_logger with package-style name."""
        logger = get_logger("filomesa.domain.services")

        assert logger.name == "filomesa.domain.services"


class TestResolveLogLevel:
    """Tests for _resolve_log_level helper."""

    def test_resolve_log_level_numeric_string(self) -> None:
        """Numeric string should be parsed into integer log level."""
        assert _resolve_log_level("15") == 15


class TestLoggingIntegration:
    """Integration tests for logging setup."""

    def test_logger_uses_propagation(self) -> None:
        """Test that loggers propagate to root logger by default."""
        logger = get_logger("integration.test")

        # Logger should propagate to root
        assert logger.propagate is True

    def test_console_is_shared(self) -> None:
        """Test that CONSOLE is a shared instance."""
        assert isinstance(CONSOLE, Console)

    @patch("filomesa.infrastructure.logging.Console")
    @patch("filomesa.infrastructure.logging.sys.stdout.isatty", return_value=True)
    def test_console_uses_terminal_width_in_interactive_mode(
        self, _mock_isatty: MagicMock, mock_console: MagicMock
    ) -> None:
        """Interactive logs should let Rich resolve the terminal width."""
        _build_console()

        mock_console.assert_called_once_with(width=None)

    @patch("filomesa.infrastructure.logging.Console")
    @patch("filomesa.infrastructure.logging.sys.stdout.isatty", return_value=False)
    def test_console_uses_stable_width_for_redirected_logs(
        self, _mock_isatty: MagicMock, mock_console: MagicMock
    ) -> None:
        """Redirected logs should keep sentinel messages on one line."""
        _build_console()

        mock_console.assert_called_once_with(width=200)

    def test_console_is_singleton(self) -> None:
        """Test that CONSOLE is the same instance across imports."""
        from filomesa.infrastructure.logging import CONSOLE as CONSOLE2

        assert CONSOLE is CONSOLE2
