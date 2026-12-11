"""Shared fixtures for lifecycle tests."""

from collections.abc import Generator
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.database.migrations import (
    DatabaseMigrationState,
    MigrationHeadStatus,
)
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from tests.settings_factory import make_test_settings


@pytest.fixture
def app() -> FastAPI:
    """FastAPI application instance."""
    app = FastAPI()
    app.state.settings = make_test_settings()
    app.state.recovery_sweep_runner = _stub_recovery_sweep_runner
    return app


@pytest.fixture(autouse=True)
def mock_catalog_loaders(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep lifecycle unit tests from opening sessions against mocked engines."""
    monkeypatch.setattr(
        "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
        AsyncMock(return_value=LiteLLMCatalogSettings()),
    )
    monkeypatch.setattr(
        "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_cache",
        AsyncMock(return_value=None),
    )


async def _stub_recovery_sweep_runner(app: FastAPI) -> None:
    """No-op recovery sweep for lifecycle unit tests.

    Real recovery sweep behavior against `RuntimeWriteUnitOfWork` is covered
    by dedicated recovery sweep tests; these lifecycle tests mock
    `db_manager.engine`, which cannot back a real runtime-write session.
    """
    del app


@pytest.fixture
def mock_db_manager() -> MagicMock:
    """Mock DatabaseManager."""
    manager = MagicMock()
    manager.get_session = AsyncMock()
    manager.create_tables = AsyncMock()
    manager.close = AsyncMock()
    return manager


@pytest.fixture
def mock_database_provisioning_manager() -> MagicMock:
    """Mock DatabaseProvisioningManager."""
    manager = MagicMock()
    from filomesa.infrastructure.database.schema_verification import SchemaDrift

    manager.check_database_health = AsyncMock(return_value=True)
    manager.check_database_connection = AsyncMock(return_value=True)
    manager.check_active_admin_user = AsyncMock(return_value=True)
    manager.check_installation_state = AsyncMock(
        return_value=InstallationState(status=InstallationStatus.COMPLETED, created_at=datetime.now())
    )
    manager.check_schema = AsyncMock(return_value=SchemaDrift())
    return manager


@pytest.fixture
def mock_openai_client() -> MagicMock:
    """Mock AsyncOpenAI client."""
    return MagicMock()


@pytest.fixture(autouse=True)
def mock_workflow_preset_repository() -> Generator[MagicMock]:
    """Mock FileWorkflowPresetRepository to avoid filesystem access in lifecycle tests."""
    mock_repo = MagicMock()
    with (
        patch.dict("os.environ", {"FILOMESA_WORKFLOW_PRESETS_DIR": "/nonexistent/workflow_presets"}),
        patch(
            "filomesa.infrastructure.workflow_presets.file_repository.FileWorkflowPresetRepository",
            return_value=mock_repo,
        ),
    ):
        yield mock_repo


@pytest.fixture(autouse=True)
def mock_storage_check_health(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub S3 health checks to avoid real I/O in lifecycle tests.

    Uses `monkeypatch` (not `patch(...)` as a context manager) so teardown
    shares the same LIFO stack as any test-local `monkeypatch.setattr` on
    the same attribute; interleaving a `with patch(...)` fixture teardown
    with a test's `monkeypatch.setattr` teardown can restore the two in the
    wrong order and leave the attribute patched after the test ends.
    """
    monkeypatch.setattr(
        "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
        AsyncMock(return_value=True),
    )


@pytest.fixture(autouse=True)
def mock_runtime_write_epoch_readiness() -> Generator[AsyncMock]:
    """Stub runtime write epoch readiness for lifecycle tests with mocked DB engines."""
    readiness = RuntimeWriteEpochReadiness(
        status=RuntimeWriteEpochReadinessStatus.MATCH,
        active_epoch_id=None,
        release_identity=None,
        release_generation=None,
    )
    checker = AsyncMock(return_value=readiness)
    with patch(
        "filomesa.infrastructure.server.lifecycle.check_runtime_write_epoch_readiness_for_manager",
        checker,
    ):
        yield checker


@pytest.fixture(autouse=True)
def mock_runtime_database_permissions() -> Generator[AsyncMock]:
    """Stub runtime database permission checks for lifecycle tests with mocked DB engines."""
    from filomesa.infrastructure.database.runtime_database_permissions import RuntimeDatabasePermissionReport

    checker = AsyncMock(return_value=RuntimeDatabasePermissionReport(issues=()))
    with patch(
        "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
        checker,
    ):
        yield checker


@pytest.fixture(autouse=True)
def mock_database_migration_head() -> Generator[AsyncMock]:
    """Stub the runtime-bound revision check for lifecycle tests."""
    state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="f2a6c9d1e4b7",
        current_revisions=("f2a6c9d1e4b7",),
    )
    checker = AsyncMock(return_value=state)
    with patch(
        "filomesa.infrastructure.server.lifecycle.check_runtime_database_migration_head",
        checker,
    ):
        yield checker
