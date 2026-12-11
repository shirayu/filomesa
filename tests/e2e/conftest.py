"""Configuration for E2E tests."""

import hashlib
import json
import os
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any, TypeGuard

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, Route

from tests.e2e.auth_helpers import create_or_reuse_worker_user
from tests.e2e.browser_diagnostics import (
    CPU_THROTTLE_RATE_ENV,
    BrowserDiagnosticsMonitor,
    configured_cpu_throttle_rate,
)
from tests.e2e.multi_tab.revision_scenario_harness import RevisionRowOutcomeLedger, RevisionScenarioDiagnostics
from tests.e2e.openai_mock_provider import (
    E2EOpenAIProvider,
    E2EProviderRegistration,
    ScriptGate,
    delete_e2e_openai_provider_config,
    make_e2e_provider_id,
    register_e2e_openai_provider,
    run_e2e_openai_provider,
    smoke_test_e2e_openai_provider,
)


def _validate_browser_context_args(value: object) -> dict[str, Any]:
    if not _is_string_keyed_dict(value):
        raise TypeError("browser context marker kwargs must be a string-keyed mapping")
    return value


def _is_string_keyed_dict(value: object) -> TypeGuard[dict[str, Any]]:
    if not isinstance(value, dict):
        return False
    return all(isinstance(key, str) for key in value)  # pyright: ignore[reportUnknownVariableType] - pytest marker kwargs are untyped


def _cpu_throttle_rate() -> float | None:
    try:
        return configured_cpu_throttle_rate()
    except ValueError as error:
        raise pytest.UsageError(str(error)) from error


def _new_browser_context_with_cpu_throttle(
    browser_type_name: str,
    create_context: Callable[[], BrowserContext],
) -> tuple[BrowserContext, float | None]:
    """Validate CPU throttling before allocating a browser context."""
    cpu_throttle_rate = _cpu_throttle_rate()
    if cpu_throttle_rate is not None and browser_type_name != "chromium":
        raise pytest.UsageError(f"{CPU_THROTTLE_RATE_ENV} is supported only with Chromium")
    return create_context(), cpu_throttle_rate


@pytest.fixture(scope="session")
def base_url() -> str:
    """Get base URL for E2E tests.

    Returns the base URL from environment variable or default to localhost.
    """
    return os.environ.get("E2E_BASE_URL", "http://localhost:25071")


@pytest.fixture(scope="session")
def frontend_url() -> str:
    """Get frontend URL for E2E tests.

    Returns the frontend URL from environment variable or default to localhost.
    """
    return os.environ.get("E2E_FRONTEND_URL", "http://localhost:25071")


@pytest.fixture(scope="session")
def test_fixtures() -> dict[str, Any]:
    """Load test fixtures from JSON file.

    Returns a dictionary containing test user credentials and configuration.
    """
    fixtures_path = Path(__file__).parent / "fixtures.json"
    with fixtures_path.open() as f:
        return json.load(f)


@pytest.fixture(scope="session")
def admin_credentials(test_fixtures: dict[str, Any]) -> dict[str, str]:
    """Get admin user credentials from fixtures.

    Returns:
        Dictionary with 'username' and 'password' keys.
    """
    admin_user = next(user for user in test_fixtures["users"] if user["role"] == "admin")
    return {"username": admin_user["username"], "password": admin_user["password"]}


@pytest.fixture(scope="session")
def test_user_credentials(test_fixtures: dict[str, Any]) -> dict[str, str]:
    """Get regular test user credentials from fixtures.

    Returns:
        Dictionary with 'username' and 'password' keys.
    """
    test_user = next(user for user in test_fixtures["users"] if user["role"] == "user")
    return {"username": test_user["username"], "password": test_user["password"]}


@pytest.fixture(scope="session")
# lint: primitive-type-exempt - pytest xdist worker isolation key
def e2e_openai_provider(worker_id: str) -> Generator[E2EOpenAIProvider]:
    yield from run_e2e_openai_provider(provider_id=make_e2e_provider_id(worker_id))


@pytest.fixture(scope="session")
def worker_test_user_credentials(
    frontend_url: str,
    admin_credentials: dict[str, str],
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
) -> dict[str, str]:
    """Per-xdist-worker test user, isolated from the shared test_user_credentials account.

    test_user_credentials is a single fixed username shared by every xdist worker process
    (they all hit the same backend). Account-scoped state (e.g. model-runtime settings,
    see filomesa.usecase.user_setting_update) written through that shared account becomes
    a cross-worker race. Use this fixture instead of test_user_credentials for tests that read
    or write such account-scoped state alongside a worker-specific provider
    (configured_e2e_openai_provider).
    """
    return create_or_reuse_worker_user(
        frontend_url=frontend_url,
        admin_credentials=admin_credentials,
        worker_id=worker_id,
    )


@pytest.fixture(scope="session")
def configured_e2e_openai_provider(
    base_url: str,
    admin_credentials: dict[str, str],
    e2e_openai_provider: E2EOpenAIProvider,
) -> Generator[E2EOpenAIProvider]:
    yield from _configured_e2e_provider_lifecycle(
        base_url=base_url,
        admin_credentials=admin_credentials,
        provider=e2e_openai_provider,
    )


@pytest.fixture()
def configured_e2e_openai_providers(
    base_url: str,
    admin_credentials: dict[str, str],
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
) -> Generator[tuple[E2EOpenAIProvider, E2EOpenAIProvider]]:
    """Own two isolated provider registrations for multi-provider E2E coverage."""
    providers = (
        E2EOpenAIProvider(provider_id=make_e2e_provider_id(f"{worker_id}-multi-primary")),
        E2EOpenAIProvider(provider_id=make_e2e_provider_id(f"{worker_id}-multi-secondary")),
    )
    registrations: list[E2EProviderRegistration] = []
    deletion_error: BaseException | None = None
    try:
        for provider in providers:
            provider.start()
            registration = register_e2e_openai_provider(
                base_url=base_url,
                admin_credentials=admin_credentials,
                provider=provider,
            )
            registrations.append(registration)
            smoke_test_e2e_openai_provider(
                base_url=base_url,
                admin_credentials=admin_credentials,
                provider=provider,
                registration=registration,
            )
        yield providers
    finally:
        for registration in reversed(registrations):
            try:
                if not registration.deleted:
                    delete_e2e_openai_provider_config(
                        base_url=base_url,
                        admin_credentials=admin_credentials,
                        registration=registration,
                    )
            except BaseException as error:
                if deletion_error is None:
                    deletion_error = error
        for provider in providers:
            provider.stop()
        if deletion_error is not None:
            raise deletion_error


@pytest.fixture(autouse=True)
def _clear_e2e_provider_scripts(request: pytest.FixtureRequest) -> Generator[None]:  # pyright: ignore[reportUnusedFunction] - pytest discovers autouse fixture
    """Clear scripts after every test that uses a shared E2E mock provider."""
    yield
    funcargs: dict[str, object] = getattr(request.node, "funcargs", {})  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType] - pytest node metadata is untyped
    for fixture_name in ("configured_e2e_openai_provider", "revision_scenario_provider", "e2e_openai_provider"):
        provider = funcargs.get(fixture_name)
        if isinstance(provider, E2EOpenAIProvider):
            provider.clear_scripts()


def cleanup_revision_scenario_provider(
    *,
    registration: E2EProviderRegistration | None,
    provider: E2EOpenAIProvider,
    delete_config: Callable[[], None],
) -> None:
    """Close registration and server independently, preserving both cleanup attempts."""
    deletion_error: BaseException | None = None
    try:
        if registration is not None and not registration.deleted:
            delete_config()
    except BaseException as error:
        deletion_error = error
    finally:
        provider.stop()
    if deletion_error is not None:
        raise deletion_error


def _configured_e2e_provider_lifecycle(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
) -> Generator[E2EOpenAIProvider]:
    """Own the session-scoped provider registration through teardown."""
    registration: E2EProviderRegistration | None = None
    try:
        registration = register_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
        )
        smoke_test_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
            registration=registration,
        )
        yield provider
    finally:

        def delete_registration() -> None:
            if registration is None:
                return
            delete_e2e_openai_provider_config(
                base_url=base_url,
                admin_credentials=admin_credentials,
                registration=registration,
            )

        cleanup_revision_scenario_provider(
            registration=registration,
            provider=provider,
            delete_config=delete_registration,
        )


def _revision_scenario_provider_lifecycle(
    *,
    base_url: str,
    admin_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
) -> Generator[E2EOpenAIProvider]:
    """Own registration from acquisition through smoke failure and teardown."""
    provider.start()
    registration: E2EProviderRegistration | None = None
    try:
        registration = register_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
        )
        smoke_test_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
            registration=registration,
        )
        yield provider
    finally:

        def delete_registration() -> None:
            if registration is None:
                return
            delete_e2e_openai_provider_config(
                base_url=base_url,
                admin_credentials=admin_credentials,
                registration=registration,
            )

        cleanup_revision_scenario_provider(
            registration=registration,
            provider=provider,
            delete_config=delete_registration,
        )


@pytest.fixture()
def revision_scenario_provider(
    base_url: str,
    admin_credentials: dict[str, str],
    # lint: primitive-type-exempt - pytest xdist worker and scenario identity
    worker_id: str,
    request: pytest.FixtureRequest,
) -> Generator[E2EOpenAIProvider]:
    """Own one provider registration and mock server for one revision scenario."""
    scenario_name = str(getattr(request.node, "name", request.node))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - pytest node metadata is untyped
    scenario_digest = hashlib.sha256(scenario_name.encode("utf-8")).hexdigest()[:12]
    provider = E2EOpenAIProvider(provider_id=make_e2e_provider_id(f"{worker_id}-revision-{scenario_digest}"))
    yield from _revision_scenario_provider_lifecycle(
        base_url=base_url,
        admin_credentials=admin_credentials,
        provider=provider,
    )


REVISION_CONVERGENCE_ROW_MODULE_PATH = "tests/e2e/multi_tab/test_multi_tab_revision_convergence.py"
REVISION_CONVERGENCE_ROW_FUNCTION_NAMES = {
    "test_revision_convergence_event_immediate_mutation": "event-immediate-mutation",
    "test_revision_convergence_pending_mutation": "pending-mutation",
    "test_revision_convergence_accepted_apply_mutation": "accepted-apply-mutation",
    "test_revision_convergence_conflict_recovery_no_retry": "conflict-recovery-no-retry",
    "test_revision_convergence_title_only_after_graph_hint_loss": "title-only-after-graph-hint-loss",
}


def _revision_convergence_row_scenario_id(nodeid: str) -> str | None:
    """Map a (possibly browser-parametrized) node id to its manifest row scenario id."""
    module_path, _, function_part = nodeid.partition("::")
    if module_path != REVISION_CONVERGENCE_ROW_MODULE_PATH:
        return None
    function_name = function_part.split("[", 1)[0]
    return REVISION_CONVERGENCE_ROW_FUNCTION_NAMES.get(function_name)


@pytest.fixture(scope="session")
def revision_scenario_row_ledger(request: pytest.FixtureRequest) -> RevisionRowOutcomeLedger:
    """Share one row outcome ledger across the five revision convergence items.

    Expected rows are read from the already-collected session items rather than a
    hardcoded browser-parametrization suffix (e.g. ``[chromium]``), so the ledger keys
    match the real node ids pytest assigns regardless of which browsers are configured.
    """
    expected_rows = {
        str(item.nodeid): scenario_id  # pyright: ignore[reportUnknownArgumentType,reportUnknownMemberType] - pytest item stub
        for item in request.session.items
        if (scenario_id := _revision_convergence_row_scenario_id(str(item.nodeid))) is not None  # pyright: ignore[reportUnknownArgumentType,reportUnknownMemberType] - pytest item stub
    }
    return RevisionRowOutcomeLedger(expected_rows)


@pytest.fixture(autouse=True)
def revision_scenario_diagnostics(
    request: pytest.FixtureRequest,
    revision_scenario_row_ledger: RevisionRowOutcomeLedger,
) -> Generator[RevisionScenarioDiagnostics]:
    """Register a per-item diagnostic owner before setup, body, and teardown."""
    nodeid = str(request.node.nodeid)  # pyright: ignore[reportUnknownArgumentType,reportUnknownMemberType] - pytest item stub
    diagnostics = RevisionScenarioDiagnostics(nodeid)
    if _revision_convergence_row_scenario_id(nodeid) is not None:
        diagnostics.attach_row_ledger(revision_scenario_row_ledger)
    request.node._revision_scenario_diagnostics = diagnostics  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType]  # pytest item extension point
    yield diagnostics


@pytest.fixture()
def script_gate() -> Generator[ScriptGate]:
    """Release a scripted stream gate even when the owning E2E test fails."""
    gate = ScriptGate()
    try:
        yield gate
    finally:
        gate.release()


@pytest.fixture()
def context(
    browser: Browser,
    browser_context_args: dict[str, Any],
    request: pytest.FixtureRequest,
) -> Generator[BrowserContext]:
    """Create browser contexts without pytest-playwright failure artifact hooks.

    pytest-playwright calls ``context.tracing.stop()`` during context close even
    when tracing is disabled. Under xdist, a failed stream-backed test can leave
    Playwright stuck in that stop call and hide the actual assertion failure.
    This local context fixture keeps the normal browser context behavior while
    leaving failure diagnostics to this repository's bounded pytest hooks.
    """
    context_args = browser_context_args.copy()
    context_args_marker = next(request.node.iter_markers("browser_context_args"), None)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType, reportUnknownArgumentType] - pytest marker API is untyped
    if context_args_marker is not None:
        marker_kwargs: object = context_args_marker.kwargs  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType] - pytest marker API is untyped
        context_args.update(_validate_browser_context_args(marker_kwargs))  # pyright: ignore[reportUnknownArgumentType] - pytest marker API is untyped
    browser_context, cpu_throttle_rate = _new_browser_context_with_cpu_throttle(
        browser.browser_type.name,
        lambda: browser.new_context(**context_args),
    )
    diagnostics: BrowserDiagnosticsMonitor | None = None
    try:
        diagnostics = BrowserDiagnosticsMonitor(browser_context, cpu_throttle_rate=cpu_throttle_rate)
        yield browser_context
    finally:
        cleanup_errors = diagnostics.close() if diagnostics is not None else []
        for page in browser_context.pages:
            if page.is_closed():
                continue
            try:
                page.close()
            except Exception:
                # Context close remains the final cleanup path if a page already
                # disappeared while an in-flight request was being aborted.
                pass
        browser_context.close()
        if cleanup_errors:
            raise AssertionError(f"browser diagnostics cleanup failed: {cleanup_errors[0]}")
        if diagnostics is not None:
            diagnostics.assert_clean(
                include_failures=request.node.get_closest_marker("e2e_browser_oracle") is not None  # pyright: ignore[reportUnknownMemberType] - pytest node API
            )


@pytest.fixture()
def page(
    context: BrowserContext,
) -> Generator[Page]:
    """Create the default page and keep its scenario-owned SSE response finite.

    GET /api/models/running/stream is a long-lived SSE connection that never
    completes normally.  Playwright's ``networkidle`` state waits until there
    are fewer than 2 in-flight network connections for 500 ms, so any test
    that calls ``wait_for_load_state("networkidle")`` would hang indefinitely
    while the SSE connection is open.

    Returning a finite empty SSE response lets the frontend handle stream EOF
    gracefully (it schedules a 3-second reconnect) while keeping the browser
    network stack idle enough for ``networkidle`` to fire.

    Browser diagnostics and optional CPU throttling are owned by the context
    fixture, which registers every page created in this context.
    """
    page = context.new_page()

    def _close_sse(route: Route) -> None:
        route.fulfill(
            status=200,
            content_type="text/event-stream",
            body='data: {"running_models":[]}\n\n',
        )

    page.route("**/api/models/running/stream", _close_sse)
    yield page
