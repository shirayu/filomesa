"""Test configuration and shared fixtures."""

import contextlib
import faulthandler
import json
import os
import signal
import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol, runtime_checkable
from unittest.mock import AsyncMock, MagicMock, patch

import pluggy
import pytest
from httpx2 import Client

from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.console import rich_console
from filomesa.infrastructure.database.models import User
from tests.e2e.url_safety import safe_endpoint
from tests.env_isolation import blocked_app_config_env_vars
from tests.factories import make_http_test_client


def _is_subprocess_e2e_invocation(config: pytest.Config) -> bool:
    """tests/subprocess_e2e/ intentionally opts out of app config isolation.

    `tests/subprocess_e2e/server_process.py`'s `_PRISTINE_ENVIRON` snapshot
    deliberately carries the real host FILOMESA_STORAGE__* environment into a
    real `server start` subprocess it launches (see that module's docstring);
    stripping it here would defeat that documented, pre-existing design.
    """
    subprocess_e2e_root = str(Path(__file__).resolve().parent / "subprocess_e2e")
    return any(str(Path(arg).resolve()).startswith(subprocess_e2e_root) for arg in config.args)


def _strip_host_app_config_env(config: pytest.Config) -> None:
    """Strip host-inherited FILOMESA_ app config before test collection begins.

    `taskfiles/Taskfile.test.yml` already wraps every pytest entrypoint (other
    than `test:subprocess`, see `_is_subprocess_e2e_invocation`) with
    `tests.env_isolation_exec` so the wrapped process never even starts with
    these variables set; this is the same policy enforced for a direct
    `uv run pytest` invocation that bypasses the Taskfile wrapper. It runs from
    `pytest_configure` (called after all conftest.py files are imported but
    before any test module is collected) because some test modules read
    FILOMESA_ app config at import time, before any fixture could act.
    """
    if _is_subprocess_e2e_invocation(config):
        return
    for name in blocked_app_config_env_vars(dict(os.environ)):
        del os.environ[name]


E2E_FAILURE_SCREENSHOT_TIMEOUT_MS = 5_000
E2E_FAILURE_DIAGNOSTIC_MAX_CHARS = 20_000
E2E_HEARTBEAT_ENV = "E2E_HEARTBEAT_DIR"
E2E_FAILURE_ARTIFACT_ENV = "E2E_FAILURE_ARTIFACT_DIR"


@runtime_checkable
class _E2EFailurePage(Protocol):
    @property
    def url(self) -> str: ...  # pragma: no cover

    def screenshot(self, *, path: Path, full_page: bool, timeout: int) -> object: ...  # pragma: no cover

    def content(self) -> str: ...  # pragma: no cover


@runtime_checkable
class _E2EFailureDiagnostics(Protocol):
    def failure_page(self) -> _E2EFailurePage | None: ...  # pragma: no cover

    def diagnostic(self) -> str: ...  # pragma: no cover

    def record_pytest_outcome(self, phase: str, outcome: str) -> None: ...  # pragma: no cover


def _e2e_heartbeat_path() -> Path | None:
    heartbeat_dir = os.environ.get(E2E_HEARTBEAT_ENV)
    if not heartbeat_dir:
        return None
    path = Path(heartbeat_dir)
    path.mkdir(parents=True, exist_ok=True)
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "local")
    return path / f"{worker_id}.json"


def _write_e2e_heartbeat(item: pytest.Item, *, phase: str, state: str, outcome: str | None = None) -> None:
    if item.get_closest_marker("e2e") is None:
        return
    heartbeat_path = _e2e_heartbeat_path()
    if heartbeat_path is None:
        return
    payload = {
        "nodeid": item.nodeid,
        "phase": phase,
        "state": state,
        "outcome": outcome,
        "pid": os.getpid(),
        "worker_id": os.environ.get("PYTEST_XDIST_WORKER", "local"),
        "timestamp": time.time(),
    }
    temporary_path = heartbeat_path.with_name(f".{heartbeat_path.name}.{os.getpid()}.tmp")
    try:
        temporary_path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
        temporary_path.replace(heartbeat_path)
    except OSError:
        with contextlib.suppress(OSError):
            temporary_path.unlink()


def pytest_configure(config: pytest.Config) -> None:
    _strip_host_app_config_env(config)
    if _e2e_heartbeat_path() is None:
        return
    stack_signal = getattr(signal, "SIGUSR2", None)
    if stack_signal is not None:
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            faulthandler.register(stack_signal, file=sys.stderr, all_threads=True, chain=False)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Iterator[None]:
    _write_e2e_heartbeat(item, phase="setup", state="started")
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    _write_e2e_heartbeat(item, phase="call", state="started")
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item: pytest.Item) -> Iterator[None]:
    _write_e2e_heartbeat(item, phase="teardown", state="started")
    yield


async def _noop_recovery_sweep_runner(app: object) -> None:
    del app


def _write_e2e_failure_artifacts(
    *,
    item_name: str,
    nodeid: str,
    page: _E2EFailurePage | None,
    failure_details: str,
    scenario_diagnostic: str | None = None,
    phase: str,
    artifact_dir: Path | None = None,
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
    is_xdist_worker: bool,
) -> None:
    if artifact_dir is None:
        configured_artifact_dir = os.environ.get(E2E_FAILURE_ARTIFACT_ENV)
        if not configured_artifact_dir:
            return
        artifact_dir = Path(configured_artifact_dir)
        if not artifact_dir.is_absolute():
            return
    node_digest = uuid.uuid5(uuid.NAMESPACE_URL, nodeid).hex[:12]
    safe_name = "".join(character if character.isalnum() or character in "-_." else "-" for character in item_name)
    safe_phase = "".join(character if character.isalnum() or character in "-_" else "-" for character in phase)
    safe_worker = "".join(character if character.isalnum() or character in "-_" else "-" for character in worker_id)
    base_name = f"failure-{safe_worker}-{safe_phase}-{safe_name[:80]}-{node_digest}"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    diagnostic_path = artifact_dir / f"{base_name}.txt"
    screenshot_path = artifact_dir / f"{base_name}.png"
    html_path = artifact_dir / f"{base_name}.html"

    # The diagnostic txt must always be written for every failure phase and
    # worker mode. Only the pytest longrepr portion is bounded so that a large
    # traceback cannot push the scenario diagnostic section (appended after
    # bounding) out of the file. E2E runs use synthetic credentials only; this
    # hook does not provide generic secret redaction.
    bounded_pytest_failure = failure_details or "No pytest failure details were available."
    if len(bounded_pytest_failure) > E2E_FAILURE_DIAGNOSTIC_MAX_CHARS:
        bounded_pytest_failure = (
            bounded_pytest_failure[:E2E_FAILURE_DIAGNOSTIC_MAX_CHARS] + "\n... pytest failure details truncated ..."
        )
    diagnostic_lines = [
        f"nodeid: {nodeid}",
        f"url: {safe_endpoint(page.url) if page is not None else 'unavailable'}",
        "--- pytest failure ---",
        bounded_pytest_failure,
    ]
    if scenario_diagnostic is not None:
        diagnostic_lines += ["--- revision scenario diagnostic ---", scenario_diagnostic]
    diagnostic_text = "\n".join([*diagnostic_lines, ""])
    diagnostic_path.write_text(diagnostic_text, encoding="utf-8")
    rich_console.print_plain(f"Saved e2e failure diagnostic: {diagnostic_path}")

    if page is None or is_xdist_worker or _is_pytest_timeout_failure(failure_details):
        return

    try:
        page.screenshot(path=screenshot_path, full_page=False, timeout=E2E_FAILURE_SCREENSHOT_TIMEOUT_MS)
    except Exception:
        pass
    try:
        html_content = page.content()
        html_path.write_text(html_content, encoding="utf-8")
    except Exception:
        pass
    rich_console.print_plain(f"Saved e2e failure artifacts: {screenshot_path}, {html_path}")


def _is_pytest_timeout_failure(failure_details: str) -> bool:
    return "from pytest-timeout." in failure_details


def _classify_pytest_row_outcome(*, failed: bool, skipped: bool, wasxfail: bool) -> str | None:
    """Map a pytest report shape to a row outcome, or None if the report needs no artifact.

    wasxfail is set on both xfail-skip and non-strict XPASS reports; only the
    skipped shape is an actual xfailed outcome. Pairing wasxfail with skipped
    (rather than trusting wasxfail alone) keeps a passing non-strict XPASS from
    being misclassified as a failure.
    """
    xfailed = wasxfail and skipped
    if not failed and not xfailed:
        return None
    return "xfailed" if xfailed else "failed"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]) -> Iterator[None]:
    outcome: pluggy.Result[pytest.TestReport] = yield  # pyright: ignore[reportUnknownVariableType] - pluggy hookwrapper yield
    report: pytest.TestReport = outcome.get_result()  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType] - pluggy result stub
    if report.when not in {"setup", "call", "teardown"}:  # pyright: ignore[reportUnknownMemberType] - pytest report stub
        return
    if item.get_closest_marker("e2e") is None:
        return

    _write_e2e_heartbeat(
        item,
        phase=str(report.when),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - pytest report stub
        state="finished",
        outcome="failed" if report.failed else "passed" if report.passed else "skipped",  # pyright: ignore[reportUnknownMemberType] - pytest report stub
    )

    diagnostics = getattr(item, "_revision_scenario_diagnostics", None)
    if not isinstance(diagnostics, _E2EFailureDiagnostics):
        for value in getattr(item, "funcargs", {}).values():
            if isinstance(value, _E2EFailureDiagnostics):
                diagnostics = value
                break

    row_outcome = _classify_pytest_row_outcome(
        failed=bool(report.failed),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - pytest report stub
        skipped=bool(report.skipped),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - pytest report stub
        wasxfail=bool(getattr(report, "wasxfail", False)),  # pyright: ignore[reportUnknownArgumentType] - pytest report stub
    )
    if row_outcome is None:
        return
    page = getattr(item, "funcargs", {}).get("page")
    failure_details = str(report.longrepr)  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType] - pytest report stub
    scenario_diagnostic: str | None = None
    if isinstance(diagnostics, _E2EFailureDiagnostics):
        diagnostics.record_pytest_outcome(str(report.when), row_outcome)  # pyright: ignore[reportUnknownArgumentType,reportUnknownMemberType] - pytest report stub
        diagnostic_page = diagnostics.failure_page()
        if diagnostic_page is not None:
            page = diagnostic_page
        scenario_diagnostic = diagnostics.diagnostic()

    if page is not None and not isinstance(page, _E2EFailurePage):
        page = None

    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "local")
    _write_e2e_failure_artifacts(
        item_name=item.name,
        nodeid=item.nodeid,
        page=page,
        failure_details=failure_details,
        scenario_diagnostic=scenario_diagnostic,
        phase=str(report.when),  # pyright: ignore[reportUnknownMemberType,reportUnknownArgumentType] - pytest report stub
        worker_id=worker_id,
        is_xdist_worker="PYTEST_XDIST_WORKER" in os.environ,
    )


@pytest.fixture(autouse=True, scope="function")
def reset_mocks() -> Iterator[None]:
    """Reset all mocks before and after each test to prevent test interference."""
    # Before test: clear module cache for critical modules
    import sys

    # Modules that need cache clearing to prevent test interference:
    # - database.connection: Mocked engines/sessions must be fresh per test
    # - database.provisioning: provisioning state should not leak between tests
    modules_to_clear = [
        "filomesa.infrastructure.database.connection",
        "filomesa.infrastructure.database.provisioning",
    ]
    for mod in modules_to_clear:
        if mod in sys.modules:
            # Force reimport by removing from cache
            del sys.modules[mod]

    yield

    # After test: stop all patches
    patch.stopall()

    # Clear again after test
    for mod in modules_to_clear:
        if mod in sys.modules:
            del sys.modules[mod]


@pytest.fixture
def mock_user_domain_service() -> AsyncMock:
    """Mock user domain service."""
    return AsyncMock()


@pytest.fixture
def mock_auth_config() -> MagicMock:
    """Mock auth config."""
    config = MagicMock()
    config.access_session_expire_seconds = 1800
    return config


@pytest.fixture
def mock_password_manager() -> MagicMock:
    """Mock password manager."""
    return MagicMock()


@pytest.fixture
def sample_user() -> User:
    """Sample user for testing."""
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
    )


@pytest.fixture
def sample_admin_user() -> User:
    """Sample admin user for testing."""
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        username="admin",
        email="admin@example.com",
        role=UserRole.ADMIN,
        is_active=True,
    )


@pytest.fixture
def inactive_user() -> User:
    """Inactive user for testing."""
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
        username="inactive",
        email="inactive@example.com",
        role=UserRole.USER,
        is_active=False,
    )


@pytest.fixture
def login_credentials() -> dict[str, str]:
    """Sample login credentials."""
    return {"username": "testuser", "password": "password123"}


@pytest.fixture
def admin_login_credentials() -> dict[str, str]:
    """Sample admin login credentials."""
    return {"username": "admin", "password": "admin123"}


@pytest.fixture
def test_client() -> Client:
    """Test client for API testing."""
    from filomesa.infrastructure.server.factory import create_app
    from filomesa.presentation.config_factory import (
        create_api_routing_config,
        create_app_info,
        create_static_file_paths,
    )
    from tests.settings_factory import make_test_settings

    settings = make_test_settings()

    # Create app for testing
    app = create_app(
        settings=settings,
        dev_frontend_ports=[],
        dev_hosts=[],
        app_info=create_app_info(),
        static_file_paths=create_static_file_paths(),
        api_routing_config=create_api_routing_config(),
        recovery_sweep_runner=_noop_recovery_sweep_runner,
    )  # This will be mocked in actual tests
    return make_http_test_client(app)


_STORAGE_ENV_VARS = [
    "FILOMESA_STORAGE__BUCKET",
    "FILOMESA_STORAGE__ENDPOINT_URL",
    "FILOMESA_STORAGE__ACCESS_KEY_ID",
    "FILOMESA_STORAGE__SECRET_ACCESS_KEY",
    "FILOMESA_STORAGE__REGION",
]


@pytest.fixture(autouse=True)
def required_runtime_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide required runtime inputs unless a test explicitly removes them."""
    for var in _STORAGE_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-token-pepper-000000")
    monkeypatch.setenv("FILOMESA_STORAGE__BUCKET", "test-media")
