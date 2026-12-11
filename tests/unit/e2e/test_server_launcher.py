"""Regression tests for tests/e2e/server_launcher.py parent-death supervision.

Runs the real launcher as a subprocess against stand-in commands, never the real
application server: the pid file records the actual child pid (not the launcher's),
the child's exit code propagates, spawn failure exits non-zero without a pid file,
and TERM is forwarded to the child. The motivating contract — the server dies when
the launcher's parent disappears without running any cleanup — is proven with both
supervision mechanisms: the Linux parent-death signal and the parent-pid poll
backstop. Parent-death scenarios run in a dedicated session and sweep survivors in
finally blocks so a failing test cannot itself leak processes.

Also covers the runner lifecycle's independent-cleanup contract
(`tests/e2e/init_test_db.cleanup_e2e_run`).
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.e2e import init_test_db

REPO_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER_MODULE = "tests.e2e.server_launcher"
SLEEP_CHILD_PROGRAM = "import time\nwhile True:\n    time.sleep(0.1)\n"

# Runs as the launcher's parent: waits until the launcher recorded the server pid,
# then SIGKILLs itself — the hard parent-loss shape (no traps, no cleanup) that the
# task shell's traps cannot cover. argv: pid_file, log_file, repo_root,
# disable_pdeathsig flag, child program.
PARENT_DEATH_DRIVER = """
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

pid_file = Path(sys.argv[1])
log_file = Path(sys.argv[2])
repo_root = sys.argv[3]
disable_pdeathsig = sys.argv[4] == "1"
child_program = sys.argv[5]

env = dict(os.environ)
if disable_pdeathsig:
    env["E2E_LAUNCHER_DISABLE_PDEATHSIG"] = "1"

launcher = subprocess.Popen(
    [
        sys.executable, "-m", "tests.e2e.server_launcher",
        "--pid-file", str(pid_file), "--log-file", str(log_file),
        "--", sys.executable, "-c", child_program,
    ],
    cwd=repo_root,
    env=env,
)
deadline = time.monotonic() + 20
while not pid_file.exists():
    if launcher.poll() is not None or time.monotonic() > deadline:
        sys.exit("launcher did not record a server pid")
    time.sleep(0.05)

os.kill(os.getpid(), signal.SIGKILL)
"""


def _wait_for(predicate: Callable[[], bool], timeout: float, interval: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _reap(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.kill()
    with contextlib.suppress(Exception):
        process.wait(timeout=5)


def _kill_session(leader: subprocess.Popen[bytes]) -> None:
    """Sweep every process left in the scenario's dedicated session."""
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(leader.pid, signal.SIGKILL)
    _reap(leader)


def test_readiness_waits_for_owned_condition() -> None:
    runner_source = (REPO_ROOT / "tests/e2e/run_e2e.sh").read_text(encoding="utf-8")
    readiness_source = (REPO_ROOT / "tests/e2e/e2e_readiness.sh").read_text(encoding="utf-8")

    assert "unset FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE" in runner_source
    assert 'e2e_wait_for_server_readiness "http://localhost:$TEST_PORT/health"' in runner_source
    assert "e2e_wait_for_server_readiness()" in readiness_source
    assert "e2e_readiness_timeout_seconds=${3:-30}" in readiness_source
    assert "e2e_readiness_poll_seconds=${4:-0.2}" in readiness_source
    assert "timeout --signal=TERM" in readiness_source
    assert "curl --connect-timeout" in readiness_source
    assert 'echo "Server failed to start"' in readiness_source


def test_local_http_e2e_runner_disables_secure_cookie_attribute() -> None:
    runner_source = (REPO_ROOT / "tests/e2e/run_e2e.sh").read_text(encoding="utf-8")

    assert "export FILOMESA_AUTH__COOKIE_SECURE=false" in runner_source
    assert '"$python_bin" -m "$E2E_PACKAGE_NAME" server start --allow-insecure-cookies' in runner_source


def _start_launcher(
    tmp_path: Path,
    child_command: list[str],
    *,
    env: dict[str, str] | None = None,
    grace_seconds: float | None = None,
) -> subprocess.Popen[bytes]:
    args = [
        sys.executable,
        "-m",
        LAUNCHER_MODULE,
        "--pid-file",
        str(tmp_path / "server.pid"),
        "--log-file",
        str(tmp_path / "server.log"),
    ]
    if grace_seconds is not None:
        args += ["--terminate-grace-seconds", str(grace_seconds)]
    args += ["--", *child_command]
    return subprocess.Popen(
        args,
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )


def test_launcher_records_child_pid_and_propagates_exit_code(tmp_path: Path) -> None:
    child_program = "import os, sys, time\nprint(os.getpid(), flush=True)\ntime.sleep(0.3)\nsys.exit(7)\n"
    launcher = _start_launcher(tmp_path, [sys.executable, "-c", child_program])
    try:
        assert launcher.wait(timeout=20) == 7, "the child's exit code must propagate"
        pid_file = tmp_path / "server.pid"
        assert pid_file.exists()
        recorded_pid = int(pid_file.read_text(encoding="ascii").strip())
        assert recorded_pid != launcher.pid, "the pid file records the server, not the wrapper"
        child_reported_pid = int((tmp_path / "server.log").read_text(encoding="utf-8").splitlines()[0].strip())
        assert recorded_pid == child_reported_pid
    finally:
        _reap(launcher)


def test_launcher_spawn_failure_exits_nonzero_without_pid_file(tmp_path: Path) -> None:
    launcher = _start_launcher(tmp_path, ["/nonexistent/e2e-launcher-command"])
    try:
        assert launcher.wait(timeout=20) != 0
        stderr = launcher.stderr.read().decode("utf-8", errors="replace") if launcher.stderr else ""
        assert "failed to start" in stderr
        assert not (tmp_path / "server.pid").exists()
    finally:
        _reap(launcher)


def test_launcher_forwards_sigterm_and_reports_termination(tmp_path: Path) -> None:
    launcher = _start_launcher(tmp_path, [sys.executable, "-c", SLEEP_CHILD_PROGRAM])
    try:
        pid_file = tmp_path / "server.pid"
        assert _wait_for(pid_file.exists, timeout=15), "launcher did not record the server pid"
        server_pid = int(pid_file.read_text(encoding="ascii").strip())

        launcher.send_signal(signal.SIGTERM)

        assert launcher.wait(timeout=20) == 143, "SIGTERM shutdown reports 128 + SIGTERM"
        assert _wait_for(lambda: not _pid_alive(server_pid), timeout=10), "the server child must not outlive a TERM"
    finally:
        _kill_session(launcher)


@pytest.mark.linux_only
def test_parent_sigkill_terminates_server_via_parent_death_signal(tmp_path: Path) -> None:
    server_pid = _run_parent_death_scenario(tmp_path, disable_pdeathsig=False)
    assert server_pid > 0, "the scenario must supervise a real server process to its exit"


@pytest.mark.linux_only
def test_parent_sigkill_terminates_server_via_poll_backstop(tmp_path: Path) -> None:
    server_pid = _run_parent_death_scenario(tmp_path, disable_pdeathsig=True)
    assert server_pid > 0, "the scenario must supervise a real server process to its exit"


@pytest.mark.asyncio
async def test_cleanup_attempts_each_resource_and_aggregates_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """`tests/e2e/init_test_db.cleanup_e2e_run` is the runner lifecycle's independent-cleanup
    contract: `tests/e2e/run_e2e.sh` delegates its runtime-login and database teardown to it in
    a single process. Each resource is attempted independently of the
    other's outcome, and the aggregate result is non-zero unless both succeed.
    """
    attempted: list[str] = []

    async def failing_drop_login(base_url: str, login: str) -> None:
        attempted.append("login")
        raise RuntimeError("login drop failed")

    async def failing_drop_db(base_url: str, database_name: str) -> None:
        attempted.append("db")
        raise RuntimeError("db drop failed")

    monkeypatch.setattr(init_test_db, "drop_runtime_login", failing_drop_login)
    monkeypatch.setattr(init_test_db, "drop_postgres_database", failing_drop_db)

    result = await init_test_db.cleanup_e2e_run(
        "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        database_name="e2e_test",
        runtime_login="runtime-login",
    )

    assert attempted == ["login", "db"], "both resources must be attempted even though the first failed"
    assert result is False, "a failure in either resource must make the aggregate status non-zero"


def _run_parent_death_scenario(tmp_path: Path, *, disable_pdeathsig: bool) -> int:
    driver = subprocess.Popen(
        [
            sys.executable,
            "-c",
            PARENT_DEATH_DRIVER,
            str(tmp_path / "server.pid"),
            str(tmp_path / "server.log"),
            str(REPO_ROOT),
            "1" if disable_pdeathsig else "0",
            SLEEP_CHILD_PROGRAM,
        ],
        cwd=REPO_ROOT,
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert _wait_for(lambda: driver.poll() is not None, timeout=25), "driver never SIGKILLed itself"
        assert driver.returncode == -signal.SIGKILL
        pid_file = tmp_path / "server.pid"
        assert pid_file.exists(), "the launcher must record the server pid before the parent dies"
        server_pid = int(pid_file.read_text(encoding="ascii").strip())
        assert _wait_for(lambda: not _pid_alive(server_pid), timeout=20), (
            f"server pid {server_pid} survived the hard parent loss"
        )
        return server_pid
    finally:
        _kill_session(driver)
