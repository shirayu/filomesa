"""Own browser and request resources for revision convergence E2E scenarios."""

from __future__ import annotations

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from enum import StrEnum
from typing import cast
from urllib.parse import urlsplit

from playwright.sync_api import Browser, BrowserContext, Page, Request, Response, Route, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import DurationMilliseconds, SessionId, SessionRevision
from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user
from tests.e2e.browser_diagnostics import BrowserDiagnosticsMonitor
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

from .helpers import (
    composer,
    create_session,
    ensure_model_selected,
    prepare_page,
    session_url,
    session_url_with_model,
)
from .revision_scenario_diagnostics import (
    RevisionRowOutcome,
    RevisionRowOutcomeLedger,
    RevisionScenarioDiagnostics,
    ScenarioFailurePhase,
)
from .revision_scenario_lifecycle import (
    ResourceLifecycleReceipt,
    close_browser_context,
    create_monitored_browser_context,
    delete_revision_session,
)
from .revision_scenario_setup import prepare_scenario_reading_position, wait_for_session_presentation_ready


def request_path(url: str) -> str:
    return urlsplit(url).path


class BarrierPhase(StrEnum):
    INSTALLED = "installed"
    ARMED = "armed"
    RELEASED = "released"
    CLEANUP_FAILED = "cleanup-failed"


class ScenarioSetupPhase(StrEnum):
    NOT_STARTED = "not-started"
    CONTEXT_CREATED = "context-created"
    TAB_A_CREATED = "tab-a-created"
    AUTHENTICATED = "authenticated"
    MODEL_SELECTED = "model-selected"
    SESSION_CREATED = "session-created"
    TAB_B_READY = "tab-b-ready"
    READY = "ready"


class PersistedRequestObserver:
    """Observe only persisted mutation requests after a successful action."""

    def __init__(self, page: Page, session_id: SessionId, *, timeout_ms: DurationMilliseconds = 2_000) -> None:
        self.page = page
        self.session_id = session_id
        self.timeout_ms = timeout_ms
        self.requests: list[Request] = []
        self._installed = False

    def _record_request(self, request: Request) -> None:
        if is_persisted_request(request, self.session_id):
            self.requests.append(request)

    def __enter__(self) -> PersistedRequestObserver:
        self.page.on("request", self._record_request)
        self._installed = True
        return self

    def __exit__(self, _exception_type: object, _exception: object, _traceback: object) -> None:
        if self._installed:
            self.page.remove_listener("request", self._record_request)
            self._installed = False

    def wait_for_observation_window(self) -> None:
        try:
            request = self.page.wait_for_event(
                "request",
                predicate=lambda event: is_persisted_request(event, self.session_id),
                timeout=self.timeout_ms,
            )
        except PlaywrightTimeoutError:
            return
        if request not in self.requests:
            self.requests.append(request)

    def diagnostic(self) -> str:
        return f"observed_persisted_requests={len(self.requests)} observer_timeout_ms={self.timeout_ms}"


class RevisionRequestBarrier:
    """Hold runtime-history recovery while recording persisted mutation requests."""

    def __init__(
        self,
        page: Page,
        session_id: SessionId,
        *,
        # lint: primitive-type-exempt - manifest row identity, not a domain identifier
        scenario_id: str,
    ) -> None:
        self.page = page
        self.session_id = session_id
        self.scenario_id = scenario_id
        self.runtime_history_url = f"**/api/sessions/{session_id}/runtime/history"
        self._held_runtime_history_routes: list[tuple[str, Route]] = []
        self._next_route_number = 1
        self._listener_installed = False
        self._route_installed = False
        self.phase = BarrierPhase.INSTALLED
        self.persisted_requests: list[dict[str, object]] = []
        self.cleanup_errors: list[str] = []
        self.cleanup_receipt = ResourceLifecycleReceipt()

    def _record_request(self, request: Request) -> None:
        method = request.method
        path = request_path(request.url)
        session_path = f"/api/sessions/{self.session_id}"
        if not (
            (method == "PATCH" and path == session_path) or (method == "POST" and path == f"{session_path}/messages")
        ):
            return
        payload = request.post_data_json
        self.persisted_requests.append(cast(dict[str, object], payload) if isinstance(payload, dict) else {})

    def _hold_runtime_history(self, route: Route) -> None:
        if self.phase is not BarrierPhase.ARMED:
            route.continue_()
            return
        resource = f"held-route-{self._next_route_number}"
        self._next_route_number += 1
        self._held_runtime_history_routes.append((resource, route))
        self.cleanup_receipt.acquire(resource)

    def _release_routes(self) -> list[BaseException]:
        errors: list[BaseException] = []
        for resource, route in list(self._held_runtime_history_routes):
            try:
                route.continue_()
            except BaseException as error:
                errors.append(error)
                self.cleanup_receipt.error(resource, error)
                continue
            self.cleanup_receipt.clean(resource)
            self._held_runtime_history_routes.remove((resource, route))
        if not self._held_runtime_history_routes and not errors:
            self.phase = BarrierPhase.RELEASED
        elif errors:
            self.phase = BarrierPhase.CLEANUP_FAILED
        return errors

    def release_runtime_history(self) -> None:
        errors = self._release_routes()
        if errors:
            raise errors[0]

    def cleanup(self) -> list[BaseException]:
        errors = self._release_routes()
        if self._route_installed:
            try:
                self.page.unroute(self.runtime_history_url, self._hold_runtime_history)
                self.cleanup_receipt.clean("route-handler")
                self._route_installed = False
            except BaseException as error:
                errors.append(error)
                self.cleanup_receipt.error("route-handler", error)
        if self._listener_installed:
            try:
                self.page.remove_listener("request", self._record_request)
                self.cleanup_receipt.clean("request-listener")
                self._listener_installed = False
            except BaseException as error:
                errors.append(error)
                self.cleanup_receipt.error("request-listener", error)
        self.cleanup_errors = [str(error) for error in errors]
        if errors:
            self.phase = BarrierPhase.CLEANUP_FAILED
        return errors

    @contextmanager
    def install(self) -> Generator[RevisionRequestBarrier]:
        body_error: BaseException | None = None
        try:
            self.page.on("request", self._record_request)
            self._listener_installed = True
            self.cleanup_receipt.acquire("request-listener")
            self.page.route(self.runtime_history_url, self._hold_runtime_history)
            self._route_installed = True
            self.cleanup_receipt.acquire("route-handler")
            yield self
        except BaseException as error:
            body_error = error
            raise
        finally:
            if self._listener_installed or self._route_installed or self._held_runtime_history_routes:
                errors = self.cleanup()
                if body_error is None and errors:
                    raise errors[0]

    def arm(self) -> None:
        assert self.phase is BarrierPhase.INSTALLED, f"{self.scenario_id}: barrier armed twice (phase={self.phase})"
        self.phase = BarrierPhase.ARMED

    def diagnostic(self) -> str:
        return (
            f"scenario={self.scenario_id} barrier_phase={self.phase} "
            f"held_routes={len(self._held_runtime_history_routes)} "
            f"persisted_requests={len(self.persisted_requests)} "
            f"barrier_cleanup_errors={len(self.cleanup_errors)} "
            f"{self.cleanup_receipt.diagnostic()}"
        )

    @property
    def held_route_count(self) -> int:
        return len(self._held_runtime_history_routes)

    def wait_for_held_route(self, *, count: int, timeout_ms: DurationMilliseconds = 20_000) -> None:
        """Poll until the route handler has held ``count`` runtime-history requests.

        Distinct from waiting on the page's ``request`` event (``expect_request``): a second
        concurrent sync-API waiter on the same request can starve the ``page.route`` handler for
        that request, leaving it observed by ``request`` listeners but never actually routed. This
        polls the route handler's own bookkeeping instead of racing another request-event waiter.
        """
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            if self.held_route_count >= count:
                return
            # A plain time.sleep here would not necessarily give the Playwright sync API's
            # background dispatcher a chance to run the route handler; a lightweight page call
            # forces that turn while still not sending a network request of its own.
            self.page.evaluate("null")
            time.sleep(0.05)
        raise AssertionError(
            f"{self.scenario_id}: timed out waiting for held_route_count>={count}; {self.diagnostic()}"
        )


def is_runtime_history_request(request: Request, session_id: SessionId) -> bool:
    return request.method == "GET" and request_path(request.url) == f"/api/sessions/{session_id}/runtime/history"


def is_persisted_request(request: Request, session_id: SessionId) -> bool:
    method = request.method
    path = request_path(request.url)
    session_path = f"/api/sessions/{session_id}"
    return (method == "PATCH" and path == session_path) or (method == "POST" and path == f"{session_path}/messages")


def attempt_send_message_via_ui(page: Page, text: str) -> None:
    composer(page).fill(text)
    expect(page.get_by_test_id("chat-send-button")).to_be_disabled(timeout=5_000)


def assert_no_persisted_request(
    page: Page,
    session_id: SessionId,
    action: Callable[[], None],
    *,
    # lint: primitive-type-exempt - manifest row identity, not a domain identifier
    scenario_id: str,
) -> None:
    """Run a blocked mutation attempt and observe zero persisted requests."""
    observer = PersistedRequestObserver(page, session_id)
    with observer:
        action()
        observer.wait_for_observation_window()
    if observer.requests:
        raise AssertionError(
            f"{scenario_id}: a persisted mutation request was sent while the revision gate was closed; "
            f"{observer.diagnostic()}"
        )


def current_revision(page: Page, frontend_url: str, session_id: SessionId) -> int:
    response = page.request.get(
        f"{frontend_url}/api/sessions/{session_id}/metadata",
        headers=get_page_csrf_headers(page),
    )
    assert response.ok, response.text()
    revision = response.json()["revision"]
    assert isinstance(revision, int), response.text()
    return revision


def submit_title_via_ui(page: Page, session_id: SessionId, title: str) -> Response:
    title_input = page.get_by_placeholder("Enter session title...")
    if not title_input.is_visible():
        session_item = page.locator(f'a[href="/chat/{session_id}"]').locator("xpath=..")
        expect(session_item).to_be_visible(timeout=20_000)
        session_item.hover()
        session_item.locator('button[title="Edit title"]').click(timeout=5_000)
    expect(title_input).to_be_visible(timeout=5_000)
    title_input.fill(title, timeout=5_000)
    with page.expect_response(
        lambda response: (
            response.request.method == "PATCH" and request_path(response.url) == f"/api/sessions/{session_id}"
        ),
        timeout=20_000,
    ) as response_info:
        page.get_by_role("button", name="Save", exact=True).click(timeout=5_000)
    return response_info.value


class RevisionScenarioContext(BaseModel):
    """Resources owned by one revision convergence scenario."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # lint: primitive-type-exempt - manifest row identity, not a domain identifier
    scenario_id: str
    browser_context: BrowserContext
    browser_diagnostics: BrowserDiagnosticsMonitor | None = None
    tab_a: Page
    tab_b: Page
    provider: E2EOpenAIProvider
    session_id: SessionId
    revision: SessionRevision
    lifecycle_receipt: ResourceLifecycleReceipt
    frontend_url: str
    barrier: RevisionRequestBarrier | None = None
    closed: bool = False

    def diagnostic(self) -> str:
        return (
            f"scenario={self.scenario_id} session_id={self.session_id} "
            f"tab_a_closed={self.tab_a.is_closed()} tab_b_closed={self.tab_b.is_closed()} "
            f"{self.provider.diagnostic()} {self.lifecycle_receipt.diagnostic()}"
        )


def begin_revision_scenario(
    browser: Browser,
    frontend_url: str,
    credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    title: str,
    *,
    # lint: primitive-type-exempt - manifest row identity, not a domain identifier
    scenario_id: str,
    drop_graph_hint_script: str | None = None,
    diagnostics: RevisionScenarioDiagnostics | None = None,
) -> RevisionScenarioContext:
    """Acquire a fresh context and close every acquired resource on setup failure."""
    receipt = diagnostics.lifecycle_receipt if diagnostics is not None else ResourceLifecycleReceipt()
    if diagnostics is not None:
        diagnostics.attach_scenario(scenario_id)
        diagnostics.attach_provider(provider)
    browser_context: BrowserContext | None = None
    browser_diagnostics: BrowserDiagnosticsMonitor | None = None
    tab_a: Page | None = None
    tab_b: Page | None = None
    session_id: SessionId | None = None
    revision: SessionRevision | None = None
    page_resources: dict[int, str] = {}
    try:
        browser_context, browser_diagnostics = create_monitored_browser_context(browser)
        receipt.acquire("browser-context")
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.CONTEXT_CREATED)
        tab_a = browser_context.new_page()
        page_resources[id(tab_a)] = "tab-a"
        receipt.acquire("tab-a")
        tab_a = prepare_page(tab_a)
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.TAB_A_CREATED)
        login_fresh_as_user(tab_a, frontend_url, credentials)
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.AUTHENTICATED)
        tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
        ensure_model_selected(tab_a, provider.wire_model_id)
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.MODEL_SELECTED)
        session_id, revision = create_session(tab_a, frontend_url, title)
        receipt.acquire("session")
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.SESSION_CREATED)
        tab_a.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
        ensure_model_selected(tab_a, provider.wire_model_id)
        tab_b = browser_context.new_page()
        page_resources[id(tab_b)] = "tab-b"
        receipt.acquire("tab-b")
        tab_b = prepare_page(tab_b)
        if drop_graph_hint_script is not None:
            tab_b.add_init_script(drop_graph_hint_script)
        tab_b.goto(session_url(frontend_url, session_id))
        wait_for_session_presentation_ready(tab_b)
        expect(composer(tab_b)).to_be_visible(timeout=20_000)
        if diagnostics is not None:
            diagnostics.mark_setup_phase(ScenarioSetupPhase.TAB_B_READY)
        context = RevisionScenarioContext(
            scenario_id=scenario_id,
            browser_context=browser_context,
            browser_diagnostics=browser_diagnostics,
            tab_a=tab_a,
            tab_b=tab_b,
            provider=provider,
            session_id=session_id,
            revision=revision,
            lifecycle_receipt=receipt,
            frontend_url=frontend_url,
        )
        if diagnostics is not None:
            diagnostics.attach_context(context)
            diagnostics.mark_setup_phase(ScenarioSetupPhase.READY)
        return context
    except BaseException:
        if diagnostics is not None:
            diagnostics.mark_setup_failed()
        if session_id is not None and revision is not None and tab_a is not None:
            try:
                delete_revision_session(tab_a, frontend_url, session_id, revision)
                receipt.clean("session")
            except BaseException as error:
                receipt.error("session", error)
        if browser_diagnostics is not None:
            browser_diagnostics.close()
        if browser_context is not None:
            close_browser_context(
                browser_context,
                lifecycle_receipt=receipt,
                page_resources=page_resources,
                suppress_context_errors=True,
            )
        raise


def end_revision_scenario(context: RevisionScenarioContext) -> None:
    """Close a scenario context exactly once."""
    if context.closed:
        return
    errors: list[BaseException] = []
    if context.barrier is not None:
        errors.extend(context.barrier.cleanup())
    if "session" in context.lifecycle_receipt.acquired and "session" not in context.lifecycle_receipt.cleaned:
        try:
            latest_revision = current_revision(context.tab_a, context.frontend_url, context.session_id)
            delete_revision_session(context.tab_a, context.frontend_url, context.session_id, latest_revision)
            context.lifecycle_receipt.clean("session")
        except BaseException as error:
            errors.append(error)
            context.lifecycle_receipt.error("session", error)
    if context.browser_diagnostics is not None:
        errors.extend(context.browser_diagnostics.close())
    errors.extend(
        close_browser_context(
            context.browser_context,
            lifecycle_receipt=context.lifecycle_receipt,
            page_resources={id(context.tab_a): "tab-a", id(context.tab_b): "tab-b"},
            suppress_context_errors=True,
        )
    )
    if context.browser_diagnostics is not None:
        try:
            context.browser_diagnostics.assert_clean(include_failures=False)
        except AssertionError as error:
            errors.append(error)
    if errors:
        raise errors[0]
    context.closed = True


__all__ = [
    "BarrierPhase",
    "PersistedRequestObserver",
    "ResourceLifecycleReceipt",
    "RevisionRequestBarrier",
    "RevisionRowOutcome",
    "RevisionRowOutcomeLedger",
    "RevisionScenarioContext",
    "RevisionScenarioDiagnostics",
    "ScenarioFailurePhase",
    "ScenarioSetupPhase",
    "assert_no_persisted_request",
    "begin_revision_scenario",
    "current_revision",
    "end_revision_scenario",
    "is_persisted_request",
    "is_runtime_history_request",
    "prepare_scenario_reading_position",
    "request_path",
    "attempt_send_message_via_ui",
    "submit_title_via_ui",
]
