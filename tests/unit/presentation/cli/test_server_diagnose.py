"""Behavioral tests for the read-only server diagnosis command."""

import argparse
import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.infrastructure.server.startup_report import StartupDisposition
from filomesa.presentation.cli.server_diagnose import DiagnoseCommand


def _args() -> argparse.Namespace:
    return argparse.Namespace(database_url="postgresql://runtime")


def _probe_fixture() -> tuple[MagicMock, MagicMock]:
    probe = MagicMock()
    probe.close = AsyncMock()
    constructor = MagicMock(return_value=probe)
    return constructor, probe


def test_diagnose_returns_success_and_closes_probe_when_no_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    constructor, probe = _probe_fixture()
    console = MagicMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "ReadOnlyStartupProbes",
        constructor,
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "collect_startup_diagnostics",
        AsyncMock(return_value=()),
    )
    monkeypatch.setattr("filomesa.presentation.cli.server_diagnose.rich_console", console)

    result = DiagnoseCommand().handle(_args())

    assert result is True
    constructor.assert_called_once()
    probe.close.assert_awaited_once()
    console.print_header.assert_called_once_with("Backend Diagnosis", "Read-only startup prerequisite checks")
    assert console.print_error.call_count == 0
    assert console.print_info.call_count == 2


def test_diagnose_renders_fatal_and_degraded_reports_and_returns_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    constructor, probe = _probe_fixture()
    fatal = SimpleNamespace(disposition=StartupDisposition.FATAL)
    degraded = SimpleNamespace(disposition=StartupDisposition.DEGRADED)
    console = MagicMock()
    render = MagicMock(side_effect=["fatal output", "degraded output"])
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "ReadOnlyStartupProbes",
        constructor,
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "collect_startup_diagnostics",
        AsyncMock(return_value=(fatal, degraded)),
    )
    monkeypatch.setattr("filomesa.presentation.cli.server_diagnose.render_startup_report", render)
    monkeypatch.setattr("filomesa.presentation.cli.server_diagnose.rich_console", console)

    result = DiagnoseCommand().handle(_args())

    assert result is False
    probe.close.assert_awaited_once()
    assert console.print_error.call_args_list[0].kwargs["title"] == "Backend Not Ready"
    assert console.print_error.call_args_list[1].kwargs["title"] == "Backend Degraded"
    assert [call.args[0] for call in console.print_error.call_args_list] == [
        "fatal output",
        "degraded output",
    ]
    assert render.call_args_list[0].args == (fatal,)
    assert render.call_args_list[1].args == (degraded,)


def test_diagnose_returns_failure_with_safe_message_when_collection_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    constructor, probe = _probe_fixture()
    console = MagicMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "ReadOnlyStartupProbes",
        constructor,
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.server.startup_diagnostics"),
        "collect_startup_diagnostics",
        AsyncMock(side_effect=RuntimeError("database password must not be rendered")),
    )
    monkeypatch.setattr("filomesa.presentation.cli.server_diagnose.rich_console", console)

    result = DiagnoseCommand().handle(_args())

    assert result is False
    probe.close.assert_awaited_once()
    console.print_error.assert_called_once_with(
        "Backend diagnosis could not complete. Inspect the diagnostic logs and verify the runtime database.",
        title="Backend Diagnosis Error",
    )
    assert "database password" not in str(console.print_error.call_args)
