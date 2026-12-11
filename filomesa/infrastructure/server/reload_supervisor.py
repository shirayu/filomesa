"""Uvicorn reload supervision with fail-closed worker startup results."""

from __future__ import annotations

import logging
import signal
from collections.abc import Callable
from pathlib import Path
from socket import socket
from types import FrameType

from uvicorn.config import STARTUP_FAILURE, Config
from uvicorn.server import Server
from uvicorn.supervisors import ChangeReload
from uvicorn.supervisors.basereload import HANDLED_SIGNALS
from uvicorn.supervisors.multiprocess import Process

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupFailureKind,
    StartupMessageKey,
    build_expected_startup_report,
    startup_report_log_fields,
)

logger = logging.getLogger("uvicorn.error")

type SignalHandler = Callable[[int, FrameType | None], object] | int | None


class StartupAwareReload(ChangeReload):
    """Stop the reload parent when a worker cannot reach serving readiness."""

    exit_code = 0

    def __init__(
        self,
        config: Config,
        target: Callable[[list[socket] | None], None],
        sockets: list[socket],
    ) -> None:
        super().__init__(config, target, sockets)
        self.exit_code = 0
        self.process: Process | None = None
        self._previous_signal_handlers: dict[int, SignalHandler] = {}

    def run(self) -> None:
        try:
            self.startup()
            if self.should_exit.is_set():
                return
            for changes in self:
                if changes:
                    logger.warning(
                        "%s detected changes in %s. Reloading...",
                        self.reloader_name,
                        ", ".join(str(path) for path in changes),
                    )
                    self.restart()
        finally:
            self.shutdown()

    def startup(self) -> None:
        for sig in HANDLED_SIGNALS:
            self._previous_signal_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, self.signal_handler)

        self.process = Process(self.config, self.sockets)
        self.process.start()
        if self.process.wait_until_ready(self.config.timeout_worker_healthcheck, self.should_exit):
            return

        if not self.should_exit.is_set():
            self._mark_failed(self.process.exitcode)
        self._kill_process(self.process)
        self.should_exit.set()

    def restart(self) -> None:
        replacement = Process(self.config, self.sockets)
        replacement.start()
        if not replacement.wait_until_ready(self.config.timeout_worker_healthcheck, self.should_exit):
            if not self.should_exit.is_set():
                self._mark_failed(replacement.exitcode)
            self._kill_process(replacement)
            self.should_exit.set()
            return

        current = self.process
        if current is not None:
            current.terminate()
            current.join()
        self.process = replacement

    def __next__(self) -> list[Path] | None:
        if self.should_exit.is_set():
            return super().__next__()
        process = self.process
        if process is not None and not process.is_alive(self.config.timeout_worker_healthcheck):
            self._mark_failed(process.exitcode)
            self.should_exit.set()
            return super().__next__()
        return super().__next__()

    def shutdown(self) -> None:
        process = self.process
        if process is not None:
            if process.exitcode is None:
                process.terminate()
            process.join()

        for sock in self.sockets:
            sock.close()

        for sig, previous_handler in self._previous_signal_handlers.items():
            signal.signal(sig, previous_handler)
        self._previous_signal_handlers.clear()

    def _mark_failed(self, exitcode: int | None) -> None:
        self.exit_code = 1
        if exitcode == STARTUP_FAILURE:
            logger.error("Reload worker failed during startup; stopping the reload parent.")
        else:
            logger.error("Reload worker exited before becoming ready (exitcode=%s).", exitcode)

    @staticmethod
    def _kill_process(process: Process) -> None:
        if process.exitcode is None:
            process.kill()
        process.join()


def run_reload_server(
    *,
    app_import: str,
    host: str,
    port: int,
    log_level: str,
) -> bool:
    """Run Uvicorn reload and return failure when its worker startup fails."""
    config = Config(
        app_import,
        factory=True,
        host=host,
        port=port,
        reload=True,
        log_level=log_level,
        log_config=None,
        access_log=True,
    )
    server = Server(config=config)
    try:
        sock = config.bind_socket()
    except SystemExit as error:
        if error.code == STARTUP_FAILURE:
            report = build_expected_startup_report(
                kind=StartupFailureKind.BIND,
                error_code=ServerErrorCode.CONFIGURATION_ERROR,
                message_key=StartupMessageKey.BIND,
                check_id=StartupCheckId.BIND,
            )
            logger.error("Backend startup failed", extra={"startup_report": startup_report_log_fields(report)})
            return False
        raise

    supervisor = StartupAwareReload(config, target=server.run, sockets=[sock])
    supervisor.run()
    return supervisor.exit_code == 0
