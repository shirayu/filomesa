"""Regression tests for browser-level E2E diagnostics."""

from types import SimpleNamespace

import pytest

from tests.e2e.browser_diagnostics import BrowserDiagnosticRecorder, BrowserDiagnosticsMonitor


class _EventTarget:
    def __init__(self) -> None:
        self.handlers: dict[str, list[object]] = {}

    def on(self, event: str, handler: object) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: object) -> None:
        self.handlers[event].remove(handler)

    def emit(self, event: str, *args: object) -> None:
        for handler in tuple(self.handlers.get(event, [])):
            handler(*args)  # type: ignore[operator]


class _FakePage(_EventTarget):
    pass


class _FakeSession:
    def __init__(self) -> None:
        self.rates: list[float] = []
        self.detach_count = 0

    def send(self, command: str, params: dict[str, float]) -> None:
        assert command == "Emulation.setCPUThrottlingRate"
        self.rates.append(params["rate"])

    def detach(self) -> None:
        self.detach_count += 1


class _FakeContext(_EventTarget):
    def __init__(self) -> None:
        super().__init__()
        self.pages: list[_FakePage] = []
        self.sessions: list[_FakeSession] = []

    def new_page(self) -> _FakePage:
        page = _FakePage()
        self.pages.append(page)
        self.emit("page", page)
        return page

    def new_cdp_session(self, _: _FakePage) -> _FakeSession:
        session = _FakeSession()
        self.sessions.append(session)
        return session


def test_page_crash_is_recorded_as_a_blocking_diagnostic() -> None:
    recorder = BrowserDiagnosticRecorder()

    recorder.record_page_crash(SimpleNamespace())  # pyright: ignore[reportArgumentType] - unit test stand-in for the Playwright page event payload

    assert recorder.page_crashes == ["browser page crashed"]


def test_expected_navigation_fetch_abort_is_ignored() -> None:
    recorder = BrowserDiagnosticRecorder()

    recorder.record_console_error(
        SimpleNamespace(type="error", text="Failed to fetch models: TypeError: Failed to fetch")  # pyright: ignore[reportArgumentType] - unit test stand-in for the Playwright console event payload
    )

    assert recorder.failures == []


def test_unexpected_console_error_is_recorded() -> None:
    recorder = BrowserDiagnosticRecorder()

    recorder.record_console_error(SimpleNamespace(type="error", text="unexpected error"))  # pyright: ignore[reportArgumentType] - unit test stand-in for the Playwright console event payload

    assert recorder.failures == ["browser console error: unexpected error"]


def test_server_error_and_page_error_are_recorded() -> None:
    recorder = BrowserDiagnosticRecorder()

    recorder.record_page_error(RuntimeError("uncaught"))
    recorder.record_server_500(SimpleNamespace(status=500, request=SimpleNamespace(method="GET"), url="/health"))  # pyright: ignore[reportArgumentType] - unit test stand-in for the Playwright response event payload

    assert recorder.failures == [
        "browser page error: uncaught",
        "server 500 response: GET /health",
    ]


def test_new_context_pages_are_diagnosed_throttled_and_closed_once() -> None:
    context = _FakeContext()
    monitor = BrowserDiagnosticsMonitor(context, cpu_throttle_rate=4.0)  # pyright: ignore[reportArgumentType] - event fake covers the Playwright context surface

    context.new_page()
    context.new_page()

    assert [session.rates for session in context.sessions] == [[4.0], [4.0]]

    assert monitor.close() == []
    assert [session.detach_count for session in context.sessions] == [1, 1]


def test_new_page_crash_reaches_diagnostic_failure_verdict() -> None:
    context = _FakeContext()
    monitor = BrowserDiagnosticsMonitor(context)  # pyright: ignore[reportArgumentType] - event fake covers the Playwright context surface

    added_page = context.new_page()
    added_page.emit("crash", added_page)

    with pytest.raises(AssertionError, match="browser page crashed"):
        monitor.assert_clean(include_failures=False)
    assert monitor.close() == []


def test_new_context_pages_do_not_create_cdp_sessions_without_cpu_rate() -> None:
    context = _FakeContext()
    monitor = BrowserDiagnosticsMonitor(context)  # pyright: ignore[reportArgumentType] - event fake covers the Playwright context surface

    context.new_page()

    assert context.sessions == []
    assert monitor.close() == []
