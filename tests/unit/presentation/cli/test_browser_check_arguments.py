"""Tests for browser-check startup argument validation."""

import argparse
from unittest.mock import MagicMock

import pytest

from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.presentation.cli.browser_check_arguments import resolve_fake_startup


def test_resolve_fake_startup_returns_none_when_arguments_are_absent() -> None:
    assert resolve_fake_startup(argparse.Namespace()) is None


def test_resolve_fake_startup_rejects_partial_arguments() -> None:
    console = MagicMock()

    result = resolve_fake_startup(
        argparse.Namespace(browser_check_fake_upstream_url="http://127.0.0.1:49999/v1"),
        console=console,
    )

    assert result is False
    console.print_error.assert_called_once_with(
        "--browser-check-fake-upstream-url and --browser-check-provider-id must be provided together",
        title="Local App Check Configuration Error",
    )


def test_resolve_fake_startup_returns_validated_handoff() -> None:
    result = resolve_fake_startup(
        argparse.Namespace(
            browser_check_fake_upstream_url="http://127.0.0.1:49999/v1/",
            browser_check_provider_id="browser-check-provider",
            reload=False,
        ),
        environ={"NODE_ENV": "development", "FILOMESA_BROWSER_CHECK_ALLOW": "1"},
    )

    assert isinstance(result, BrowserCheckFakeStartup)
    assert result.upstream_url == "http://127.0.0.1:49999/v1"


def test_resolve_fake_startup_reports_validation_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "filomesa.presentation.cli.browser_check_arguments.validate_fake_startup",
        MagicMock(side_effect=RuntimeError("unsafe fake startup")),
    )
    console = MagicMock()

    result = resolve_fake_startup(
        argparse.Namespace(
            browser_check_fake_upstream_url="http://127.0.0.1:49999/v1",
            browser_check_provider_id="browser-check-provider",
            reload=False,
        ),
        console=console,
    )

    assert result is False
    console.print_error.assert_called_once()
    assert console.print_error.call_args.kwargs["title"] == "Local App Check Configuration Error"
