"""Acceptance tests for startup failure CLI rendering."""

import argparse
import re
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest import MonkeyPatch

from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupFailureKind,
    StartupMessageKey,
    build_expected_startup_report,
    default_startup_actions,
)
from filomesa.presentation.cli.start_command import StartCommand
from tests.unit.infrastructure.server.startup_report_contract_fixture import (
    EXPECTED_MIGRATION_OUTPUT_MARKERS,
    EXPECTED_REPORTS,
    EXPECTED_UNEXPECTED_OUTPUT_MARKERS,
    UNSAFE_OUTPUT_SENTINELS,
)
from tests.unit.presentation.cli.start_command_helpers import make_settings

_MODULE = "filomesa.presentation.cli.start_command"
_ORIGINAL_RUNTIME_WRITE_PREFLIGHT = StartCommand._check_runtime_write_epoch_readiness


@pytest.fixture(autouse=True)
def stub_startup_dependencies(monkeypatch: MonkeyPatch) -> None:
    def _resolve_log_level(level: str) -> str:
        return level

    monkeypatch.setattr(f"{_MODULE}.setup_logging", MagicMock())
    monkeypatch.setattr(f"{_MODULE}.resolve_log_level_override", _resolve_log_level)
    monkeypatch.setattr(StartCommand, "_check_runtime_write_epoch_readiness", MagicMock(return_value=True))


def _fake_asyncio_run(settings: Any) -> Any:
    def _run(coroutine: Any) -> Any:
        closer = getattr(coroutine, "close", None)
        if callable(closer):
            closer()
        return settings

    return _run


def _base_args() -> argparse.Namespace:
    return argparse.Namespace(
        database_url="postgresql+asyncpg://filomesa:password@localhost:5432/filomesa",
        reload=False,
        dev_frontend_ports="",
        dev_hosts="",
        allow_insecure_cookies=True,
    )


def _failed_app() -> MagicMock:
    supervisor = MagicMock()
    supervisor.exit_code = 1
    app = MagicMock()
    app.state.runtime_supervisor_state = supervisor
    return app


def _report_namespace(kind: str) -> SimpleNamespace:
    case = next(item for item in EXPECTED_REPORTS if item.kind == kind)
    return SimpleNamespace(
        kind=case.kind,
        origin=case.origin,
        disposition=case.disposition,
        role=case.role,
        error_code=case.code,
        message_key=case.message_key,
        details=tuple(SimpleNamespace(key=key, value=value) for key, value in case.details),
        actions=tuple(SimpleNamespace(action=step.action, conditions=step.conditions) for step in case.actions),
        check_id=case.kind,
        diagnostic_id=case.diagnostic_token,
        exception_type=case.expected_exception_type,
    )


def _console_error_output(console: MagicMock) -> str:
    return " ".join(
        " ".join(str(value) for value in (*call.args, *call.kwargs.values()))
        for call in console.print_error.call_args_list
    )


def test_non_reload_mode_renders_primary_startup_report_once(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))
    monkeypatch.setattr("uvicorn.run", MagicMock())
    app = _failed_app()
    app.state.startup_report_transport_state = SimpleNamespace(
        primary=_report_namespace("database_migration"),
        secondary=(),
    )
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=app))
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = StartCommand().handle(_base_args())
    output = _console_error_output(mock_console)

    assert result is False
    assert mock_console.print_error.call_count == 1
    for marker in EXPECTED_MIGRATION_OUTPUT_MARKERS:
        assert marker in output
    for sentinel in UNSAFE_OUTPUT_SENTINELS:
        assert sentinel not in output


def test_unexpected_startup_exception_uses_safe_output_and_diagnostic_id(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    unsafe_message = " | ".join(UNSAFE_OUTPUT_SENTINELS)
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers",
        MagicMock(side_effect=RuntimeError(unsafe_message)),
    )
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args())
    output = _console_error_output(mock_console)

    assert result is False
    assert mock_console.print_error.call_count == 1
    for marker in EXPECTED_UNEXPECTED_OUTPUT_MARKERS:
        assert marker in output
    # regex: justified - asserts the rendered CLI output includes a UUID-shaped correlation id
    assert re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", output)
    for sentinel in UNSAFE_OUTPUT_SENTINELS:
        assert sentinel not in output


def test_bind_failure_does_not_render_raw_exception(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=object()))
    monkeypatch.setattr(
        "uvicorn.run",
        MagicMock(side_effect=OSError(f"Address already in use: {UNSAFE_OUTPUT_SENTINELS[0]}")),
    )
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args())
    output = _console_error_output(mock_console)

    assert result is False
    assert "bind" in output.lower()
    assert UNSAFE_OUTPUT_SENTINELS[0] not in output


def test_runtime_write_preflight_caller_renders_the_safe_report(monkeypatch: MonkeyPatch) -> None:
    report = build_expected_startup_report(
        kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
        error_code=next(item for item in EXPECTED_REPORTS if item.kind == "runtime_write_epoch").code,
        message_key=StartupMessageKey.RUNTIME_WRITE_EPOCH,
        check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
        actions=default_startup_actions(StartupFailureKind.RUNTIME_WRITE_EPOCH),
    )
    print_report = MagicMock()
    monkeypatch.setattr(StartCommand, "_check_runtime_write_epoch_readiness", _ORIGINAL_RUNTIME_WRITE_PREFLIGHT)
    monkeypatch.setattr(
        "filomesa.presentation.cli.runtime_write_preflight.check_runtime_write_epoch_readiness",
        MagicMock(return_value=report),
    )
    monkeypatch.setattr(f"{_MODULE}.print_startup_report", print_report)
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    result = StartCommand()._check_runtime_write_epoch_readiness(make_settings())

    assert result is False
    print_report.assert_called_once()
    assert print_report.call_args.args[1] is report
    assert print_report.call_args.kwargs == {"title": "Runtime Write Epoch Not Ready"}
