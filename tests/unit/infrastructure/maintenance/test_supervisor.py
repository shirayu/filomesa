"""Tests for AsyncTaskSupervisor and BackgroundTaskSupervisor."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor


@pytest.mark.asyncio
async def test_background_task_supervisor_lifecycle() -> None:
    """Test standard submission, tracking, and completion of background tasks."""
    supervisor = BackgroundTaskSupervisor()
    task_done = asyncio.Event()
    allow_completion = asyncio.Event()

    async def sample_task() -> None:
        await allow_completion.wait()
        task_done.set()

    run_id = supervisor.submit("sample_task", sample_task())
    assert run_id.startswith("task_")

    # Check metadata
    metadata = supervisor.active_tasks_metadata
    assert len(metadata) == 1
    assert metadata[0]["name"] == "sample_task"
    assert metadata[0]["run_id"] == run_id

    allow_completion.set()
    await task_done.wait()
    await asyncio.gather(*supervisor._tasks)

    assert len(supervisor.active_tasks_metadata) == 0
    await supervisor.stop()


@pytest.mark.asyncio
async def test_background_task_supervisor_stop_is_idempotent() -> None:
    """Calling stop twice returns immediately on the second call."""
    supervisor = BackgroundTaskSupervisor()

    await supervisor.stop()
    await supervisor.stop()

    assert supervisor.is_stopping is True


@pytest.mark.asyncio
async def test_background_task_supervisor_exception_isolation() -> None:
    """Test that failed tasks do not propagate exceptions or crash the supervisor."""
    supervisor = BackgroundTaskSupervisor()
    task_done = asyncio.Event()

    async def failing_task() -> None:
        try:
            raise ValueError("Deliberate error")
        finally:
            task_done.set()

    supervisor.submit("failing_task", failing_task())
    await task_done.wait()
    await asyncio.gather(*supervisor._tasks)

    assert len(supervisor.active_tasks_metadata) == 0
    await supervisor.stop()


@pytest.mark.asyncio
async def test_background_task_supervisor_shutdown_wait_and_cancel() -> None:
    """Test graceful shutdown and cancellation of slow tasks."""
    # 1. Graceful Wait
    supervisor1 = BackgroundTaskSupervisor(shutdown_grace_seconds=1.0)
    task1_done = asyncio.Event()
    allow_task1_completion = asyncio.Event()

    async def slow_task1() -> None:
        await allow_task1_completion.wait()
        task1_done.set()

    supervisor1.submit("slow_task1", slow_task1())
    allow_task1_completion.set()
    await supervisor1.stop()

    assert task1_done.is_set()
    assert supervisor1.active_tasks_metadata == []

    # 2. Timeout Cancellation
    supervisor2 = BackgroundTaskSupervisor(shutdown_grace_seconds=0.1)
    task2_done = asyncio.Event()
    task2_cancelled = asyncio.Event()
    task2_started = asyncio.Event()

    async def slow_task2() -> None:
        try:
            task2_started.set()
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            task2_cancelled.set()
            raise

    supervisor2.submit("slow_task2", slow_task2())
    await task2_started.wait()
    with patch(
        "filomesa.infrastructure.maintenance.supervisor.asyncio.wait",
        new=AsyncMock(return_value=(set(), set(supervisor2._tasks))),
    ):
        await supervisor2.stop()

    assert not task2_done.is_set()
    assert task2_cancelled.is_set()


@pytest.mark.asyncio
async def test_background_task_supervisor_cancels_multiple_pending_tasks() -> None:
    """Cancellation walks every pending task after the grace period expires."""
    supervisor = BackgroundTaskSupervisor(shutdown_grace_seconds=0.05)
    task_cancelled = [asyncio.Event(), asyncio.Event()]
    tasks_started = asyncio.Event()
    started_count = 0

    async def slow_task(index: int) -> None:
        nonlocal started_count
        try:
            started_count += 1
            if started_count == 2:
                tasks_started.set()
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            task_cancelled[index].set()
            raise

    supervisor.submit("slow_task_1", slow_task(0))
    supervisor.submit("slow_task_2", slow_task(1))
    await tasks_started.wait()

    with patch(
        "filomesa.infrastructure.maintenance.supervisor.asyncio.wait",
        new=AsyncMock(return_value=(set(), set(supervisor._tasks))),
    ):
        await supervisor.stop()

    assert supervisor.active_tasks_metadata == []
    assert all(event.is_set() for event in task_cancelled)


@pytest.mark.asyncio
async def test_async_task_supervisor_skips_cancelling_already_done_pending_task() -> None:
    """The cancellation loop tolerates a task that completed after wait returned."""
    supervisor = BackgroundTaskSupervisor(shutdown_grace_seconds=0.05)

    async def done() -> None:
        return None

    task = asyncio.create_task(done())
    await task
    supervisor._tasks.add(task)

    with patch(
        "filomesa.infrastructure.maintenance.supervisor.asyncio.wait",
        new=AsyncMock(return_value=(set(), {task})),
    ):
        await supervisor.stop()

    assert task.done()
    assert not task.cancelled()


@pytest.mark.asyncio
async def test_background_task_supervisor_shutdown_rejects_submit() -> None:
    """Test that supervisor rejects new submissions after stop() has been initiated."""
    supervisor = BackgroundTaskSupervisor()

    async def dummy() -> None:
        pass

    await supervisor.stop()

    coro = dummy()
    try:
        with pytest.raises(AppException) as exc_info:
            supervisor.submit("dummy", coro)
    finally:
        coro.close()

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_lifespan_shutdown_waits_for_delete_tasks() -> None:
    """Background task supervisor drains submitted tasks during lifespan shutdown."""
    from unittest.mock import MagicMock

    app = MagicMock()
    app.state = MagicMock()

    task_done = asyncio.Event()
    allow_cleanup = asyncio.Event()

    async def slow_cleanup() -> None:
        await allow_cleanup.wait()
        task_done.set()

    provider = MagicMock()
    mock_registry = MagicMock()
    mock_registry.list_provider_ids.return_value = ["test_prov"]
    mock_registry.get.return_value = provider

    app.state.provider_registry = mock_registry
    app.state.httpx_client = AsyncMock()
    app.state.db_manager = MagicMock()
    app.state.database_provisioning_manager = MagicMock()
    app.state.database_provisioning_manager.check_database_health.return_value = True
    app.state.database_provisioning_manager.check_database_connection.return_value = True
    app.state.database_provisioning_manager.check_active_admin_user.return_value = True
    drift = MagicMock()
    drift.has_drift = False
    app.state.database_provisioning_manager.check_schema.return_value = drift
    app.state.settings = MagicMock()
    app.state.settings.database.url = "postgresql+asyncpg://test:test@localhost/test"
    app.state.settings.logging.level = "INFO"
    app.state.settings.logging.format = "JSON"
    app.state.settings.auth.access_session_expire_seconds = 300
    app.state.settings.auth.refresh_token_expire_seconds = 3000
    app.state.settings.auth.refresh_token_hash_pepper.get_secret_value.return_value = "test-refresh-pepper-000000000000"
    app.state.settings.auth.auth_session_token_hash_pepper.get_secret_value.return_value = (
        "test-session-pepper-000000000000"
    )
    app.state.settings.storage.bucket = "test-media"
    app.state.settings.maintenance.shutdown_grace_seconds = 10
    app.state.settings.maintenance.enabled = False
    app.state.settings.maintenance.image_transformer.max_workers = 2
    app.state.settings.maintenance.image_transformer.queue_limit = 8
    app.state.settings.maintenance.image_transformer.acquire_timeout = 5.0
    app.state.settings.maintenance.image_transformer.transform_timeout = 60.0
    app.state.settings.maintenance.password_hasher.max_workers = 2
    app.state.settings.maintenance.password_hasher.queue_limit = 8
    app.state.settings.maintenance.password_hasher.acquire_timeout = 5.0
    app.state.settings.maintenance.password_hasher.call_timeout = 10.0
    app.state.storage_service = AsyncMock()
    app.state.storage_service.check_health.return_value = True
    app.state.maintenance_job_registrar = None

    async def recovery_sweep_runner(sweeping_app: object) -> None:
        del sweeping_app

    app.state.recovery_sweep_runner = recovery_sweep_runner

    import filomesa.infrastructure.server.lifecycle as lifecycle_module
    from filomesa.infrastructure.server.lifecycle import lifespan

    mock_db = MagicMock()
    mock_db.create_tables = AsyncMock()
    from datetime import datetime

    from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus

    mock_database_provisioning_manager = MagicMock()
    mock_database_provisioning_manager.check_database_health = AsyncMock(return_value=True)
    mock_database_provisioning_manager.check_database_connection = AsyncMock(return_value=True)
    mock_database_provisioning_manager.check_active_admin_user = AsyncMock(return_value=True)
    mock_database_provisioning_manager.check_installation_state = AsyncMock(
        return_value=InstallationState(
            status=InstallationStatus.COMPLETED, created_at=datetime.now(), completed_at=datetime.now()
        )
    )
    drift2 = MagicMock()
    drift2.has_drift = False
    mock_database_provisioning_manager.check_schema = AsyncMock(return_value=drift2)
    readiness = RuntimeWriteEpochReadiness(
        status=RuntimeWriteEpochReadinessStatus.MATCH,
        active_epoch_id=None,
        release_identity=None,
        release_generation=None,
    )
    migration_state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="f2a6c9d1e4b7",
        current_revisions=("f2a6c9d1e4b7",),
    )

    with (
        patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db),
        patch(
            "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
            return_value=mock_database_provisioning_manager,
        ),
        patch("filomesa.infrastructure.providers.provider_registry.ProviderRegistry", return_value=mock_registry),
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch(
            "filomesa.infrastructure.workflow_presets.file_repository.FileWorkflowPresetRepository",
            return_value=MagicMock(),
        ),
        patch.object(lifecycle_module, "_load_provider_configs", return_value=[]),
        patch.object(lifecycle_module, "_load_litellm_catalog_settings", new=AsyncMock()),
        patch.object(lifecycle_module, "_load_litellm_catalog_cache", new=AsyncMock(return_value=None)),
        patch.object(lifecycle_module, "_register_providers", return_value=None),
        patch.object(
            lifecycle_module,
            "check_runtime_database_migration_head",
            new=AsyncMock(return_value=migration_state),
        ),
        patch.object(
            lifecycle_module,
            "check_runtime_write_epoch_readiness_for_manager",
            new=AsyncMock(return_value=readiness),
        ),
        patch(
            "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
            new=AsyncMock(return_value=MagicMock(is_ready=True)),
        ),
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        patch.dict("os.environ", {"FILOMESA_WORKFLOW_PRESETS_DIR": "/nonexistent"}),
    ):
        async with lifespan(app):
            app.state.background_task_supervisor.submit("slow_cleanup", slow_cleanup())
            allow_cleanup.set()

    assert task_done.is_set()
    assert len(app.state.background_task_supervisor._tasks) == 0


@pytest.mark.asyncio
async def test_stop_background_task_supervisor_no_supervisor() -> None:  # lint: allow-no-assert - no-supervisor no-op
    """Stopping background tasks is a no-op when no supervisor is initialized."""
    from unittest.mock import MagicMock

    from filomesa.infrastructure.server.maintenance_lifecycle import stop_background_task_supervisor

    app = MagicMock()
    app.state = MagicMock(spec=[])
    await stop_background_task_supervisor(app)
