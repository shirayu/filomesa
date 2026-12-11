"""No-progress watchdog for repository-owned E2E pytest runs.

Ownership boundary (see docs/cross-cutting/test.e2e.md "Operations"): this watchdog
owns exactly two things — detecting that pytest stopped making progress, and stopping
the pytest process group (on no-progress, and when the watchdog itself is terminated,
since pytest runs in its own session and never receives the shell's signals
directly). It never manages the E2E application server: server startup and
parent-death supervision belong to tests/e2e/server_launcher.py, and normal-exit or
signal cleanup belongs to tests/e2e/run_e2e.sh (invoked from taskfiles/Taskfile.test.yml)
with the stop helpers in tests/e2e/e2e_cleanup.sh.
The timeout diagnostic does include the recorded server process attributes
(pid/ppid/pgid/stat/cpu/etime) so a hung run can be classified as pytest-side or
server-side without re-running.
"""

from __future__ import annotations

import argparse
import codecs
import json
import os
import signal
import subprocess
import sys
import time
from collections import deque
from collections.abc import Sequence
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from types import FrameType
from typing import Any, BinaryIO, Protocol, cast

WATCHDOG_EXIT_CODE = 124
DEFAULT_NO_PROGRESS_TIMEOUT_SECONDS = 600.0
DEFAULT_TERMINATE_GRACE_SECONDS = 10.0
OUTPUT_TAIL_LINES = 80
OUTPUT_PARTIAL_LINE_CHARS = 4096
SERVER_LOG_TAIL_LINES = 120
STACK_DUMP_TAIL_LINES = 120
STACK_DUMP_GRACE_SECONDS = 0.5


class _MonotonicClock(Protocol):
    def monotonic(self) -> float: ...  # pragma: no cover


class WatchdogConfig:
    __slots__ = (
        "artifact_dir",
        "clock",
        "command",
        "heartbeat_dir",
        "no_progress_timeout",
        "server_log",
        "server_pid_file",
        "stack_dump_grace",
        "terminate_grace",
    )

    def __init__(
        self,
        *,
        command: Sequence[str],
        heartbeat_dir: Path | None = None,
        no_progress_timeout: float = DEFAULT_NO_PROGRESS_TIMEOUT_SECONDS,
        terminate_grace: float = DEFAULT_TERMINATE_GRACE_SECONDS,
        stack_dump_grace: float = STACK_DUMP_GRACE_SECONDS,
        server_log: Path | None = None,
        server_pid_file: Path | None = None,
        artifact_dir: Path = Path("."),
        clock: _MonotonicClock = time,
    ) -> None:
        self.command = command
        self.heartbeat_dir = heartbeat_dir
        self.no_progress_timeout = no_progress_timeout
        self.terminate_grace = terminate_grace
        self.server_log = server_log
        self.server_pid_file = server_pid_file
        self.stack_dump_grace = stack_dump_grace
        self.artifact_dir = artifact_dir
        self.clock = clock


def run_with_watchdog(config: WatchdogConfig) -> int:
    """Run a command and fail closed if it stops emitting output."""
    process = subprocess.Popen(
        list(config.command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
        start_new_session=True,
    )
    assert process.stdout is not None
    output_queue: Queue[str | None] = Queue()
    reader = Thread(target=_read_output, args=(process.stdout, output_queue), daemon=True)
    reader.start()

    output_tail: deque[str] = deque(maxlen=OUTPUT_TAIL_LINES)
    partial_output = ""
    last_progress_at = _monotonic(config.clock)

    previous_handlers = _install_shutdown_forwarding(process=process, config=config)
    try:
        while True:
            try:
                output = output_queue.get(timeout=0.1)
            except Empty:
                output = None

            if output is not None:
                _write_output(output)
                partial_output = _append_output_tail(output_tail, partial_output, output)
                last_progress_at = _monotonic(config.clock)

            status = process.poll()
            if status is not None:
                _drain_output(output_queue, output_tail, partial_output)
                reader.join(timeout=1)
                return status

            idle_for = _monotonic(config.clock) - last_progress_at
            if idle_for >= config.no_progress_timeout:
                return _fail_no_progress(
                    process=process,
                    config=config,
                    idle_for=idle_for,
                    output_tail=output_tail,
                    partial_output=partial_output,
                    output_queue=output_queue,
                )
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)


def _install_shutdown_forwarding(
    *,
    process: subprocess.Popen[bytes],
    config: WatchdogConfig,
) -> dict[signal.Signals, Any]:
    """Stop the pytest process group when the watchdog itself is cancelled.

    pytest runs with ``start_new_session=True``, so SIGINT/SIGTERM aimed at the task
    (terminal Ctrl-C, CI cancellation) never reach it directly; without forwarding,
    a cancelled watchdog would leave the whole pytest session and its browsers
    running. After stopping the group the handler re-raises the signal with the
    default disposition so the exit stays signal-shaped.
    """

    def forward_shutdown(signum: int, frame: FrameType | None) -> None:
        del frame
        _terminate_process_group(process=process, grace_seconds=config.terminate_grace)
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)

    watched = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    return {sig: signal.signal(sig, forward_shutdown) for sig in watched}


def _read_output(stream: BinaryIO, output_queue: Queue[str | None]) -> None:
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    while chunk := stream.read(4096):
        output = decoder.decode(chunk)
        if output:
            output_queue.put(output)
    final_output = decoder.decode(b"", final=True)
    if final_output:
        output_queue.put(final_output)
    output_queue.put(None)


def _write_output(output: str) -> None:
    sys.stdout.write(output)
    sys.stdout.flush()


def _append_output_tail(output_tail: deque[str], partial_output: str, output: str) -> str:
    """Keep completed output lines plus a bounded in-progress line for diagnostics."""
    lines = (partial_output + output).split("\n")
    for line in lines[:-1]:
        output_tail.append(line.removesuffix("\r"))
    return lines[-1][-OUTPUT_PARTIAL_LINE_CHARS:]


def _drain_output(output_queue: Queue[str | None], output_tail: deque[str], partial_output: str) -> None:
    while True:
        try:
            output = output_queue.get_nowait()
        except Empty:
            return
        if output is None:
            continue
        _write_output(output)
        partial_output = _append_output_tail(output_tail, partial_output, output)


def _fail_no_progress(
    *,
    process: subprocess.Popen[bytes],
    config: WatchdogConfig,
    idle_for: float,
    output_tail: deque[str],
    partial_output: str,
    output_queue: Queue[str | None],
) -> int:
    stack_dump_tail, partial_output = _request_python_stack_dump(
        process=process,
        output_queue=output_queue,
        output_tail=output_tail,
        partial_output=partial_output,
        grace_seconds=config.stack_dump_grace,
    )
    heartbeat_snapshot = _heartbeat_snapshot(config.heartbeat_dir)
    worker_snapshot = _process_snapshot(process.pid)
    _terminate_process_group(process=process, grace_seconds=config.terminate_grace)
    diagnostic = _build_timeout_diagnostic(
        process=process,
        config=config,
        idle_for=idle_for,
        output_tail=output_tail,
        partial_output=partial_output,
        worker_snapshot=worker_snapshot,
        stack_dump_tail=stack_dump_tail,
        heartbeat_snapshot=heartbeat_snapshot,
    )
    artifact_path = _write_diagnostic_artifact(config.artifact_dir, diagnostic)
    sys.stdout.write(diagnostic)
    sys.stdout.write(f"\nSaved e2e watchdog diagnostic: {artifact_path}\n")
    sys.stdout.flush()
    return WATCHDOG_EXIT_CODE


def _terminate_process_group(*, process: subprocess.Popen[bytes], grace_seconds: float) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=grace_seconds)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    process.wait(timeout=grace_seconds)


def _request_python_stack_dump(
    *,
    process: subprocess.Popen[bytes],
    output_queue: Queue[str | None],
    output_tail: deque[str],
    partial_output: str,
    grace_seconds: float,
) -> tuple[list[str], str]:
    stack_signal = getattr(signal, "SIGUSR2", None)
    if stack_signal is None:
        return ["SIGUSR2 is not available on this platform."], partial_output
    try:
        os.killpg(process.pid, stack_signal)
    except ProcessLookupError:
        return ["The pytest process group exited before stack capture."], partial_output

    stack_tail: deque[str] = deque(maxlen=STACK_DUMP_TAIL_LINES)
    stack_partial = ""
    deadline = time.monotonic() + grace_seconds
    while time.monotonic() < deadline:
        remaining = max(0.01, deadline - time.monotonic())
        try:
            output = output_queue.get(timeout=min(0.05, remaining))
        except Empty:
            continue
        if output is None:
            continue
        _write_output(output)
        partial_output = _append_output_tail(output_tail, partial_output, output)
        stack_partial = _append_output_tail(stack_tail, stack_partial, output)
    if stack_partial:
        stack_tail.append(stack_partial)
    return list(stack_tail) or ["No Python stack dump was captured."], partial_output


def _build_timeout_diagnostic(
    *,
    process: subprocess.Popen[bytes],
    config: WatchdogConfig,
    idle_for: float,
    output_tail: deque[str],
    partial_output: str,
    worker_snapshot: list[str],
    stack_dump_tail: list[str],
    heartbeat_snapshot: list[str],
) -> str:
    command_text = " ".join(config.command)
    sections = [
        "--- E2E no-progress watchdog ---",
        f"No pytest output for {idle_for:.1f}s; failing closed.",
        f"pytest pid: {process.pid}",
        f"command: {command_text}",
        "",
        "--- Pytest output tail ---",
        *_tail_or_placeholder(output_tail, partial_output, "No pytest output was captured."),
        "",
        "--- Python stack dump ---",
        *stack_dump_tail,
        "",
        "--- E2E worker heartbeat ---",
        *heartbeat_snapshot,
        "",
        "--- E2E server log tail ---",
        *_read_log_tail(config.server_log, SERVER_LOG_TAIL_LINES),
        "",
        "--- E2E server process ---",
        *_server_process_diagnostic(config.server_pid_file),
        "",
        "--- Worker diagnostic ---",
        *worker_snapshot,
        "",
    ]
    return "\n".join(sections)


def _write_diagnostic_artifact(artifact_dir: Path, diagnostic: str) -> Path:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = artifact_dir / f"failure-watchdog-{time.time_ns()}.txt"
    artifact_path.write_text(diagnostic, encoding="utf-8")
    return artifact_path


def _tail_or_placeholder(lines: deque[str], partial_output: str, placeholder: str) -> list[str]:
    tail = list(lines)
    if partial_output:
        tail.append(partial_output)
    return tail or [placeholder]


def _read_log_tail(log_path: Path | None, max_lines: int) -> list[str]:
    if log_path is None:
        return ["No server log path was provided."]
    if not log_path.exists():
        return [f"Server log does not exist: {log_path}"]
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[-max_lines:] if lines else ["Server log is empty."]


def _heartbeat_snapshot(heartbeat_dir: Path | None) -> list[str]:
    if heartbeat_dir is None:
        return ["No E2E worker heartbeat directory was provided."]
    if not heartbeat_dir.exists():
        return [f"E2E worker heartbeat directory does not exist: {heartbeat_dir}"]
    snapshot: list[str] = []
    for path in sorted(heartbeat_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except OSError, ValueError:
            snapshot.append(f"{path.name}: unreadable heartbeat")
            continue
        if not isinstance(payload, dict):
            snapshot.append(f"{path.name}: invalid heartbeat payload")
            continue
        heartbeat = cast(dict[str, Any], payload)
        snapshot.append(
            f"{path.stem}: worker_id={heartbeat.get('worker_id', 'unknown')} pid={heartbeat.get('pid', 'unknown')} "
            f"phase={heartbeat.get('phase', 'unknown')} state={heartbeat.get('state', 'unknown')} "
            f"outcome={heartbeat.get('outcome', 'unknown')} nodeid={heartbeat.get('nodeid', 'unknown')}"
        )
    return snapshot or ["No E2E worker heartbeat files were captured."]


def _process_snapshot(pid: int) -> list[str]:
    try:
        completed = subprocess.run(
            ["ps", "-o", "pid,ppid,stat,etime,command", "-g", str(pid)],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return [f"Unable to collect process snapshot: {exc}"]
    snapshot = completed.stdout.strip()
    if snapshot:
        return snapshot.splitlines()
    return [f"No process snapshot available for process group {pid}."]


def _server_process_diagnostic(pid_file: Path | None) -> list[str]:
    """Report the recorded server's attributes so a hang is classifiable as server-side.

    Diagnostic-only by contract: this never signals the server. Stopping the server is
    owned by the task cleanup and the launcher's parent-death supervision.
    """
    if pid_file is None:
        return ["No server pid file was provided."]
    if not pid_file.exists():
        return [f"Server pid file does not exist: {pid_file}"]
    try:
        server_pid = int(pid_file.read_text(encoding="utf-8").strip())
    except OSError, ValueError:
        return [f"Server pid file is unreadable: {pid_file}"]
    return [f"server pid: {server_pid}", *_process_attribute_snapshot(server_pid)]


def _process_attribute_snapshot(pid: int) -> list[str]:
    try:
        completed = subprocess.run(
            ["ps", "-o", "pid,ppid,pgid,stat,%cpu,etime,command", "-p", str(pid)],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return [f"Unable to collect server process snapshot: {exc}"]
    snapshot = completed.stdout.strip()
    if snapshot:
        return snapshot.splitlines()
    return [f"No live process found for server pid {pid}."]


def _monotonic(clock: _MonotonicClock) -> float:
    return clock.monotonic()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run pytest under an E2E no-progress watchdog.")
    parser.add_argument("--server-log", type=Path)
    parser.add_argument("--heartbeat-dir", type=Path)
    parser.add_argument(
        "--server-pid-file",
        type=Path,
        help="Pid file recorded by tests/e2e/server_launcher.py; diagnostic-only, never signaled.",
    )
    parser.add_argument("--artifact-dir", type=Path, default=Path("."))
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=float(os.environ.get("E2E_NO_PROGRESS_TIMEOUT_SECONDS", DEFAULT_NO_PROGRESS_TIMEOUT_SECONDS)),
    )
    parser.add_argument(
        "--terminate-grace-seconds",
        type=float,
        default=DEFAULT_TERMINATE_GRACE_SECONDS,
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("missing command after --")

    return run_with_watchdog(
        WatchdogConfig(
            command=command,
            heartbeat_dir=args.heartbeat_dir,
            no_progress_timeout=args.timeout_seconds,
            terminate_grace=args.terminate_grace_seconds,
            server_log=args.server_log,
            server_pid_file=args.server_pid_file,
            artifact_dir=args.artifact_dir,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
