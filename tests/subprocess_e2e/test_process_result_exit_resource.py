"""Real-subprocess process result / exit / resource integration (real-subprocess-resource-exit).

`recovery.resource-exit`: the supervisor's closed process result (state / generation /
first fatal cause, the runtime recovery contract's "Mandatory recovery supervisor and
process result") must determine the entrypoint's process exit code, and resource-zero
(no live child process, no open file descriptors held by a reaped pid — the observation
points fallback-runtime-fatal-handoff's bounded cleanup already fixed in-process) must hold externally once
the process has exited, for each of:

- clean stop (SIGTERM while running -> exit 0)
- startup fatal (bad DB health check -> exit 1)
- runtime fatal (injected fatal after startup succeeds -> exit 1)

These are the only tests in the suite that launch the entrypoint as a real OS process
and observe it from outside; unit tests cover the supervisor/consumer contracts
themselves (public-start-stop-linearization/6b/6c) without crossing a process boundary.
"""

from __future__ import annotations

import signal
from pathlib import Path

import pytest

from tests.subprocess_e2e.server_process import (
    ServerSubprocess,
    count_open_file_descriptors,
    find_free_tcp_port,
    launch_server_subprocess,
    live_descendant_pids,
    pid_exists,
)

pytestmark = pytest.mark.integration


def _assert_resource_zero_after_exit(server: ServerSubprocess) -> None:
    """External resource-zero: the pid is gone and holds no file descriptors, and it
    left behind no live descendant processes (even reparented/orphaned ones — see
    live_descendant_pids)."""
    assert not pid_exists(server.pid), f"pid {server.pid} is still alive after exit; log:\n{server.read_log()}"
    assert count_open_file_descriptors(server.pid) == 0
    assert live_descendant_pids(server.pid) == []


def test_clean_stop_exits_zero_with_resource_zero(test_db_url: str, server_log_path: Path) -> None:
    port = find_free_tcp_port()
    server = launch_server_subprocess(database_url=test_db_url, port=port, log_path=server_log_path)
    try:
        server.wait_for_health_ok()
        server.send_signal(signal.SIGTERM)
        exit_code = server.wait_for_exit()
    finally:
        server.kill_if_alive()

    assert exit_code == 0, server.read_log()
    _assert_resource_zero_after_exit(server)


def test_clean_stop_via_sigint_exits_zero_with_resource_zero(test_db_url: str, server_log_path: Path) -> None:
    """SIGINT (Ctrl+C) is the other signal uvicorn treats as a graceful stop request."""
    port = find_free_tcp_port()
    server = launch_server_subprocess(database_url=test_db_url, port=port, log_path=server_log_path)
    try:
        server.wait_for_health_ok()
        server.send_signal(signal.SIGINT)
        exit_code = server.wait_for_exit()
    finally:
        server.kill_if_alive()

    assert exit_code == 0, server.read_log()
    _assert_resource_zero_after_exit(server)


def test_startup_fatal_exits_one_with_resource_zero(server_log_path: Path) -> None:
    """A DB health check failure at startup must fail closed: exit 1, resource 0.

    Points FILOMESA_DATABASE_URL at a database that does not exist so
    `database_provisioning_manager.check_database_health()` fails inside `_initialize_services`,
    which lifecycle.py turns into SupervisorEvent.STARTUP_FAILED -> bounded cleanup ->
    SHUTDOWN_COMPLETE -> FAILED_START (exit_code == 1). uvicorn itself exits the process
    once lifespan startup fails, without needing an external signal.
    """
    port = find_free_tcp_port()
    bad_database_url = "postgresql+asyncpg://filomesa:dev-only-postgres-password@db:5432/filomesa_real_subprocess_resource_exit_nonexistent"
    server = launch_server_subprocess(database_url=bad_database_url, port=port, log_path=server_log_path)
    try:
        exit_code = server.wait_for_exit(timeout=30)
    finally:
        server.kill_if_alive()

    assert exit_code == 1, server.read_log()
    _assert_resource_zero_after_exit(server)


def test_reload_startup_fatal_exits_one_with_resource_zero(server_log_path: Path) -> None:
    """The reload parent must propagate a worker startup failure instead of watching forever."""
    port = find_free_tcp_port()
    bad_database_url = "postgresql+asyncpg://filomesa:dev-only-postgres-password@db:5432/filomesa_reload_nonexistent"
    server = launch_server_subprocess(
        database_url=bad_database_url,
        port=port,
        log_path=server_log_path,
        reload=True,
    )
    try:
        exit_code = server.wait_for_exit(timeout=30)
    finally:
        server.kill_if_alive()

    assert exit_code == 1, server.read_log()
    _assert_resource_zero_after_exit(server)


def test_runtime_fatal_after_startup_exits_one_with_resource_zero(test_db_url: str, server_log_path: Path) -> None:
    """An injected runtime-resource fatal after a successful startup must fail closed.

    The fatal is injected in-process via FILOMESA_TEST_INJECT_RUNTIME_FATAL_AFTER_SECONDS
    (tests/subprocess_e2e is the only caller of this test-only hook); it drives the
    supervisor to FAILED_RUNTIME through the existing fallback-runtime-fatal-handoff bounded-cleanup path
    without external input. Runtime fatal alone does not make uvicorn's own serve loop
    exit (only a signal does — see uvicorn.server.Server.main_loop), so this scenario
    also sends SIGTERM, mirroring an operator noticing an unready/failed process
    externally and stopping it. `/health` returning 200 is only a liveness probe; it
    proves nothing about whether the injected fatal has reached FAILED_RUNTIME yet, so
    SIGTERM is only sent after observing the fatal consumer's own cleanup-complete log
    line (runtime-fatal-stop-race-fix) instead of racing the 200 response against the 0.2s injection
    delay. Per the supervisor state table, `stop` on an already-terminal FAILED_RUNTIME
    state is a no-op (`already-failed-runtime`), so exit_code stays fixed at 1
    regardless of that signal.
    """
    port = find_free_tcp_port()
    server = launch_server_subprocess(
        database_url=test_db_url,
        port=port,
        log_path=server_log_path,
        extra_env={"FILOMESA_TEST_INJECT_RUNTIME_FATAL_AFTER_SECONDS": "0.2"},
    )
    try:
        server.wait_for_health_ok()
        server.wait_for_log_line("Runtime fatal cleanup complete: state=failed-runtime")
        server.send_signal(signal.SIGTERM)
        exit_code = server.wait_for_exit()
    finally:
        server.kill_if_alive()

    assert exit_code == 1, server.read_log()
    _assert_resource_zero_after_exit(server)
    log = server.read_log()
    # Discriminate "genuinely reached the FAILED_RUNTIME terminal state before STOP" from
    # "exit code 1 by coincidence" (e.g. a broken fatal consumer that never starts bounded
    # cleanup would leave the supervisor stuck in a non-terminal state, which
    # _exit_ok_from_supervisor also reports as failure via its missing-terminal-state
    # branch). lifecycle.py's normal (non-fatal) shutdown branch is the only branch that
    # logs "Shutting down filomesa application"; on the fatal path STOP finds the
    # supervisor already terminal and only settles the existing cleanup task instead.
    assert "Shutting down filomesa application" not in log, log
