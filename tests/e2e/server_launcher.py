"""E2E server launch wrapper keeping the application server subordinate to the task shell.

Ownership boundary (see docs/cross-cutting/test.e2e.md "Operations"):

- This wrapper owns parent-death supervision of the E2E application server. The server
  child receives SIGTERM when this wrapper exits for any reason, and this wrapper exits
  when its own parent (the E2E task shell) disappears. The parent watch uses the Linux
  parent-death signal (``PR_SET_PDEATHSIG``) where available, with a parent-pid polling
  backstop that also covers the signal-arming race and environments without
  ``PR_SET_PDEATHSIG``. Either mechanism satisfies the same contract: a task shell that
  dies without running its traps (e.g. SIGKILL) still cannot orphan the server.
- ``tests/e2e/run_e2e.sh`` (invoked from ``taskfiles/Taskfile.test.yml``) owns
  normal-exit and signal cleanup (SIGTERM, then SIGKILL after a grace period via
  ``tests/e2e/e2e_cleanup.sh``) and the test database teardown.
- ``tests/e2e/watchdog.py`` owns only pytest no-progress detection and stopping the
  pytest process group; it never manages this server's lifecycle.

Inputs are intentionally minimal: the command to run, the pid file, the server log
file, and a termination grace period. This is not a general-purpose process manager;
it exists so one failure boundary (the E2E task shell) cannot leak a server process.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from types import FrameType

PR_SET_PDEATHSIG = 1
DEFAULT_TERMINATE_GRACE_SECONDS = 10.0
PARENT_POLL_INTERVAL_SECONDS = 0.2
# 128 + SIGTERM: parent loss is reported as a termination-style exit, matching the
# convention the task cleanup traps use for INT/TERM/HUP.
PARENT_DEATH_EXIT_CODE = 143
# Test-only escape hatch: force the portable parent-pid polling backstop so the
# non-signal supervision path is regression-tested on Linux CI hosts as well.
DISABLE_PDEATHSIG_ENV = "E2E_LAUNCHER_DISABLE_PDEATHSIG"


def _parent_death_signal_available() -> bool:
    return sys.platform == "linux" and os.environ.get(DISABLE_PDEATHSIG_ENV) != "1"


def _set_parent_death_signal(sig: int) -> bool:
    """Arm ``PR_SET_PDEATHSIG`` for the calling process.

    Returns True when the kernel will deliver ``sig`` to this process when its parent
    dies. Returns False (and the caller falls back to parent-pid polling) on non-Linux
    platforms, when the test-only disable knob is set, or when prctl is unavailable.
    """
    if not _parent_death_signal_available():
        return False
    try:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
    except OSError:
        return False
    return int(libc.prctl(PR_SET_PDEATHSIG, sig, 0, 0, 0)) == 0


def _make_child_preexec(wrapper_pid: int) -> Callable[[], None] | None:
    """Build the pre-exec hook that arms the parent-death signal on the server child.

    The child must receive SIGTERM when this wrapper dies for any reason, including
    SIGKILL, so the arming happens after fork and before exec. The ppid re-check closes
    the fork-to-prctl race: if the wrapper already died, exit instead of arming a signal
    against a new (reparented) parent that will never die.
    """
    if not _parent_death_signal_available():
        return None

    def _preexec() -> None:
        if not _set_parent_death_signal(signal.SIGTERM):
            return
        if os.getppid() != wrapper_pid:
            os._exit(127)

    return _preexec


def _write_pid_file(pid_file: Path, pid: int) -> None:
    """Atomically record the server pid so cleanup never reads a torn pid file."""
    tmp_path = pid_file.with_name(pid_file.name + ".tmp")
    tmp_path.write_text(f"{pid}\n", encoding="ascii")
    os.replace(tmp_path, pid_file)


def _terminate_child(child: subprocess.Popen[bytes], grace_seconds: float) -> None:
    """Stop the server child: SIGTERM first, SIGKILL if it outlives the grace period."""
    if child.poll() is not None:
        return
    try:
        child.terminate()
    except ProcessLookupError:
        return
    try:
        child.wait(timeout=grace_seconds)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        child.kill()
    except ProcessLookupError:
        return
    try:
        child.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        # Nothing more this wrapper can do; the task cleanup's own SIGKILL fallback
        # and the OS reap are the remaining backstops.
        pass


def supervise(child: subprocess.Popen[bytes], *, original_parent: int, grace_seconds: float) -> int:
    """Block until the child exits, the parent disappears, or shutdown is requested.

    Returns the child's exit status on natural exit, or a termination-style code
    (128 + signal) when this wrapper had to stop the child itself.
    """
    requested_signals: list[int] = []
    shutdown_requested = threading.Event()

    def request_shutdown(signum: int, frame: FrameType | None) -> None:
        del frame
        requested_signals.append(signum)
        shutdown_requested.set()

    previous_handlers = {
        sig: signal.signal(sig, request_shutdown) for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    }
    try:
        while True:
            if shutdown_requested.is_set():
                _terminate_child(child, grace_seconds)
                return 128 + requested_signals[0]
            status = child.poll()
            if status is not None:
                return status
            if os.getppid() != original_parent:
                # Parent vanished without running its cleanup traps. Polling is the
                # backstop for the parent-death signal and the sole mechanism where
                # PR_SET_PDEATHSIG is unavailable.
                _terminate_child(child, grace_seconds)
                return PARENT_DEATH_EXIT_CODE
            shutdown_requested.wait(PARENT_POLL_INTERVAL_SECONDS)
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)
        # Never leave the server behind, whatever unwound this supervisor.
        if child.poll() is None:
            _terminate_child(child, grace_seconds)


def launch(command: Sequence[str], *, pid_file: Path, log_file: Path, grace_seconds: float) -> int:
    """Start the server under supervision and return the wrapper's exit code."""
    original_parent = os.getppid()
    _set_parent_death_signal(signal.SIGTERM)
    if os.getppid() != original_parent:
        # Parent died before the death signal was armed; there is nobody to serve.
        return PARENT_DEATH_EXIT_CODE

    try:
        log_stream = log_file.open("ab")
    except OSError as exc:
        print(f"e2e server launcher: cannot open log file {log_file}: {exc}", file=sys.stderr)
        return 1
    try:
        child = subprocess.Popen(
            list(command),
            stdout=log_stream,
            stderr=subprocess.STDOUT,
            preexec_fn=_make_child_preexec(os.getpid()),
        )
    except OSError as exc:
        print(f"e2e server launcher: failed to start server command: {exc}", file=sys.stderr)
        return 1
    finally:
        # The child inherited the descriptor; the wrapper must not hold it open.
        log_stream.close()

    try:
        _write_pid_file(pid_file, child.pid)
    except OSError as exc:
        print(f"e2e server launcher: cannot write pid file {pid_file}: {exc}", file=sys.stderr)
        _terminate_child(child, grace_seconds)
        return 1

    return supervise(child, original_parent=original_parent, grace_seconds=grace_seconds)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the E2E application server subordinate to the calling shell.")
    parser.add_argument("--pid-file", type=Path, required=True, help="Receives the actual server pid, atomically.")
    parser.add_argument("--log-file", type=Path, required=True, help="Receives the server's stdout and stderr.")
    parser.add_argument(
        "--terminate-grace-seconds",
        type=float,
        default=DEFAULT_TERMINATE_GRACE_SECONDS,
        help="How long to wait after SIGTERM before escalating to SIGKILL.",
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("missing command after --")

    return launch(
        command,
        pid_file=args.pid_file,
        log_file=args.log_file,
        grace_seconds=args.terminate_grace_seconds,
    )


if __name__ == "__main__":
    raise SystemExit(main())
