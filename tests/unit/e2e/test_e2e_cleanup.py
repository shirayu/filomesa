"""Regression tests for the E2E task cleanup stop contract (tests/e2e/e2e_cleanup.sh).

Exercises the sourced shell function itself against stand-in processes, never a real
application server or database: normal SIGTERM termination, an already-exited pid as
success, SIGKILL fallback for a process that ignores SIGTERM, and idempotent re-runs.
A failing stop must surface as a non-zero status so the task cleanup can refuse to
hide it.
"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

CLEANUP_LIBRARY = Path(__file__).resolve().parents[2] / "e2e" / "e2e_cleanup.sh"
READINESS_LIBRARY = Path(__file__).resolve().parents[2] / "e2e" / "e2e_readiness.sh"
E2E_RUNNER = Path(__file__).resolve().parents[2] / "e2e" / "run_e2e.sh"
COMPOSE_RUNTIME = Path(__file__).resolve().parents[2] / "e2e" / "compose_runtime.sh"

pytestmark = pytest.mark.requires_bash

TERM_IGNORING_CHILD = (
    "import signal, time\n"
    "from pathlib import Path\n"
    "import sys\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "Path(sys.argv[1]).write_text('ready')\n"
    "time.sleep(30)\n"
)

HANGING_HEALTH_SERVER = (
    "import sys, time\n"
    "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
    "from pathlib import Path\n"
    "class Handler(BaseHTTPRequestHandler):\n"
    "    def do_GET(self):\n"
    "        time.sleep(5)\n"
    "    def log_message(self, format, *args):\n"
    "        pass\n"
    "server = HTTPServer(('127.0.0.1', 0), Handler)\n"
    "published = Path(sys.argv[1])\n"
    "staging = published.with_name(published.name + '.tmp')\n"
    "staging.write_text(str(server.server_port), encoding='ascii')\n"
    "staging.replace(published)\n"
    "server.serve_forever()\n"
)

HTTP_PROBE_SERVER = (
    "import sys, time\n"
    "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
    "from pathlib import Path\n"
    "class Handler(BaseHTTPRequestHandler):\n"
    "    def do_GET(self):\n"
    "        if self.path == '/hang':\n"
    "            time.sleep(5)\n"
    "            return\n"
    "        if self.path == '/slow-failure':\n"
    "            time.sleep(0.35)\n"
    "            self.send_response(503)\n"
    "        elif self.path == '/slow-success':\n"
    "            time.sleep(0.25)\n"
    "            self.send_response(200)\n"
    "        elif self.path == '/forbidden':\n"
    "            self.send_response(403)\n"
    "        else:\n"
    "            self.send_response(200)\n"
    "        self.end_headers()\n"
    "        self.wfile.write(b'ready')\n"
    "    def log_message(self, format, *args):\n"
    "        pass\n"
    "server = HTTPServer(('127.0.0.1', 0), Handler)\n"
    "published = Path(sys.argv[1])\n"
    "staging = published.with_name(published.name + '.tmp')\n"
    "staging.write_text(str(server.server_port), encoding='ascii')\n"
    "staging.replace(published)\n"
    "server.serve_forever()\n"
)


def _run_stop(pid_file: Path, grace_seconds: int = 5) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            f'. "{CLEANUP_LIBRARY}"; e2e_stop_pid_file "$1" "$2"',
            "stop-runner",
            str(pid_file),
            str(grace_seconds),
        ],
        capture_output=True,
        text=True,
        timeout=25,
        check=False,
    )


def _reap(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.kill()
    with contextlib.suppress(Exception):
        process.wait(timeout=5)


def test_stops_running_process_with_sigterm_within_grace(tmp_path: Path) -> None:
    child = subprocess.Popen(["sleep", "30"])
    try:
        pid_file = tmp_path / "server.pid"
        pid_file.write_text(f"{child.pid}\n", encoding="ascii")
        started = time.monotonic()
        result = _run_stop(pid_file, grace_seconds=5)
        elapsed = time.monotonic() - started

        assert result.returncode == 0, result.stderr
        assert child.wait(timeout=5) == -signal.SIGTERM
        assert "SIGKILL" not in result.stderr, "graceful stop must not escalate"
        assert elapsed < 4.0, "SIGTERM must win inside grace"  # lint: allow-wall-clock - stop latency is the contract
        assert not pid_file.exists(), "the pid file is consumed by the stop"
    finally:
        _reap(child)


def test_missing_pid_file_is_success() -> None:
    result = _run_stop(Path("/nonexistent/e2e-server.pid"))

    assert result.returncode == 0
    assert result.stderr == ""


def test_already_exited_pid_is_success(tmp_path: Path) -> None:
    finished = subprocess.Popen(["true"])
    assert finished.wait(timeout=5) == 0
    pid_file = tmp_path / "server.pid"
    pid_file.write_text(f"{finished.pid}\n", encoding="ascii")

    result = _run_stop(pid_file)

    assert result.returncode == 0, result.stderr
    assert "SIGKILL" not in result.stderr


def test_escalates_to_sigkill_when_sigterm_is_ignored(tmp_path: Path) -> None:
    ready_file = tmp_path / "child-ready"
    child = subprocess.Popen([sys.executable, "-c", TERM_IGNORING_CHILD, str(ready_file)])
    try:
        # Wait until the child actually installed its SIGTERM ignore handler; a TERM
        # that arrives during interpreter startup would kill it by default action and
        # the escalation path under test would never be exercised.
        deadline = time.monotonic() + 10
        while not ready_file.exists():
            assert time.monotonic() < deadline, "child never became ready"
            assert child.poll() is None, f"child died during startup: {child.returncode}"
            time.sleep(0.02)  # lint: allow-real-sleep - real-child readiness poll; no controllable clock
        pid_file = tmp_path / "server.pid"
        pid_file.write_text(f"{child.pid}\n", encoding="ascii")
        started = time.monotonic()
        result = _run_stop(pid_file, grace_seconds=1)
        elapsed = time.monotonic() - started

        assert result.returncode == 0, result.stderr
        assert "sending SIGKILL" in result.stderr, "the escalation must be visible"
        assert elapsed >= 1.0, "the grace period must be honored before SIGKILL"
        assert child.wait(timeout=5) == -signal.SIGKILL
    finally:
        _reap(child)


def test_unusable_pid_value_is_reported_but_not_a_failure(tmp_path: Path) -> None:
    pid_file = tmp_path / "server.pid"
    pid_file.write_text("not-a-pid\n", encoding="ascii")

    result = _run_stop(pid_file)

    assert result.returncode == 0, "an unusable pid cannot be acted on safely"
    assert "no usable pid" in result.stderr
    assert not pid_file.exists()


def test_stop_is_idempotent(tmp_path: Path) -> None:
    child = subprocess.Popen(["sleep", "30"])
    try:
        pid_file = tmp_path / "server.pid"
        pid_file.write_text(f"{child.pid}\n", encoding="ascii")
        first = _run_stop(pid_file)
        second = _run_stop(pid_file)

        assert first.returncode == 0, first.stderr
        assert second.returncode == 0, second.stderr
        assert child.wait(timeout=5) == -signal.SIGTERM
    finally:
        _reap(child)


def test_runner_fails_closed_without_required_environment() -> None:
    """A misconfigured Taskfile delegation must fail visibly, not run half-provisioned."""
    minimal_env = {key: os.environ[key] for key in ("PATH", "HOME") if key in os.environ}
    result = subprocess.run(
        ["bash", str(E2E_RUNNER)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
        env=minimal_env,
    )

    assert result.returncode == 2
    assert "E2E_PYTHON" in result.stderr


def test_runner_uses_one_run_scoped_failure_artifact_directory() -> None:
    runner_source = E2E_RUNNER.read_text(encoding="utf-8")

    assert runner_source.count("E2E_RUN_ID=$(") == 1
    assert "from tests.e2e.run_identity import build_e2e_run_id" in runner_source
    assert "print(build_e2e_run_id())" in runner_source
    assert 'export E2E_FAILURE_ARTIFACT_DIR="$REPO_ROOT/artifacts/e2e/failures/$E2E_RUN_ID"' in runner_source
    assert '--artifact-dir "$E2E_FAILURE_ARTIFACT_DIR"' in runner_source
    assert 'E2E_FAILURE_ARTIFACT_DIR="$E2E_FAILURE_ARTIFACT_DIR"' in runner_source
    assert 'rmdir "$E2E_FAILURE_ARTIFACT_DIR"' in runner_source
    assert "--artifact-dir . \\" not in runner_source


def test_runner_delegates_setup_and_cleanup_to_composite_operations() -> None:
    """The shell caller must use the single-process setup and cleanup operations."""
    runner_source = E2E_RUNNER.read_text(encoding="utf-8")

    assert runner_source.count("--setup-run") == 1
    assert runner_source.count("--cleanup-run") == 1
    for legacy_flag in (
        "--create-db",
        "--init-db",
        "--provision-runtime-login",
        "--drop-runtime-login",
        "--drop-db",
    ):
        assert legacy_flag not in runner_source


def test_runner_bounds_server_log_output_after_test_failure() -> None:
    """A failed E2E run must not dump its unbounded access log to the terminal."""
    runner_source = E2E_RUNNER.read_text(encoding="utf-8")

    assert 'echo "--- E2E server log tail (last 120 lines) ---"' in runner_source
    assert 'tail -n 120 "$TEST_SERVER_LOG"' in runner_source
    assert 'cat "$TEST_SERVER_LOG"' not in runner_source


def test_readiness_fails_with_diagnostics_when_health_probe_hangs(tmp_path: Path) -> None:
    """A stalled health probe must respect the bounded runner timeout."""
    port_file = tmp_path / "health-port"
    server_log = tmp_path / "server.log"
    server_log.write_text("server diagnostic\n", encoding="utf-8")
    server = subprocess.Popen([sys.executable, "-c", HANGING_HEALTH_SERVER, str(port_file)])
    try:
        deadline = time.monotonic() + 5
        while not port_file.exists():
            assert time.monotonic() < deadline, "health server did not publish its port"
            assert server.poll() is None, f"health server died during startup: {server.returncode}"
            time.sleep(0.02)  # lint: allow-real-sleep - real-child readiness poll; no controllable clock

        started = time.monotonic()
        probe_diagnostics = tmp_path / "probe.stderr"
        with probe_diagnostics.open("w", encoding="utf-8") as diagnostics:
            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    f'. "{READINESS_LIBRARY}"; e2e_wait_for_server_readiness "$1" "$2" 1 0.05',
                    "readiness-test",
                    f"http://127.0.0.1:{port_file.read_text(encoding='ascii')}/health",
                    str(server_log),
                ],
                stdout=subprocess.DEVNULL,
                stderr=diagnostics,
                timeout=5,
                check=False,
            )
        elapsed = time.monotonic() - started
        diagnostics_text = probe_diagnostics.read_text(encoding="utf-8")

        assert result.returncode == 1
        assert elapsed < 3.0, (  # lint: allow-wall-clock - readiness timeout is the contract
            "a stalled probe must not exceed the configured timeout materially"
        )
        assert "Server failed to start" in diagnostics_text
        assert "server diagnostic" in diagnostics_text
    finally:
        _reap(server)


def _start_http_probe_server(tmp_path: Path) -> tuple[subprocess.Popen[bytes], Path]:
    port_file = tmp_path / "probe-port"
    server = subprocess.Popen([sys.executable, "-c", HTTP_PROBE_SERVER, str(port_file)])
    deadline = time.monotonic() + 5
    while not port_file.exists():
        assert time.monotonic() < deadline, "HTTP probe fixture did not publish its port"
        assert server.poll() is None, f"HTTP probe fixture died during startup: {server.returncode}"
        time.sleep(0.02)  # lint: allow-real-sleep - real-child readiness poll; no controllable clock
    return server, port_file


def _run_http_probe(url: str, timeout_seconds: int = 1, *, fail_http: bool = True) -> subprocess.CompletedProcess[str]:
    mode = " --fail-http" if fail_http else ""
    return subprocess.run(
        [
            "bash",
            "-c",
            f'. "{READINESS_LIBRARY}"; e2e_wait_for_http_response "$1" /dev/null "$2" 0.05{mode}',
            "http-probe-test",
            url,
            str(timeout_seconds),
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )


def test_http_probe_bounds_a_non_responder_inside_its_own_deadline(tmp_path: Path) -> None:
    server, port_file = _start_http_probe_server(tmp_path)
    try:
        started = time.monotonic()
        result = _run_http_probe(f"http://127.0.0.1:{port_file.read_text(encoding='ascii')}/hang")
        elapsed = time.monotonic() - started

        assert result.returncode == 1
        assert elapsed < 2.0  # lint: allow-wall-clock - HTTP deadline is the contract
        assert "HTTP endpoint failed to respond within 1s" in result.stderr
    finally:
        _reap(server)


def test_http_probe_reports_connection_refusal_within_its_deadline() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        refused_port = listener.getsockname()[1]
    started = time.monotonic()
    result = _run_http_probe(f"http://127.0.0.1:{refused_port}/health")
    elapsed = time.monotonic() - started

    assert result.returncode == 1
    assert elapsed < 1.5  # lint: allow-wall-clock - connection refusal deadline is the contract
    assert "HTTP endpoint failed to respond within 1s" in result.stderr


def test_http_probe_accepts_a_slow_success_before_its_deadline(tmp_path: Path) -> None:
    server, port_file = _start_http_probe_server(tmp_path)
    try:
        started = time.monotonic()
        result = _run_http_probe(f"http://127.0.0.1:{port_file.read_text(encoding='ascii')}/slow-success")
        elapsed = time.monotonic() - started

        assert result.returncode == 0, result.stderr
        assert 0.2 <= elapsed < 1.0  # lint: allow-wall-clock - delayed fixture response is the contract
    finally:
        _reap(server)


def test_http_probe_does_not_restart_its_budget_after_slow_failures(tmp_path: Path) -> None:
    server, port_file = _start_http_probe_server(tmp_path)
    try:
        started = time.monotonic()
        result = _run_http_probe(f"http://127.0.0.1:{port_file.read_text(encoding='ascii')}/slow-failure")
        elapsed = time.monotonic() - started

        assert result.returncode == 1
        assert elapsed < 1.8  # lint: allow-wall-clock - cumulative HTTP deadline is the contract
    finally:
        _reap(server)


def test_http_probe_treats_an_unauthenticated_s3_response_as_liveness(tmp_path: Path) -> None:
    server, port_file = _start_http_probe_server(tmp_path)
    try:
        result = _run_http_probe(
            f"http://127.0.0.1:{port_file.read_text(encoding='ascii')}/forbidden",
            fail_http=False,
        )

        assert result.returncode == 0, result.stderr
    finally:
        _reap(server)


def test_runner_and_compose_delegate_http_calls_to_bounded_helper() -> None:
    runner_source = E2E_RUNNER.read_text(encoding="utf-8")
    compose_source = E2E_RUNNER.with_name("run_compose_acceptance.sh").read_text(encoding="utf-8")
    readiness_source = READINESS_LIBRARY.read_text(encoding="utf-8")

    assert "curl " not in runner_source
    assert "curl " not in compose_source
    assert readiness_source.count("    curl ") == 1
    assert 'curl --connect-timeout "$e2e_curl_connect_timeout" --max-time "$e2e_curl_total_timeout"' in readiness_source
    assert 'e2e_wait_for_http_response "$FILOMESA_STORAGE__ENDPOINT_URL" /dev/null 30 1' in runner_source


@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        ("docker", "docker compose|docker"),
        ("podman", "podman compose|podman"),
    ],
)
def test_compose_acceptance_selects_the_requested_container_engine(engine: str, expected: str) -> None:
    environment = os.environ.copy()
    environment["COMPOSE_ACCEPTANCE_ENGINE"] = engine
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; e2e_select_compose_runtime; '
            'printf "%s|%s" "${E2E_COMPOSE_COMMAND[*]}" "${E2E_CONTAINER_COMMAND[*]}"',
            "bash",
            str(COMPOSE_RUNTIME),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


def test_acceptance_compose_override_scopes_legacy_state_volume_to_project(tmp_path: Path) -> None:
    runner_source = E2E_RUNNER.with_name("run_compose_acceptance.sh").read_text(encoding="utf-8")
    failure_runner_source = E2E_RUNNER.with_name("compose_failure_acceptance.sh").read_text(encoding="utf-8")
    override_path = tmp_path / "compose.acceptance.yaml"
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; e2e_write_acceptance_compose_override "$2" "$3"',
            "bash",
            str(COMPOSE_RUNTIME),
            str(override_path),
            "filomesa_acceptance_fixture",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    payload = yaml.safe_load(override_path.read_text(encoding="utf-8"))
    assert payload == {
        "volumes": {"filomesa-legacy-deployment-state": {"name": "filomesa_acceptance_fixture_legacy-deployment-state"}}
    }
    assert '"$repo_root/containers/prod/compose.yaml" -f "$compose_override_file"' in runner_source
    assert '"$repo_root/containers/prod/compose.yaml" -f "$parallel_compose_override_file"' in runner_source
    assert '"$repo_root/containers/prod/compose.external-s3.yaml" -f "$external_compose_override_file"' in runner_source
    assert 'run --detach --name "$external_config_container_name" --no-deps app sh -c' in runner_source
    assert 'wait "$external_config_container_name"' in runner_source
    assert 'logs "$external_config_container_name"' in runner_source
    assert 'rm "$external_config_container_name"' in runner_source
    assert "external_config_container_id=$(FILOMESA_STORAGE_CONFIG_DIR=" not in runner_source
    assert "setup-to-app Compose transition failed; collecting service state" in runner_source
    assert "logs --no-color db db-bootstrap secret-bootstrap app phase-gateway media-transform" in runner_source
    assert "/run/filomesa-storage/storage.toml" in runner_source
    assert '"${external_project_name}_legacy-deployment-state"' in runner_source
    assert '"${external_project_name}_filomesa-runtime-state"' in runner_source
    assert 'e2e_write_acceptance_compose_override "$compose_override_file" "$project_name"' in failure_runner_source
    assert '"$repo_root/containers/prod/compose.yaml" -f "$compose_override_file"' in failure_runner_source


def test_compose_acceptance_checks_handoff_keeps_stable_services() -> None:
    runner_source = E2E_RUNNER.with_name("run_compose_acceptance.sh").read_text(encoding="utf-8")
    handoff_start = runner_source.index("handoff_stable_services=(")
    handoff_up = runner_source.index("up -d --no-recreate phase-gateway app; then")

    assert (
        "handoff_stable_services=(db seaweedfs-master seaweedfs-volume seaweedfs-filer seaweedfs-s3)" in runner_source
    )
    assert handoff_start < handoff_up
    assert "was recreated by the setup-to-app handoff" in runner_source[handoff_up:]
    assert "--no-deps" not in runner_source[handoff_up : handoff_up + 200]
