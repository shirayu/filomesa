"""Regression tests for E2E watchdog and failure diagnostics."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import _write_e2e_failure_artifacts
from tests.e2e.watchdog import WATCHDOG_EXIT_CODE, WatchdogConfig, run_with_watchdog


class _FailurePage:
    url = "http://example.test/current"

    def __init__(self) -> None:
        self.screenshot_calls = 0
        self.content_calls = 0

    def screenshot(self, **kwargs: Any) -> None:
        del kwargs
        self.screenshot_calls += 1

    def content(self) -> str:
        self.content_calls += 1
        return "<html></html>"


@pytest.mark.parametrize("is_xdist_worker", [True, False], ids=["xdist", "no-xdist"])
@pytest.mark.parametrize("page_present", [True, False], ids=["page", "no-page"])
@pytest.mark.parametrize("is_timeout", [True, False], ids=["timeout", "normal-failure"])
def test_failure_diagnostic_io_policy_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    is_xdist_worker: bool,
    page_present: bool,
    is_timeout: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    page = _FailurePage() if page_present else None
    failure_details = "Failed: Timeout (>30.0s) from pytest-timeout." if is_timeout else "E2E assertion details"

    _write_e2e_failure_artifacts(
        item_name="test failure matrix",
        nodeid="tests/e2e/test_example.py::test_failure_matrix",
        page=page,
        failure_details=failure_details,
        scenario_diagnostic="scenario=matrix failure_phase=body",
        phase="call",
        artifact_dir=tmp_path,
        worker_id="gw0" if is_xdist_worker else "local",
        is_xdist_worker=is_xdist_worker,
    )

    prefix = "failure-gw0-call-test-failure-matrix" if is_xdist_worker else "failure-local-call-test-failure-matrix"
    diagnostic = next(tmp_path.glob(f"{prefix}-*.txt"))
    diagnostic_text = diagnostic.read_text(encoding="utf-8")
    assert failure_details in diagnostic_text
    assert "scenario=matrix failure_phase=body" in diagnostic_text

    collects_browser_artifacts = page_present and not is_xdist_worker and not is_timeout
    assert len(list(tmp_path.glob(f"{prefix}-*.html"))) == int(collects_browser_artifacts)
    if page is not None:
        expected_browser_io_calls = int(collects_browser_artifacts)
        assert page.screenshot_calls == expected_browser_io_calls
        assert page.content_calls == expected_browser_io_calls


def test_xdist_failure_diagnostic_writes_text_without_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    _write_e2e_failure_artifacts(
        item_name="test xdist failure",
        nodeid="tests/e2e/test_example.py::test_xdist_failure",
        page=None,
        failure_details="E2E assertion details",
        phase="call",
        artifact_dir=tmp_path,
        worker_id="gw7",
        is_xdist_worker=True,
    )

    diagnostics = list(tmp_path.glob("failure-gw7-call-test-xdist-failure-*.txt"))
    assert len(diagnostics) == 1
    assert diagnostics[0].read_text(encoding="utf-8") == (
        "nodeid: tests/e2e/test_example.py::test_xdist_failure\n"
        "url: unavailable\n"
        "--- pytest failure ---\n"
        "E2E assertion details\n"
    )
    assert not list(tmp_path.glob("failure-*.png"))
    assert not list(tmp_path.glob("failure-*.html"))


@pytest.mark.parametrize("is_xdist_worker", [True, False], ids=["xdist", "no-xdist"])
def test_failure_diagnostic_txt_is_always_written_when_page_is_present(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    is_xdist_worker: bool,
) -> None:
    """Regression for a `-n 0` body/teardown failure silently dropping the diagnostic txt.

    `PYTEST_XDIST_ARGS=-n 0` (the default for a scoped `CLI_ARGS` run) used to
    take a branch that wrote only screenshot/html and never the txt, so the
    scenario/phase/provider diagnostic never reached disk for that mode.
    """
    monkeypatch.chdir(tmp_path)
    page = _FailurePage()

    _write_e2e_failure_artifacts(
        item_name="test body failure",
        nodeid="tests/e2e/test_example.py::test_body_failure",
        page=page,
        failure_details="E2E assertion details",
        scenario_diagnostic="scenario=pending-mutation failure_phase=body",
        phase="call",
        artifact_dir=tmp_path,
        worker_id="gw0",
        is_xdist_worker=is_xdist_worker,
    )

    diagnostics = list(tmp_path.glob("failure-gw0-call-test-body-failure-*.txt"))
    assert len(diagnostics) == 1
    diagnostic_text = diagnostics[0].read_text(encoding="utf-8")
    assert "--- pytest failure ---" in diagnostic_text
    assert "E2E assertion details" in diagnostic_text
    assert "--- revision scenario diagnostic ---" in diagnostic_text
    assert "scenario=pending-mutation failure_phase=body" in diagnostic_text
    expected_browser_io_calls = 0 if is_xdist_worker else 1
    assert len(list(tmp_path.glob("failure-gw0-call-test-body-failure-*.html"))) == expected_browser_io_calls
    assert page.screenshot_calls == expected_browser_io_calls
    assert page.content_calls == expected_browser_io_calls


def test_failure_diagnostic_truncates_longrepr_but_keeps_scenario_diagnostic_intact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    oversized_longrepr = "x" * 25_000
    scenario_diagnostic = "scenario=pending-mutation failure_phase=body barrier_phase=installed"

    _write_e2e_failure_artifacts(
        item_name="test oversized longrepr",
        nodeid="tests/e2e/test_example.py::test_oversized_longrepr",
        page=None,
        failure_details=oversized_longrepr,
        scenario_diagnostic=scenario_diagnostic,
        phase="call",
        artifact_dir=tmp_path,
        worker_id="gw0",
        is_xdist_worker=False,
    )

    diagnostics = list(tmp_path.glob("failure-gw0-call-test-oversized-longrepr-*.txt"))
    assert len(diagnostics) == 1
    diagnostic_text = diagnostics[0].read_text(encoding="utf-8")
    assert "pytest failure details truncated" in diagnostic_text
    assert scenario_diagnostic in diagnostic_text


@pytest.mark.parametrize("is_xdist_worker", [True, False], ids=["xdist", "no-xdist"])
def test_timeout_failure_keeps_text_diagnostic_without_reusing_page_dispatcher(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    is_xdist_worker: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    page = _FailurePage()

    _write_e2e_failure_artifacts(
        item_name="test timed out",
        nodeid="tests/e2e/test_example.py::test_timed_out",
        page=page,
        failure_details="Failed: Timeout (>30.0s) from pytest-timeout.",
        phase="call",
        artifact_dir=tmp_path,
        worker_id="gw0",
        is_xdist_worker=is_xdist_worker,
    )

    diagnostic = next(tmp_path.glob("failure-gw0-call-test-timed-out-*.txt"))
    assert "from pytest-timeout" in diagnostic.read_text(encoding="utf-8")
    assert page.screenshot_calls == 0
    assert page.content_calls == 0
    assert not list(tmp_path.glob("failure-*.png"))
    assert not list(tmp_path.glob("failure-*.html"))


def test_failure_artifacts_share_run_directory_without_phase_collisions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_dir = tmp_path / "artifacts" / "e2e" / "failures" / "run-1"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("E2E_FAILURE_ARTIFACT_DIR", str(run_dir))

    for phase in ("setup", "call", "teardown"):
        _write_e2e_failure_artifacts(
            item_name="test same item",
            nodeid="tests/e2e/test_example.py::test_same_item",
            page=None,
            failure_details=f"failure in {phase}",
            phase=phase,
            worker_id="gw0",
            is_xdist_worker=True,
        )

    diagnostics = sorted(run_dir.glob("failure-gw0-*.txt"))
    assert len(diagnostics) == 3
    assert {path.name.split("-", maxsplit=3)[2] for path in diagnostics} == {"call", "setup", "teardown"}
    assert all(path.name.startswith("failure-gw0-") and path.name.endswith(".txt") for path in diagnostics)
    assert not list(tmp_path.glob("failure-*.txt"))


def test_watchdog_success_does_not_create_artifact_directory(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "run"
    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", "print('ok', flush=True)"],
            artifact_dir=artifact_dir,
        )
    )

    assert status == 0
    assert not artifact_dir.exists()


def test_watchdog_timeout_fails_closed_with_diagnostics(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    server_log = tmp_path / "server.log"
    server_log.write_text("server log line\n", encoding="utf-8")
    snapshot_marker = "e2e-watchdog-snapshot-marker"

    status = run_with_watchdog(
        WatchdogConfig(
            command=[
                sys.executable,
                "-c",
                "import time; print('started', flush=True); time.sleep(10)",
                snapshot_marker,
            ],
            no_progress_timeout=0.2,
            terminate_grace=0.2,
            server_log=server_log,
            artifact_dir=tmp_path,
        )
    )

    output = capsys.readouterr().out
    assert status == WATCHDOG_EXIT_CODE
    assert "--- E2E no-progress watchdog ---" in output
    assert "--- Pytest output tail ---" in output
    assert "started" in output
    assert "--- E2E server log tail ---" in output
    assert "server log line" in output
    assert "--- Worker diagnostic ---" in output
    assert snapshot_marker in output
    artifacts = list(tmp_path.glob("failure-watchdog-*.txt"))
    assert artifacts
    assert snapshot_marker in artifacts[0].read_text(encoding="utf-8")


def test_watchdog_preserves_process_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", "print('failed visibly'); raise SystemExit(7)"],
            no_progress_timeout=5,
        )
    )

    assert status == 7
    assert "failed visibly" in capsys.readouterr().out


def test_watchdog_treats_flushed_unterminated_output_as_progress(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = run_with_watchdog(
        WatchdogConfig(
            command=[
                sys.executable,
                "-c",
                "import sys, time\nfor _ in range(20):\n sys.stdout.write('.'); sys.stdout.flush(); time.sleep(0.04)",
            ],
            no_progress_timeout=0.4,
            terminate_grace=0.2,
            artifact_dir=tmp_path,
        )
    )

    assert status == 0
    assert capsys.readouterr().out == "." * 20
    assert not list(tmp_path.glob("failure-watchdog-*.txt"))


def test_watchdog_timeout_diagnostic_includes_server_process_attributes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "server.pid"
    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")

    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", "import time; print('started', flush=True); time.sleep(10)"],
            no_progress_timeout=0.2,
            terminate_grace=0.2,
            server_pid_file=pid_file,
            artifact_dir=tmp_path,
        )
    )

    output = capsys.readouterr().out
    assert status == WATCHDOG_EXIT_CODE
    assert "--- E2E server process ---" in output
    assert f"server pid: {os.getpid()}" in output
    # pid/ppid/pgid/stat/cpu/etime attributes let a hung run be classified as
    # pytest-side or server-side without re-running.
    assert "%CPU" in output
    artifacts = list(tmp_path.glob("failure-watchdog-*.txt"))
    assert artifacts
    assert f"server pid: {os.getpid()}" in artifacts[0].read_text(encoding="utf-8")


def test_watchdog_timeout_includes_worker_heartbeat(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    heartbeat_dir = tmp_path / "heartbeat"
    heartbeat_dir.mkdir()
    (heartbeat_dir / "gw0.json").write_text(
        '{"nodeid":"tests/e2e/test_example.py::test_hang","phase":"call","state":"started",'
        '"outcome":null,"pid":123,"worker_id":"gw0","timestamp":1}\n',
        encoding="utf-8",
    )

    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", "import time; time.sleep(10)"],
            heartbeat_dir=heartbeat_dir,
            no_progress_timeout=0.2,
            terminate_grace=0.2,
            artifact_dir=tmp_path,
        )
    )

    output = capsys.readouterr().out
    assert status == WATCHDOG_EXIT_CODE
    assert "--- E2E worker heartbeat ---" in output
    assert "gw0: worker_id=gw0 pid=123 phase=call state=started" in output


def test_watchdog_requests_python_stack_dump(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    command = (
        "import faulthandler, signal, sys, time; "
        "faulthandler.register(signal.SIGUSR2, file=sys.stderr, all_threads=True, chain=False); "
        "print('stack-dump-ready', flush=True); time.sleep(10)"
    )
    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", command],
            no_progress_timeout=0.2,
            stack_dump_grace=0.5,
            terminate_grace=0.2,
            artifact_dir=tmp_path,
        )
    )

    output = capsys.readouterr().out
    assert status == WATCHDOG_EXIT_CODE
    assert "--- Python stack dump ---" in output
    assert "(most recent call first)" in output


def test_watchdog_timeout_diagnostic_reports_missing_server_pid_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = run_with_watchdog(
        WatchdogConfig(
            command=[sys.executable, "-c", "import time; print('started', flush=True); time.sleep(10)"],
            no_progress_timeout=0.2,
            terminate_grace=0.2,
            server_pid_file=tmp_path / "absent.pid",
            artifact_dir=tmp_path,
        )
    )

    output = capsys.readouterr().out
    assert status == WATCHDOG_EXIT_CODE
    assert "--- E2E server process ---" in output
    assert "Server pid file does not exist" in output


def test_watchdog_forwards_termination_signal_to_command_group(tmp_path: Path) -> None:
    _assert_watchdog_shutdown_stops_command(tmp_path, signal.SIGTERM)


def test_watchdog_forwards_interrupt_signal_to_command_group(tmp_path: Path) -> None:
    _assert_watchdog_shutdown_stops_command(tmp_path, signal.SIGINT)


def _assert_watchdog_shutdown_stops_command(tmp_path: Path, signum: signal.Signals) -> None:
    """A cancelled watchdog must take the command's process group down with it.

    pytest runs in its own session, so signals aimed at the task never reach it
    directly; without forwarding, cancellation would orphan the whole session.
    """
    pid_marker = tmp_path / "command.pid"
    command_program = (
        "import os, time\n"
        "from pathlib import Path\n"
        # Publish atomically: a bare write_text creates the file empty first, so the
        # polling test could observe it before the pid is written.
        f"tmp = Path({str(pid_marker)!r} + '.tmp')\n"
        "tmp.write_text(str(os.getpid()))\n"
        f"tmp.replace(Path({str(pid_marker)!r}))\n"
        "time.sleep(30)\n"
    )
    watchdog = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tests.e2e.watchdog",
            "--terminate-grace-seconds",
            "5",
            "--artifact-dir",
            str(tmp_path),
            "--",
            sys.executable,
            "-c",
            command_program,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    command_pid = -1
    try:
        deadline = time.monotonic() + 15
        while not pid_marker.exists():
            assert time.monotonic() < deadline, "watched command never reported its pid"
            assert watchdog.poll() is None, "watchdog exited before the command started"
            time.sleep(0.05)
        command_pid = int(pid_marker.read_text(encoding="ascii").strip())

        watchdog.send_signal(signum)

        assert watchdog.wait(timeout=25) == -signum, "the watchdog must exit signal-shaped"
        command_dead_deadline = time.monotonic() + 15
        while _pid_alive(command_pid):
            assert time.monotonic() < command_dead_deadline, (
                f"command pid {command_pid} outlived the cancelled watchdog"
            )
            time.sleep(0.05)
    finally:
        if command_pid > 0 and _pid_alive(command_pid):
            with contextlib.suppress(ProcessLookupError):
                os.kill(command_pid, signal.SIGKILL)
        if watchdog.poll() is None:
            watchdog.kill()
        with contextlib.suppress(Exception):
            watchdog.wait(timeout=5)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
