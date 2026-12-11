import logging
import os
import sys

from rich.console import Console
from rich.logging import RichHandler

from filomesa.domain.constants import SystemConfigDefaults


def _build_console() -> Console:
    """Use terminal width interactively and a stable width for redirected logs."""
    return Console(width=None if sys.stdout.isatty() else 200)


CONSOLE = _build_console()
_RICH_LOG_FORMAT = "%(name)s - %(message)s"
_STANDARD_LOG_RECORD_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message"}


class ExtraFieldsFormatter(logging.Formatter):
    """Render `extra=` structured fields inline instead of silently dropping them."""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        extra_fields = {key: value for key, value in record.__dict__.items() if key not in _STANDARD_LOG_RECORD_ATTRS}
        if not extra_fields:
            return base
        rendered_fields = " ".join(f"{key}={value!r}" for key, value in extra_fields.items())
        return f"{base} | {rendered_fields}"


def setup_logging(
    log_level: int | str = logging.INFO,
    log_format: str | None = None,
    *,
    force: bool = False,
) -> None:
    """Setup application logging configuration."""
    resolved_level = _resolve_log_level(log_level)

    if logging.root.handlers and not force:  # Already configured
        logging.root.setLevel(resolved_level)
        for handler in logging.root.handlers:
            handler.setLevel(resolved_level)
        _configure_framework_loggers(resolved_level)
        return
    if force:
        logging.root.handlers.clear()

    handler = RichHandler(console=CONSOLE, show_path=False)
    formatter = ExtraFieldsFormatter(
        fmt=_resolve_rich_log_format(log_format),
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logging.root.setLevel(resolved_level)
    logging.root.addHandler(handler)

    # Suppress httpx2 INFO/DEBUG logs (GET, POST requests)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpcore2").setLevel(logging.WARNING)
    _configure_framework_loggers(resolved_level)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance with the given name."""
    return logging.getLogger(name)


def _configure_framework_loggers(log_level: int) -> None:
    """Route framework logs through the application root handler."""
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(log_level)


def _resolve_rich_log_format(log_format: str | None) -> str:
    if not log_format or log_format == SystemConfigDefaults.LOGGING_FORMAT:
        return _RICH_LOG_FORMAT
    return log_format


def _resolve_log_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    normalized = level.strip().upper()
    if normalized.isdigit():
        return int(normalized)
    mapping = {
        "CRITICAL": logging.CRITICAL,
        "ERROR": logging.ERROR,
        "WARNING": logging.WARNING,
        "INFO": logging.INFO,
        "DEBUG": logging.DEBUG,
    }
    return mapping.get(normalized, logging.INFO)


def resolve_log_level_override(level: int | str) -> int | str:
    """Resolve log level using override env var when present."""
    override = os.getenv("FILOMESA_LOG_LEVEL_OVERRIDE")
    return override if override else level
