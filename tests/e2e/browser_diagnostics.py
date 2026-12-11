"""Browser-level diagnostics shared by the E2E page fixture."""

import os
from collections.abc import Callable

from playwright.sync_api import BrowserContext, CDPSession, ConsoleMessage, Page, Response

CPU_THROTTLE_RATE_ENV = "E2E_CPU_THROTTLE_RATE"


def configured_cpu_throttle_rate() -> float | None:
    """Read and validate the optional Chromium CPU throttle rate."""
    raw_rate = os.environ.get(CPU_THROTTLE_RATE_ENV)
    if raw_rate is None or not raw_rate.strip():
        return None
    try:
        rate = float(raw_rate)
    except ValueError as error:
        raise ValueError(f"{CPU_THROTTLE_RATE_ENV} must be a positive number") from error
    if rate <= 0:
        raise ValueError(f"{CPU_THROTTLE_RATE_ENV} must be a positive number")
    return rate


class BrowserDiagnosticRecorder:
    """Collect browser failures while keeping page-fixture wiring small."""

    _CONTROLLED_FETCH_ABORT_PREFIXES = (
        "Failed to fetch models:",
        "Failed to load user settings:",
        "Failed to fetch user settings:",
        "Running models SSE error:",
    )

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.page_crashes: list[str] = []

    def record_console_error(self, message: ConsoleMessage) -> None:
        if message.type != "error":
            return
        if (
            message.text.startswith(self._CONTROLLED_FETCH_ABORT_PREFIXES)
            and "TypeError: Failed to fetch" in message.text
        ):
            return
        self.failures.append(f"browser console error: {message.text}")

    def record_page_error(self, error: BaseException) -> None:
        self.failures.append(f"browser page error: {error}")

    def record_page_crash(self, _: Page) -> None:
        self.page_crashes.append("browser page crashed")

    def record_server_500(self, response: Response) -> None:
        if response.status == 500:
            self.failures.append(f"server 500 response: {response.request.method} {response.url}")


class BrowserDiagnosticsMonitor:
    """Register diagnostics and optional CPU throttling for every context page."""

    def __init__(
        self,
        context: BrowserContext,
        *,
        recorder: BrowserDiagnosticRecorder | None = None,
        cpu_throttle_rate: float | None = None,
        new_cdp_session: Callable[[Page], CDPSession] | None = None,
    ) -> None:
        self.context = context
        self.recorder = recorder or BrowserDiagnosticRecorder()
        self.cpu_throttle_rate = cpu_throttle_rate
        self.new_cdp_session = new_cdp_session
        if self.new_cdp_session is None and cpu_throttle_rate is not None:
            self.new_cdp_session = context.new_cdp_session
        self._pages: dict[int, tuple[Page, CDPSession | None]] = {}
        self._close_handlers: dict[int, Callable[[Page], None]] = {}
        self.cleanup_errors: list[BaseException] = []
        self._closed = False
        self.context.on("page", self.register_page)
        for page in context.pages:
            self.register_page(page)

    def register_page(self, page: Page) -> None:
        """Attach diagnostics and CDP once, including pages created later."""
        key = id(page)
        if key in self._pages:
            return

        session: CDPSession | None = None
        if self.cpu_throttle_rate is not None:
            try:
                if self.new_cdp_session is None:
                    raise RuntimeError("CDP session creation is unavailable")
                session = self.new_cdp_session(page)
                session.send(  # pyright: ignore[reportUnknownMemberType] - CDP uses untyped command dictionaries
                    "Emulation.setCPUThrottlingRate",
                    {"rate": self.cpu_throttle_rate},
                )
            except BaseException:
                if session is not None:
                    try:
                        session.detach()
                    except BaseException as error:
                        self.cleanup_errors.append(error)
                raise

        self._pages[key] = (page, session)
        page.on("console", self.recorder.record_console_error)
        page.on("pageerror", self.recorder.record_page_error)
        page.on("crash", self.recorder.record_page_crash)
        page.on("response", self.recorder.record_server_500)

        def close_handler(_: Page) -> None:
            registered = self._pages.get(key)
            if registered is not None:
                # Playwright emits page.close after its CDP target is gone, so
                # the browser has already detached this session.
                self._pages[key] = (registered[0], None)

        self._close_handlers[key] = close_handler
        page.on("close", close_handler)

    def _detach_page(self, key: int) -> None:
        registered = self._pages.get(key)
        if registered is None:
            return
        _, session = registered
        if session is not None:
            try:
                session.detach()
            except BaseException as error:
                self.cleanup_errors.append(error)
            self._pages[key] = (registered[0], None)

    def close(self) -> list[BaseException]:
        """Remove listeners and detach sessions after context pages are closed."""
        if self._closed:
            return self.cleanup_errors.copy()
        self._closed = True
        self.context.remove_listener("page", self.register_page)
        for key, (page, session) in tuple(self._pages.items()):
            for event, handler in (
                ("console", self.recorder.record_console_error),
                ("pageerror", self.recorder.record_page_error),
                ("crash", self.recorder.record_page_crash),
                ("response", self.recorder.record_server_500),
            ):
                try:
                    page.remove_listener(event, handler)
                except BaseException as error:
                    self.cleanup_errors.append(error)
            if session is not None:
                self._detach_page(key)
            try:
                page.remove_listener("close", self._close_handlers[key])
            except AttributeError, KeyError:
                pass
            except BaseException as error:
                self.cleanup_errors.append(error)
        self._close_handlers.clear()
        return self.cleanup_errors.copy()

    def assert_clean(self, *, include_failures: bool) -> None:
        if self.recorder.page_crashes:
            raise AssertionError("; ".join(self.recorder.page_crashes))
        if include_failures and self.recorder.failures:
            raise AssertionError("; ".join(self.recorder.failures))
