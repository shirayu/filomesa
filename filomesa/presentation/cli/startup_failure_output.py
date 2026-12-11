"""Presentation helpers for safe startup failure output."""

from __future__ import annotations

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.infrastructure.console import RichConsole
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    StartupFailureReport,
    StartupMessageKey,
    StartupSafeDetail,
    build_expected_startup_report,
    build_unexpected_startup_report,
)
from filomesa.presentation.cli.startup_report_renderer import render_startup_report


def safe_startup_detail(key: StartupDetailKey, value: str) -> StartupSafeDetail:
    """Create a detail already constrained to the safe presentation vocabulary."""
    return StartupSafeDetail(key=key, value=value)


def print_startup_report(console: RichConsole, report: StartupFailureReport, *, title: str) -> None:
    """Render one safe report through the shared console."""
    console.print_error(render_startup_report(report), title=title)


def print_terminal_startup_report(console: RichConsole, app: object) -> None:
    """Render the primary report captured by the standard lifecycle."""
    state = getattr(app, "state", None)
    transport = getattr(state, "startup_report_transport_state", None) if state is not None else None
    report = getattr(transport, "primary", None) if transport is not None else None
    if report is None:
        report = build_unexpected_startup_report(
            RuntimeError("startup report transport missing"),
            kind=StartupFailureKind.INTERNAL,
            check_id=StartupCheckId.INTERNAL,
            details=(safe_startup_detail(StartupDetailKey.SERVICE, "startup_report_transport"),),
        )
    print_startup_report(console, report, title="Server Startup Error")


def print_bind_startup_report(console: RichConsole) -> None:
    """Render a bind failure without copying the operating-system exception text."""
    report = build_expected_startup_report(
        kind=StartupFailureKind.BIND,
        error_code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key=StartupMessageKey.BIND,
        check_id=StartupCheckId.BIND,
    )
    print_startup_report(console, report, title="Port Binding Error")


__all__ = ["print_bind_startup_report", "print_startup_report", "print_terminal_startup_report", "safe_startup_detail"]
