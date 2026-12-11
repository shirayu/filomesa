"""Regression tests for revision harness resource cleanup."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.multi_tab import revision_scenario_harness, revision_scenario_lifecycle
from tests.e2e.multi_tab.revision_scenario_harness import (
    BarrierPhase,
    ResourceLifecycleReceipt,
    RevisionRequestBarrier,
    RevisionScenarioContext,
    RevisionScenarioDiagnostics,
    ScenarioSetupPhase,
    begin_revision_scenario,
    end_revision_scenario,
)


class _StubResponse:
    status = 200

    def text(self) -> str:
        return "ok"


class _StubMetadataResponse:
    ok = True

    def __init__(self, revision: int) -> None:
        self._revision = revision

    def text(self) -> str:
        return "ok"

    def json(self) -> dict[str, int]:
        return {"revision": self._revision}


class _StubRequest:
    def __init__(self, *, metadata_revision: int = 1) -> None:
        self.delete_calls: list[tuple[str, dict[str, str]]] = []
        self.get_calls: list[tuple[str, dict[str, str]]] = []
        self.metadata_revision = metadata_revision

    def delete(self, url: str, *, headers: dict[str, str]) -> _StubResponse:
        self.delete_calls.append((url, headers))
        return _StubResponse()

    def get(self, url: str, *, headers: dict[str, str]) -> _StubMetadataResponse:
        self.get_calls.append((url, headers))
        return _StubMetadataResponse(self.metadata_revision)


class _StubPage:
    def __init__(self, *, close_failures: int = 0) -> None:
        self.closed = False
        self.calls: list[str] = []
        self.request = _StubRequest()
        self.url = "http://frontend.test/"
        self.close_failures = close_failures
        self.unroute_fails = False
        self.listener_fails = False
        self.context: _StubBrowserContext | None = None

    def on(self, *_args: Any, **_kwargs: Any) -> None:
        self.calls.append("on")

    def route(self, *_args: Any, **_kwargs: Any) -> None:
        self.calls.append("route")

    def goto(self, *_args: Any, **_kwargs: Any) -> None:
        self.calls.append("goto")

    def unroute(self, *_args: Any, **_kwargs: Any) -> None:
        self.calls.append("unroute")
        if getattr(self, "unroute_fails", False):
            raise RuntimeError("unroute failed")

    def remove_listener(self, event: str, *_args: Any, **_kwargs: Any) -> None:
        self.calls.append("remove_listener")
        if event == "request" and getattr(self, "listener_fails", False):
            raise RuntimeError("listener removal failed")

    def is_closed(self) -> bool:
        return self.closed

    def close(self) -> None:
        if self.close_failures:
            self.close_failures -= 1
            self.calls.append("close-failed")
            raise RuntimeError("page close failed")
        self.closed = True
        self.calls.append("close")


class _StubBrowserContext:
    def __init__(self) -> None:
        self.pages: list[_StubPage] = []
        self.closed = False
        self.handlers: dict[str, list[Any]] = {}

    def on(self, event: str, handler: Any) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: Any) -> None:
        self.handlers[event].remove(handler)

    def new_page(self) -> _StubPage:
        page = _StubPage()
        page.context = self
        self.pages.append(page)
        for handler in tuple(self.handlers.get("page", [])):
            handler(page)
        return page

    def close(self) -> None:
        self.closed = True

    def cookies(self) -> list[dict[str, str]]:
        return [{"name": "filomesa_csrf_token", "value": "csrf"}]


class _StubBrowser:
    def __init__(self) -> None:
        self.context = _StubBrowserContext()

    def new_context(self) -> _StubBrowserContext:
        return self.context


class _StubRoute:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.continue_calls = 0

    def continue_(self) -> None:
        self.continue_calls += 1
        if self.fail:
            raise RuntimeError("route continuation failed")


def test_new_barrier_starts_installed() -> None:
    barrier = RevisionRequestBarrier(_StubPage(), uuid4(), scenario_id="test-scenario")  # pyright: ignore[reportArgumentType]  # stub page exercises barrier state

    assert barrier.phase is BarrierPhase.INSTALLED


def test_barrier_cleanup_continues_after_route_failure() -> None:
    page = _StubPage()
    barrier = RevisionRequestBarrier(page, uuid4(), scenario_id="test-scenario")  # pyright: ignore[reportArgumentType]  # stub page exercises barrier cleanup
    failed_route = _StubRoute(fail=True)
    healthy_route = _StubRoute()
    barrier.arm()
    barrier._hold_runtime_history(failed_route)  # pyright: ignore[reportArgumentType,reportPrivateUsage]  # stub route exercises callback acquisition
    barrier._hold_runtime_history(healthy_route)  # pyright: ignore[reportArgumentType,reportPrivateUsage]  # stub route exercises callback acquisition

    with pytest.raises(RuntimeError, match="route continuation failed"):
        with barrier.install():
            pass

    assert failed_route.continue_calls == 1
    assert healthy_route.continue_calls == 1
    assert page.calls[-2:] == ["unroute", "remove_listener"]
    assert barrier.held_route_count == 1
    assert barrier.phase is BarrierPhase.CLEANUP_FAILED
    assert "unreleased_resources=held-route-1" in barrier.diagnostic()


def test_barrier_retry_preserves_route_identity_after_partial_release() -> None:
    page = _StubPage()
    barrier = RevisionRequestBarrier(page, uuid4(), scenario_id="test-scenario")  # pyright: ignore[reportArgumentType]  # stub page exercises barrier cleanup
    healthy_route = _StubRoute()
    failed_route = _StubRoute(fail=True)
    barrier.arm()
    barrier._hold_runtime_history(healthy_route)  # pyright: ignore[reportArgumentType,reportPrivateUsage]  # stub route exercises callback acquisition
    barrier._hold_runtime_history(failed_route)  # pyright: ignore[reportArgumentType,reportPrivateUsage]  # stub route exercises callback acquisition

    with pytest.raises(RuntimeError, match="route continuation failed"):
        with barrier.install():
            pass

    failed_route.fail = False
    assert barrier.cleanup() == []
    diagnostic = barrier.diagnostic()
    assert "unreleased_resources=none" in diagnostic
    assert "unexpected_cleaned_resources=none" in diagnostic


def test_barrier_cleanup_retries_route_and_listener_failures() -> None:
    page = _StubPage()
    page.unroute_fails = True
    page.listener_fails = True
    barrier = RevisionRequestBarrier(page, uuid4(), scenario_id="test-scenario")  # pyright: ignore[reportArgumentType]  # stub page exercises barrier cleanup

    with pytest.raises(RuntimeError, match="unroute failed"):
        with barrier.install():
            pass

    assert page.calls[-2:] == ["unroute", "remove_listener"]
    assert barrier.phase is BarrierPhase.CLEANUP_FAILED
    page.unroute_fails = False
    page.listener_fails = False
    assert barrier.cleanup() == []
    assert "unreleased_resources=none" in barrier.diagnostic()


def test_receipt_rejects_cleaning_an_unacquired_resource() -> None:
    receipt = ResourceLifecycleReceipt()

    receipt.clean("tab-a")

    assert "unexpected_cleaned_resources=tab-a" in receipt.diagnostic()


def test_setup_failure_closes_acquired_context_and_records_receipt(monkeypatch: pytest.MonkeyPatch) -> None:
    browser = _StubBrowser()
    diagnostics = RevisionScenarioDiagnostics("test-node")

    def fail_prepare_page(_page: _StubPage) -> _StubPage:
        raise RuntimeError("setup failed")

    monkeypatch.setattr(revision_scenario_harness, "prepare_page", fail_prepare_page)

    with pytest.raises(RuntimeError, match="setup failed"):
        begin_revision_scenario(
            browser,  # pyright: ignore[reportArgumentType]  # stub browser exercises setup cleanup
            "http://frontend",
            {},
            object(),  # pyright: ignore[reportArgumentType]  # provider is not reached after setup failure
            "setup failure",
            scenario_id="setup-failure",
            diagnostics=diagnostics,
        )

    assert all(page.closed for page in browser.context.pages)
    assert browser.context.closed
    assert diagnostics.setup_phase is ScenarioSetupPhase.CONTEXT_CREATED
    assert diagnostics.setup_failed
    diagnostic = diagnostics.diagnostic()
    assert "scenario=setup-failure" in diagnostic
    assert "barrier_phase=not-created" in diagnostic
    assert "unreleased_resources=none" in diagnostic


@pytest.mark.parametrize("failure_phase", ["authentication", "model", "session"])
def test_setup_failure_matrix_closes_resources_at_each_setup_boundary(
    monkeypatch: pytest.MonkeyPatch,
    failure_phase: str,
) -> None:
    browser = _StubBrowser()
    diagnostics = RevisionScenarioDiagnostics(f"test-node-{failure_phase}")

    def prepare(page: _StubPage) -> _StubPage:
        return page

    monkeypatch.setattr(revision_scenario_harness, "prepare_page", prepare)

    def login(*_args: object) -> None:
        if failure_phase == "authentication":
            raise RuntimeError("authentication failed")

    def select_model(*_args: object) -> None:
        if failure_phase == "model":
            raise RuntimeError("model selection failed")

    def create(*_args: object) -> tuple[SessionId, int]:
        raise RuntimeError("session creation failed")

    monkeypatch.setattr(revision_scenario_harness, "login_fresh_as_user", login)
    monkeypatch.setattr(revision_scenario_harness, "ensure_model_selected", select_model)
    if failure_phase == "session":
        monkeypatch.setattr(revision_scenario_harness, "create_session", create)

    class _StubProvider:
        wire_model_id = "mock"

    expected_phase = {
        "authentication": ScenarioSetupPhase.TAB_A_CREATED,
        "model": ScenarioSetupPhase.AUTHENTICATED,
        "session": ScenarioSetupPhase.MODEL_SELECTED,
    }[failure_phase]

    with pytest.raises(RuntimeError, match=failure_phase if failure_phase != "model" else "model selection"):
        begin_revision_scenario(
            browser,  # pyright: ignore[reportArgumentType]  # stub browser exercises setup cleanup
            "http://frontend",
            {},
            _StubProvider(),  # pyright: ignore[reportArgumentType]  # stub provider exercises setup cleanup
            "setup failure",
            scenario_id=f"setup-{failure_phase}",
            diagnostics=diagnostics,
        )

    assert diagnostics.setup_phase is expected_phase
    assert diagnostics.setup_failed
    assert set(diagnostics.lifecycle_receipt.acquired) == {"browser-context", "tab-a"}
    assert set(diagnostics.lifecycle_receipt.cleaned) == {"browser-context", "tab-a"}
    assert diagnostics.lifecycle_receipt.cleanup_errors == []
    assert "unreleased_resources=none" in diagnostics.lifecycle_receipt.diagnostic()
    assert "unexpected_cleaned_resources=none" in diagnostics.lifecycle_receipt.diagnostic()


def test_setup_failure_deletes_session_and_closes_tab_acquired_before_prepare(monkeypatch: pytest.MonkeyPatch) -> None:
    browser = _StubBrowser()
    diagnostics = RevisionScenarioDiagnostics("test-node")
    prepare_calls = 0
    session_id = uuid4()

    def fail_tab_b_prepare(page: _StubPage) -> _StubPage:
        nonlocal prepare_calls
        prepare_calls += 1
        if prepare_calls == 2:
            raise RuntimeError("tab B setup failed")
        return page

    monkeypatch.setattr(revision_scenario_harness, "prepare_page", fail_tab_b_prepare)

    def no_login(*_args: object) -> None:
        return

    def no_model_selection(*_args: object) -> None:
        return

    def fake_create_session(*_args: object) -> tuple[SessionId, int]:
        return session_id, 1

    def fake_csrf_headers(_page: object) -> dict[str, str]:
        return {}

    monkeypatch.setattr(revision_scenario_harness, "login_fresh_as_user", no_login)
    monkeypatch.setattr(revision_scenario_harness, "ensure_model_selected", no_model_selection)
    monkeypatch.setattr(revision_scenario_harness, "create_session", fake_create_session)
    monkeypatch.setattr(revision_scenario_lifecycle, "get_page_csrf_headers", fake_csrf_headers)

    class _StubProvider:
        wire_model_id = "mock"

    with pytest.raises(RuntimeError, match="tab B setup failed"):
        begin_revision_scenario(
            browser,  # pyright: ignore[reportArgumentType]  # stub browser exercises setup cleanup
            "http://frontend",
            {},
            _StubProvider(),  # pyright: ignore[reportArgumentType]  # stub provider exercises setup cleanup
            "setup failure",
            scenario_id="session-setup-failure",
            diagnostics=diagnostics,
        )

    assert len(browser.context.pages) == 2
    assert all(page.closed for page in browser.context.pages)
    assert (
        browser.context.pages[0].request.delete_calls[0][0].endswith(f"/api/sessions/{session_id}?expected_revision=1")
    )
    assert "session" in diagnostics.lifecycle_receipt.cleaned
    assert "unexpected_cleaned_resources=none" in diagnostics.lifecycle_receipt.diagnostic()


def test_end_revision_scenario_deletes_with_latest_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cleanup must fetch the current revision instead of the stale setup-time revision.

    A scenario's mutations (sending a message, updating a title) advance the session
    revision after ``begin_revision_scenario`` captured its initial value. Deleting with
    that stale ``context.revision`` 409s against the real backend; regressed to always
    fetching the latest revision before the cleanup delete.
    """
    browser = _StubBrowser()
    tab_a = browser.context.new_page()
    tab_b = browser.context.new_page()
    tab_a.request.metadata_revision = 6
    receipt = ResourceLifecycleReceipt()
    for resource in ("browser-context", "tab-a", "tab-b", "session"):
        receipt.acquire(resource)
    session_id = uuid4()
    context = RevisionScenarioContext.model_construct(  # stubs exercise teardown ownership
        scenario_id="latest-revision-teardown",
        browser_context=browser.context,
        tab_a=tab_a,
        tab_b=tab_b,
        provider=object(),  # pyright: ignore[reportArgumentType]  # provider is not used by teardown
        session_id=session_id,
        revision=1,
        lifecycle_receipt=receipt,
        frontend_url="http://frontend",
    )

    def fake_csrf_headers(_page: object) -> dict[str, str]:
        return {}

    monkeypatch.setattr(revision_scenario_harness, "get_page_csrf_headers", fake_csrf_headers)
    monkeypatch.setattr(revision_scenario_lifecycle, "get_page_csrf_headers", fake_csrf_headers)

    end_revision_scenario(context)

    assert context.closed
    assert tab_a.request.get_calls, "current_revision must be fetched before the cleanup delete"
    assert tab_a.request.delete_calls[0][0].endswith(f"/api/sessions/{session_id}?expected_revision=6")


def test_end_revision_scenario_retries_partial_teardown() -> None:
    browser = _StubBrowser()
    tab_a = browser.context.new_page()
    tab_b = browser.context.new_page()
    tab_a.close_failures = 1
    receipt = ResourceLifecycleReceipt()
    for resource in ("browser-context", "tab-a", "tab-b", "session"):
        receipt.acquire(resource)
    context = RevisionScenarioContext.model_construct(  # stubs exercise teardown ownership
        scenario_id="teardown-retry",
        browser_context=browser.context,
        tab_a=tab_a,
        tab_b=tab_b,
        provider=object(),  # pyright: ignore[reportArgumentType]  # provider is not used by teardown
        session_id=uuid4(),
        revision=1,
        lifecycle_receipt=receipt,
        frontend_url="http://frontend",
    )

    with pytest.raises(RuntimeError, match="page close failed"):
        end_revision_scenario(context)
    assert not context.closed

    end_revision_scenario(context)
    assert context.closed
    assert "unreleased_resources=none" in receipt.diagnostic()


def test_body_failure_keeps_barrier_cleanup_retryable_for_scenario_teardown() -> None:
    browser = _StubBrowser()
    tab_a = browser.context.new_page()
    tab_b = browser.context.new_page()
    receipt = ResourceLifecycleReceipt()
    for resource in ("browser-context", "tab-a", "tab-b", "session"):
        receipt.acquire(resource)
    session_id = uuid4()
    barrier = RevisionRequestBarrier(tab_b, session_id, scenario_id="body-failure")  # pyright: ignore[reportArgumentType]  # stub page exercises scenario cleanup ownership
    context = RevisionScenarioContext.model_construct(  # stubs exercise scenario teardown ownership
        scenario_id="body-failure",
        browser_context=browser.context,
        tab_a=tab_a,
        tab_b=tab_b,
        provider=object(),  # pyright: ignore[reportArgumentType]  # provider is not used by teardown
        session_id=session_id,
        revision=1,
        lifecycle_receipt=receipt,
        frontend_url="http://frontend",
        barrier=barrier,
    )
    failed_route = _StubRoute(fail=True)

    with pytest.raises(RuntimeError, match="body failed"):
        with barrier.install():
            barrier.arm()
            barrier._hold_runtime_history(failed_route)  # pyright: ignore[reportArgumentType,reportPrivateUsage]  # stub route exercises callback acquisition
            raise RuntimeError("body failed")

    assert failed_route.continue_calls == 1
    assert barrier.held_route_count == 1
    assert barrier.phase is BarrierPhase.CLEANUP_FAILED
    failed_route.fail = False

    end_revision_scenario(context)

    assert failed_route.continue_calls == 2
    assert barrier.held_route_count == 0
    assert context.closed
    assert "unreleased_resources=none" in receipt.diagnostic()
