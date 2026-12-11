"""Runtime helpers for the server start command."""

from __future__ import annotations

import signal
from collections.abc import Generator
from contextlib import contextmanager

from filomesa.infrastructure.console import RichConsole, rich_console
from filomesa.presentation.cli.startup_failure_output import print_bind_startup_report


@contextmanager
def suppress_uvicorn_signal_reraise() -> Generator[None]:
    """Let the server supervisor translate graceful signal shutdown into its exit code."""

    def absorb(signum: int, frame: object) -> None:
        del signum, frame

    previous_handlers = {sig: signal.signal(sig, absorb) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        yield
    finally:
        for sig, previous_handler in previous_handlers.items():
            signal.signal(sig, previous_handler)


def exit_ok_from_supervisor(app: object) -> bool:
    """Translate the closed runtime supervisor state into the command result."""
    state = getattr(app, "state", None)
    supervisor = getattr(state, "runtime_supervisor_state", None) if state is not None else None
    exit_code = supervisor.exit_code if supervisor is not None else None
    return exit_code == 0 if exit_code is not None else False


def handle_uvicorn_error(host: str, port: int, error: OSError, *, console: RichConsole = rich_console) -> bool:
    """Render bind failures without exposing the underlying server traceback."""
    message = str(error).lower()
    if "address already in use" in message or "permission denied" in message:
        del host, port
        print_bind_startup_report(console)
        return False
    raise error
