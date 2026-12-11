"""Tests for StartCommand.handle — uvicorn lifecycle and error handling."""

import argparse
import logging
import os
import signal
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest import MonkeyPatch

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.start_command import StartCommand
from tests.unit.presentation.cli.start_command_helpers import make_settings

_MODULE = "filomesa.presentation.cli.start_command"
_ORIGINAL_RUNTIME_WRITE_PREFLIGHT = StartCommand._check_runtime_write_epoch_readiness


@pytest.fixture(autouse=True)
def stub_logging(monkeypatch: MonkeyPatch) -> MagicMock:
    def _resolve_log_level_override(level: str) -> str:
        return f"resolved-{level}"

    setup_logging = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.setup_logging", setup_logging)
    monkeypatch.setattr(f"{_MODULE}.resolve_log_level_override", _resolve_log_level_override)
    monkeypatch.setattr(StartCommand, "_check_runtime_write_epoch_readiness", MagicMock(return_value=True))
    return setup_logging


def _fake_asyncio_run(settings: Any) -> Any:
    def _run(coroutine: Any) -> Any:
        closer = getattr(coroutine, "close", None)
        if callable(closer):
            closer()
        return settings

    return _run


def _base_args(**overrides: Any) -> argparse.Namespace:
    defaults = {
        "database_url": "postgresql+asyncpg://filomesa:password@localhost:5432/filomesa",
        "reload": False,
        "dev_frontend_ports": "",
        "dev_hosts": "",
        "allow_insecure_cookies": True,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


@pytest.mark.parametrize("dev_frontend_ports,dev_hosts", [("3000,3001", "localhost,example.com")])
def test_reload_mode_uses_factory(
    monkeypatch: MonkeyPatch,
    stub_logging: MagicMock,
    dev_frontend_ports: str,
    dev_hosts: str,
) -> None:
    settings = make_settings()
    monkeypatch.setenv("FILOMESA_DEV_FRONTEND_PORTS", "")
    monkeypatch.setenv("FILOMESA_DEV_HOSTS", "")
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))

    reload_server = MagicMock(return_value=True)
    monkeypatch.setattr(f"{_MODULE}.run_reload_server", reload_server)
    create_app = MagicMock()
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", create_app)
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    args = _base_args(reload=True, dev_frontend_ports=dev_frontend_ports, dev_hosts=dev_hosts)
    result = StartCommand().handle(args)

    assert result is True
    reload_server.assert_called_once_with(
        app_import="filomesa.presentation.server_factory:create_app_factory",
        host=settings.api.host,
        port=settings.api.port,
        log_level=settings.logging.level.lower(),
    )
    stub_logging.assert_called_once_with(
        log_level=f"resolved-{settings.logging.level}",
        log_format=settings.logging.format,
        force=True,
    )
    assert not create_app.called
    assert os.getenv("FILOMESA_DEV_FRONTEND_PORTS") == dev_frontend_ports
    assert os.getenv("FILOMESA_DEV_HOSTS") == dev_hosts


def test_reload_mode_worker_startup_failure_reports_failure(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))
    reload_server = MagicMock(return_value=False)
    monkeypatch.setattr(f"{_MODULE}.run_reload_server", reload_server)
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    result = StartCommand().handle(_base_args(reload=True))

    assert result is False
    reload_server.assert_called_once()


def test_browser_check_validation_failure_stops_startup(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(cmd, "_resolve_browser_check_fake_startup", MagicMock(return_value=False))
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())
    create_app = MagicMock()
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", create_app)

    assert cmd.handle(_base_args()) is False
    create_app.assert_not_called()


def test_browser_check_true_sentinel_stops_startup(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(cmd, "_resolve_browser_check_fake_startup", MagicMock(return_value=True))
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())
    create_app = MagicMock()
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", create_app)

    assert cmd.handle(_base_args()) is False
    create_app.assert_not_called()


def _app_with_supervisor_exit_code(exit_code: int | None) -> Any:
    """Build a minimal app stand-in exposing `state.runtime_supervisor_state.exit_code`.

    Mirrors the shape `_exit_ok_from_supervisor` reads: a real app's `lifespan` populates
    `app.state.runtime_supervisor_state` (a `RuntimeSupervisorState`) with the closed
    process result before `uvicorn.run()` returns; these tests only need the `exit_code`
    property that method actually consumes.
    """
    supervisor = MagicMock()
    supervisor.exit_code = exit_code
    app = MagicMock()
    app.state.runtime_supervisor_state = supervisor
    return app


def test_non_reload_mode_creates_app(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))

    uvicorn_run = MagicMock()
    monkeypatch.setattr("uvicorn.run", uvicorn_run)
    app_instance = _app_with_supervisor_exit_code(0)
    create_app = MagicMock(return_value=app_instance)
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", create_app)
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    args = _base_args()
    result = StartCommand().handle(args)

    assert result is True
    kw = create_app.call_args.kwargs
    assert kw["settings"] == settings
    assert kw["cors_settings"].dev_frontend_ports == []
    uvicorn_run.assert_called_once_with(
        app_instance,
        host=settings.api.host,
        port=settings.api.port,
        reload=False,
        log_level=settings.logging.level.lower(),
        log_config=None,
        access_log=True,
    )


def test_non_reload_mode_exit_code_one_reports_failure(monkeypatch: MonkeyPatch) -> None:
    """A closed supervisor result of `exit_code == 1` (startup/runtime fatal) is a failure."""
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))
    monkeypatch.setattr("uvicorn.run", MagicMock())
    app_instance = _app_with_supervisor_exit_code(1)
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=app_instance)
    )
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    result = StartCommand().handle(_base_args())

    assert result is False


def test_non_reload_mode_missing_supervisor_state_reports_failure(monkeypatch: MonkeyPatch) -> None:
    """If uvicorn returns without the supervisor ever closing, this is not silent success."""
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))
    monkeypatch.setattr("uvicorn.run", MagicMock())
    app_instance = object()
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=app_instance)
    )
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = StartCommand().handle(_base_args())

    assert result is False
    assert mock_console.print_error.call_args.kwargs["title"] == "Server Startup Error"


def test_handles_settings_load_failure(monkeypatch: MonkeyPatch) -> None:
    cmd = StartCommand()
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)
    monkeypatch.setattr(
        cmd,
        "_load_settings",
        MagicMock(side_effect=AppException(ServerErrorCode.CONFIGURATION_ERROR, "broken config")),
    )

    assert cmd.handle(_base_args()) is False
    mock_console.print_error.assert_called_once()


def test_settings_load_failure_logs_safe_traceback(monkeypatch: MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    cmd = StartCommand()
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())
    secret = "postgresql+asyncpg://user:secret-password@db/app"
    failure = RuntimeError(secret)
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(side_effect=failure))
    caplog.set_level(logging.ERROR, logger=_MODULE)

    assert cmd.handle(_base_args()) is False

    record = next(record for record in caplog.records if record.name == _MODULE)
    startup_traceback = getattr(record, "startup_traceback", None)
    assert isinstance(startup_traceback, str)
    assert record.message == "Backend startup failed"
    assert "filomesa/presentation/cli/start_command.py" in startup_traceback
    assert "handle" in startup_traceback
    assert secret not in startup_traceback
    assert "secret-password" not in caplog.text


def test_runtime_write_epoch_preflight_failure_skips_uvicorn(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(cmd, "_check_runtime_write_epoch_readiness", MagicMock(return_value=False))
    uvicorn_run = MagicMock()
    monkeypatch.setattr("uvicorn.run", uvicorn_run)
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    assert cmd.handle(_base_args(reload=True)) is False
    uvicorn_run.assert_not_called()


def test_settings_load_failure_uses_safe_report_for_nested_database_error(monkeypatch: MonkeyPatch) -> None:
    cmd = StartCommand()
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)
    cause = RuntimeError('password authentication failed for user "filomesa_runtime_app"')
    try:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "failed to load system configuration") from cause
    except AppException as failure:
        monkeypatch.setattr(cmd, "_load_settings", MagicMock(side_effect=failure))

    args = _base_args(
        database_url=(
            "postgresql+asyncpg://filomesa_runtime_app:runtime-secret-must-not-be-printed@localhost:5432/filomesa"
        )
    )

    assert cmd.handle(args) is False
    message = mock_console.print_error.call_args.args[0]
    assert "The backend configuration is not usable." in message
    assert 'password authentication failed for user "filomesa_runtime_app"' not in message
    assert "runtime-secret-must-not-be-printed" not in message


def test_reports_address_already_in_use(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=object()))
    monkeypatch.setattr("uvicorn.run", MagicMock(side_effect=OSError("Address already in use")))
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args())

    assert result is False
    assert "Backend startup failed" in mock_console.print_error.call_args.args[0]
    assert mock_console.print_error.call_args.kwargs["title"] == "Port Binding Error"


def test_reload_mode_reports_permission_denied(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    reload_server = MagicMock(side_effect=OSError("Permission denied"))
    monkeypatch.setattr(f"{_MODULE}.run_reload_server", reload_server)
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args(reload=True, dev_frontend_ports="4000", dev_hosts="localhost"))

    assert result is False
    reload_server.assert_called_once()
    assert "Backend startup failed" in mock_console.print_error.call_args.args[0]
    assert mock_console.print_error.call_args.kwargs["title"] == "Port Binding Error"


def test_handles_keyboard_interrupt(monkeypatch: MonkeyPatch) -> None:
    """A forced KeyboardInterrupt breaking out of uvicorn.run() is not a clean stop.

    uvicorn intercepts SIGINT/SIGTERM itself and returns normally after the lifespan
    shutdown branch closes the supervisor (covered by test_non_reload_mode_creates_app);
    KeyboardInterrupt reaching handle() means a forced second signal interrupted that
    graceful wait, so the supervisor never reliably reached a terminal state.
    """
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=object()))
    monkeypatch.setattr("uvicorn.run", MagicMock(side_effect=KeyboardInterrupt()))
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    assert cmd.handle(_base_args()) is False
    mock_console.print_info.assert_called_with("\nServer stopped by user (forced)")


def test_handles_unexpected_exception(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers",
        MagicMock(side_effect=RuntimeError("Unexpected server error")),
    )
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args())

    assert result is False
    assert "Backend startup failed" in mock_console.print_error.call_args.args[0]
    assert "Unexpected server error" not in mock_console.print_error.call_args.args[0]


def test_non_binding_os_error_caught_by_outer_handler(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=object()))
    monkeypatch.setattr("uvicorn.run", MagicMock(side_effect=OSError("Some other OS error")))
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)

    result = cmd.handle(_base_args())

    assert result is False
    assert "Backend startup failed" in mock_console.print_error.call_args.args[0]
    assert "Some other OS error" not in mock_console.print_error.call_args.args[0]


def test_reload_mode_does_not_set_env_vars_when_empty(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    cmd = StartCommand()
    monkeypatch.delenv("FILOMESA_DEV_FRONTEND_PORTS", raising=False)
    monkeypatch.delenv("FILOMESA_DEV_HOSTS", raising=False)
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(f"{_MODULE}.run_reload_server", MagicMock(return_value=True))
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    result = cmd.handle(_base_args(reload=True))

    assert result is True
    assert os.getenv("FILOMESA_DEV_FRONTEND_PORTS") is None
    assert os.getenv("FILOMESA_DEV_HOSTS") is None


def test_standard_mode_absorbs_a_signal_raised_during_uvicorn_run(monkeypatch: MonkeyPatch) -> None:
    """A real SIGTERM/SIGINT arriving while uvicorn.run() is executing must not kill this
    process before _exit_ok_from_supervisor gets to read the supervisor's closed result.

    uvicorn.Server.capture_signals() installs its own handler for the duration of
    Server.run(), then restores the *original* handler and re-raises the signal right
    before returning (see uvicorn/server.py). This test simulates that same sequence —
    a fake uvicorn.run() that raises the signal on itself, mid-call — and asserts the
    process is still alive afterward (the signal was absorbed, not left at its default
    disposition), which is what _suppress_uvicorn_signal_reraise exists to guarantee.
    """
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))

    def _raise_signal_mid_run(*args: Any, **kwargs: Any) -> None:
        signal.raise_signal(signal.SIGTERM)

    monkeypatch.setattr("uvicorn.run", _raise_signal_mid_run)
    app_instance = _app_with_supervisor_exit_code(0)
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=app_instance)
    )
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    result = StartCommand().handle(_base_args())

    assert result is True


def test_standard_mode_restores_previous_signal_handlers_after_uvicorn_run(monkeypatch: MonkeyPatch) -> None:
    """The absorbing handler installed for the duration of uvicorn.run() must not leak
    into the rest of the process afterward."""
    settings = make_settings()
    monkeypatch.setattr("asyncio.run", _fake_asyncio_run(settings))
    monkeypatch.setattr("uvicorn.run", MagicMock())
    app_instance = _app_with_supervisor_exit_code(0)
    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_app_with_routers", MagicMock(return_value=app_instance)
    )
    monkeypatch.setattr(f"{_MODULE}.rich_console", MagicMock())

    sentinel_handler = signal.getsignal(signal.SIGTERM)
    try:
        StartCommand().handle(_base_args())
        assert signal.getsignal(signal.SIGTERM) is sentinel_handler
    finally:
        signal.signal(signal.SIGTERM, sentinel_handler)


def test_settings_load_failure_catches_validation_errors_without_raw_output(monkeypatch: MonkeyPatch) -> None:
    from pydantic import ValidationError

    cmd = StartCommand()
    mock_console = MagicMock()
    monkeypatch.setattr(f"{_MODULE}.rich_console", mock_console)
    monkeypatch.setattr(
        cmd,
        "_load_settings",
        MagicMock(side_effect=ValidationError.from_exception_data("Settings", [])),
    )

    assert cmd.handle(_base_args()) is False
    output = str(mock_console.print_error.call_args)
    assert "ValidationError" in output
    assert "The backend configuration is not usable." in output


def test_runtime_write_epoch_readiness_delegates_to_preflight_module(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings()
    checker = MagicMock(return_value=None)
    monkeypatch.setattr(
        "filomesa.presentation.cli.runtime_write_preflight.check_runtime_write_epoch_readiness",
        checker,
    )

    assert _ORIGINAL_RUNTIME_WRITE_PREFLIGHT(StartCommand(), settings) is True
    checker.assert_called_once_with(settings)
