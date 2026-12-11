"""Validation of the server's private browser-check startup arguments."""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping

from filomesa.infrastructure.console import RichConsole, rich_console
from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup, validate_fake_startup
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    report_from_exception,
)
from filomesa.presentation.cli.startup_failure_output import (
    print_startup_report,
    safe_startup_detail,
)


def resolve_fake_startup(
    args: argparse.Namespace,
    *,
    console: RichConsole = rich_console,
    environ: Mapping[str, str] = os.environ,
) -> BrowserCheckFakeStartup | None | bool:
    """Return the validated fake handoff, or False after reporting rejection."""
    upstream_url = getattr(args, "browser_check_fake_upstream_url", "")
    provider_id = getattr(args, "browser_check_provider_id", "")
    if not upstream_url and not provider_id:
        return None
    if not isinstance(upstream_url, str) or not isinstance(provider_id, str) or not upstream_url or not provider_id:
        console.print_error(
            "--browser-check-fake-upstream-url and --browser-check-provider-id must be provided together",
            title="Local App Check Configuration Error",
        )
        return False
    try:
        return validate_fake_startup(
            upstream_url,
            provider_id,
            reload_enabled=bool(getattr(args, "reload", False)),
            environ=environ,
        )
    except Exception as error:
        report = report_from_exception(
            error,
            kind=StartupFailureKind.CONFIGURATION,
            check_id=StartupCheckId.CONFIGURATION,
            details=(safe_startup_detail(StartupDetailKey.SERVICE, "browser_check_fake_upstream"),),
        )
        print_startup_report(console, report, title="Local App Check Configuration Error")
        return False
