"""Tests for fail-closed Uvicorn reload supervision."""

from __future__ import annotations

from pathlib import Path
from socket import socket
from threading import Event
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from uvicorn.config import STARTUP_FAILURE, Config

from filomesa.infrastructure.server import reload_supervisor


class _FakeProcess:
    """Same-shape stand-in for uvicorn's multiprocessing-backed `Process`."""

    def __init__(self, *, ready: bool, exitcode: int | None = None) -> None:
        self.ready = ready
        self.exitcode = exitcode
        self.started = False
        self.killed = False
        self.terminated = False
        self.joined = False

    def start(self) -> None:
        self.started = True

    def wait_until_ready(self, timeout: int, should_exit: Event) -> bool:
        del timeout, should_exit
        return self.ready

    def is_alive(self, timeout: int) -> bool:
        del timeout
        return self.ready

    def kill(self) -> None:
        self.killed = True
        self.exitcode = STARTUP_FAILURE

    def terminate(self) -> None:
        self.terminated = True

    def join(self) -> None:
        self.joined = True


def _target(sockets: list[socket] | None) -> None:
    del sockets


def _config() -> Config:
    config = Config("example:app")
    config.timeout_worker_healthcheck = 1
    return config


def _patch_base_reload_init(monkeypatch: pytest.MonkeyPatch) -> None:
    def _init(self: Any, config: Any, target: Any, sockets: Any) -> None:
        self.config = config
        self.target = target
        self.sockets = sockets
        self.should_exit = Event()
        self.reloader_name = "test-reloader"

    monkeypatch.setattr(reload_supervisor.ChangeReload, "__init__", _init)


def test_startup_failure_sets_nonzero_reload_result(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=False, exitcode=STARTUP_FAILURE)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])

    supervisor.startup()

    assert supervisor.exit_code == 1
    assert supervisor.should_exit.is_set()
    assert process.started
    assert process.joined
    supervisor.shutdown()


def test_ready_worker_allows_clean_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=True)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])

    supervisor.startup()
    supervisor.shutdown()

    assert supervisor.exit_code == 0
    assert process.terminated
    assert process.joined


def test_startup_returns_early_when_already_signaled_to_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=True)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.should_exit.set()

    supervisor.startup()

    # Early return happens right after the process starts and reports ready;
    # _mark_failed must not run because should_exit was already set.
    assert supervisor.exit_code == 0
    assert process.started


def test_startup_kills_but_skips_mark_failed_when_worker_fails_after_exit_was_already_signaled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=False, exitcode=None)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.should_exit.set()

    with patch.object(supervisor, "_mark_failed") as mark_failed:
        supervisor.startup()

    mark_failed.assert_not_called()
    assert process.killed


def test_restart_replaces_a_missing_process_without_terminating_anything(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    new_process = _FakeProcess(ready=True)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=new_process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.process = None

    supervisor.restart()

    assert supervisor.process is new_process
    assert not new_process.terminated


def test_restart_replaces_the_process_when_the_replacement_becomes_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    old_process = _FakeProcess(ready=True)
    new_process = _FakeProcess(ready=True)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(side_effect=[old_process, new_process]))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.startup()

    supervisor.restart()

    assert supervisor.process is new_process
    assert old_process.terminated
    assert old_process.joined
    assert not supervisor.should_exit.is_set()


def test_restart_marks_failed_and_kills_the_replacement_when_it_never_becomes_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_base_reload_init(monkeypatch)
    old_process = _FakeProcess(ready=True)
    new_process = _FakeProcess(ready=False)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(side_effect=[old_process, new_process]))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.startup()

    supervisor.restart()

    assert supervisor.exit_code == 1
    assert supervisor.should_exit.is_set()
    assert new_process.killed
    # The old process must be left running; restart bails out before touching it.
    assert not old_process.terminated
    assert supervisor.process is old_process


def test_restart_skips_mark_failed_when_already_signaled_to_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    old_process = _FakeProcess(ready=True)
    new_process = _FakeProcess(ready=False)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(side_effect=[old_process, new_process]))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.startup()
    supervisor.should_exit.set()
    supervisor.exit_code = 0

    supervisor.restart()

    # _mark_failed must be skipped once should_exit is already set, so exit_code stays 0.
    assert supervisor.exit_code == 0
    assert new_process.killed


def test_next_defers_to_base_reloader_when_exit_already_signaled(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.should_exit.set()
    monkeypatch.setattr(reload_supervisor.ChangeReload, "__next__", MagicMock(return_value=["watched"]))

    result = supervisor.__next__()

    assert result == ["watched"]


def test_next_defers_to_base_reloader_when_no_process_is_tracked(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.process = None
    monkeypatch.setattr(reload_supervisor.ChangeReload, "__next__", MagicMock(return_value=["watched"]))

    result = supervisor.__next__()

    assert result == ["watched"]
    assert not supervisor.should_exit.is_set()


def test_next_defers_to_base_reloader_when_process_is_still_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=True)
    monkeypatch.setattr(reload_supervisor, "Process", MagicMock(return_value=process))
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.startup()
    monkeypatch.setattr(reload_supervisor.ChangeReload, "__next__", MagicMock(return_value=["watched"]))

    result = supervisor.__next__()

    assert result == ["watched"]
    assert not supervisor.should_exit.is_set()


def test_next_marks_failed_and_stops_when_the_tracked_process_died(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=False, exitcode=STARTUP_FAILURE)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.process = process  # pyright: ignore[reportAttributeAccessIssue] - _FakeProcess mirrors Process's runtime shape
    monkeypatch.setattr(reload_supervisor.ChangeReload, "__next__", MagicMock(return_value=None))

    result = supervisor.__next__()

    assert result is None
    assert supervisor.exit_code == 1
    assert supervisor.should_exit.is_set()


def test_mark_failed_logs_startup_failure_exitcode_distinctly(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])

    with patch.object(reload_supervisor.logger, "error") as error_log:
        supervisor._mark_failed(STARTUP_FAILURE)

    assert supervisor.exit_code == 1
    assert error_log.call_count == 1
    assert "failed during startup" in error_log.call_args.args[0]
    rendered_call = str(error_log.call_args)
    assert "database migration" not in rendered_call.lower()
    assert "task db:" not in rendered_call.lower()


def test_mark_failed_logs_non_startup_exitcode_as_a_generic_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])

    with patch.object(reload_supervisor.logger, "error") as error_log:
        supervisor._mark_failed(1)

    assert supervisor.exit_code == 1
    assert error_log.call_count == 1
    assert "exited before becoming ready" in error_log.call_args.args[0]


def test_kill_process_only_joins_when_the_process_already_exited() -> None:
    process = _FakeProcess(ready=False, exitcode=0)

    reload_supervisor.StartupAwareReload._kill_process(
        process  # pyright: ignore[reportArgumentType] - _FakeProcess mirrors Process's runtime shape
    )

    assert not process.killed
    assert process.joined


def test_shutdown_only_joins_a_process_that_already_exited(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=True, exitcode=0)
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.process = process  # pyright: ignore[reportAttributeAccessIssue] - _FakeProcess mirrors Process's runtime shape

    supervisor.shutdown()

    assert not process.terminated
    assert process.joined


def test_shutdown_terminates_a_still_running_process(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    process = _FakeProcess(ready=True)
    process.exitcode = None
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])
    supervisor.process = process  # pyright: ignore[reportAttributeAccessIssue] - _FakeProcess mirrors Process's runtime shape

    supervisor.shutdown()

    assert process.terminated
    assert process.joined


def test_run_waits_for_reload_exit_signal_after_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    events: list[str] = []

    class _StopAfterOneWatchCycle(reload_supervisor.StartupAwareReload):
        def __next__(self) -> list[Any] | None:
            events.append("watch")
            self.should_exit.set()
            raise StopIteration

    supervisor = _StopAfterOneWatchCycle(_config(), _target, [])
    monkeypatch.setattr(supervisor, "startup", lambda: events.append("startup"))
    monkeypatch.setattr(supervisor, "shutdown", lambda: events.append("shutdown"))

    supervisor.run()

    assert events == ["startup", "watch", "shutdown"]


def test_run_shuts_down_immediately_when_startup_itself_signals_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    events: list[str] = []
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [])

    def _startup_signals_exit() -> None:
        events.append("startup")
        supervisor.should_exit.set()

    monkeypatch.setattr(supervisor, "startup", _startup_signals_exit)
    monkeypatch.setattr(supervisor, "shutdown", lambda: events.append("shutdown"))
    monkeypatch.setattr(
        reload_supervisor.ChangeReload, "__next__", MagicMock(side_effect=AssertionError("must not watch"))
    )

    supervisor.run()

    assert events == ["startup", "shutdown"]


def test_run_continues_watching_when_a_cycle_reports_no_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    events: list[str] = []

    class _NoChangesThenStop(reload_supervisor.StartupAwareReload):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._calls = 0

        def __next__(self) -> list[Any] | None:
            self._calls += 1
            if self._calls == 1:
                return None
            self.should_exit.set()
            raise StopIteration

    supervisor = _NoChangesThenStop(_config(), _target, [])
    monkeypatch.setattr(supervisor, "startup", lambda: events.append("startup"))
    monkeypatch.setattr(supervisor, "shutdown", lambda: events.append("shutdown"))
    monkeypatch.setattr(supervisor, "restart", lambda: events.append("restart"))

    supervisor.run()

    assert events == ["startup", "shutdown"]


def test_shutdown_closes_every_tracked_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    sock1 = MagicMock()
    sock2 = MagicMock()
    supervisor = reload_supervisor.StartupAwareReload(_config(), _target, [sock1, sock2])
    supervisor.process = None

    supervisor.shutdown()

    sock1.close.assert_called_once()
    sock2.close.assert_called_once()


def test_run_restarts_when_a_watch_cycle_reports_changed_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_base_reload_init(monkeypatch)
    events: list[str] = []

    class _RestartThenStop(reload_supervisor.StartupAwareReload):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._calls = 0

        def __next__(self) -> list[Any] | None:
            self._calls += 1
            if self._calls == 1:
                return [Path("app.py")]
            self.should_exit.set()
            raise StopIteration

    supervisor = _RestartThenStop(_config(), _target, [])
    monkeypatch.setattr(supervisor, "startup", lambda: events.append("startup"))
    monkeypatch.setattr(supervisor, "shutdown", lambda: events.append("shutdown"))
    monkeypatch.setattr(supervisor, "restart", lambda: events.append("restart"))

    supervisor.run()

    assert events == ["startup", "restart", "shutdown"]


def test_run_reload_server_returns_false_when_bind_socket_reports_startup_failure() -> None:
    with (
        patch.object(reload_supervisor, "Config") as config_cls,
        patch.object(reload_supervisor, "Server") as server_cls,
        patch.object(reload_supervisor, "StartupAwareReload") as supervisor_cls,
    ):
        config = config_cls.return_value
        config.bind_socket.side_effect = SystemExit(STARTUP_FAILURE)

        result = reload_supervisor.run_reload_server(
            app_import="example:app", host="127.0.0.1", port=8000, log_level="info"
        )

    assert result is False
    server_cls.assert_called_once_with(config=config)
    supervisor_cls.assert_not_called()


def test_run_reload_server_reraises_a_non_startup_failure_system_exit() -> None:
    with (
        patch.object(reload_supervisor, "Config") as config_cls,
        patch.object(reload_supervisor, "Server"),
        patch.object(reload_supervisor, "StartupAwareReload") as supervisor_cls,
    ):
        config = config_cls.return_value
        config.bind_socket.side_effect = SystemExit(1)

        with pytest.raises(SystemExit) as exc_info:
            reload_supervisor.run_reload_server(app_import="example:app", host="127.0.0.1", port=8000, log_level="info")

    assert exc_info.value.code == 1
    supervisor_cls.assert_not_called()


@pytest.mark.parametrize("exit_code", [0, 1])
def test_run_reload_server_runs_the_supervisor_and_reports_its_exit_code(exit_code: int) -> None:
    with (
        patch.object(reload_supervisor, "Config") as config_cls,
        patch.object(reload_supervisor, "Server") as server_cls,
        patch.object(reload_supervisor, "StartupAwareReload") as supervisor_cls,
    ):
        config = config_cls.return_value
        sock = MagicMock()
        config.bind_socket.return_value = sock
        server = server_cls.return_value
        supervisor = supervisor_cls.return_value
        supervisor.exit_code = exit_code

        result = reload_supervisor.run_reload_server(
            app_import="example:app", host="127.0.0.1", port=8000, log_level="info"
        )

    assert result is (exit_code == 0)
    supervisor_cls.assert_called_once_with(config, target=server.run, sockets=[sock])
    supervisor.run.assert_called_once()
