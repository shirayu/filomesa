"""Tests for maintenance lifecycle wiring."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.infrastructure.server.lifecycle import lifespan
from filomesa.infrastructure.server.maintenance_lifecycle import (
    dispatch_maintenance_jobs,
    start_maintenance_scheduler,
    stop_background_task_supervisor,
    stop_maintenance_scheduler,
)
from tests.unit.infrastructure.server.startup_report_contract_fixture import UNSAFE_OUTPUT_SENTINELS


def test_dispatch_maintenance_jobs_without_scheduler_is_noop() -> None:  # lint: allow-no-assert - no-scheduler no-op
    """Registration is a no-op before the scheduler is initialized."""
    app = MagicMock()
    app.state = MagicMock(spec=[])

    dispatch_maintenance_jobs(app)


def test_start_maintenance_scheduler_without_scheduler_logs_warning(app: FastAPI) -> None:
    """Startup handles a missing scheduler without raising."""
    mock_logger = MagicMock()

    with patch("filomesa.infrastructure.server.maintenance_lifecycle.get_logger", return_value=mock_logger):
        start_maintenance_scheduler(app)

    assert mock_logger.warning.called


@pytest.mark.asyncio
async def test_export_runner_shutdown_errors_are_logged_and_suppressed(app: FastAPI) -> None:
    mock_logger = MagicMock()

    async def stop_runner() -> None:
        raise RuntimeError("runner shutdown failed")

    app.state.export_job_runner = MagicMock()
    app.state.export_job_runner.stop = stop_runner

    with patch("filomesa.infrastructure.server.maintenance_lifecycle.get_logger", return_value=mock_logger):
        await stop_background_task_supervisor(app)

    mock_logger.error.assert_called_once()
    assert mock_logger.error.call_args.args[0] == "Error stopping export job runner: %s"
    assert isinstance(mock_logger.error.call_args.args[1], RuntimeError)


def test_maintenance_failure_log_excludes_raw_exception_data(app: FastAPI) -> None:
    mock_logger = MagicMock()
    app.state.maintenance_scheduler = MagicMock()
    unsafe_message = " | ".join(UNSAFE_OUTPUT_SENTINELS)

    with (
        patch("filomesa.infrastructure.server.maintenance_lifecycle.get_logger", return_value=mock_logger),
        patch(
            "filomesa.infrastructure.server.maintenance_lifecycle.dispatch_maintenance_jobs",
            side_effect=RuntimeError(unsafe_message),
        ),
    ):
        start_maintenance_scheduler(app)

    output = " ".join(
        " ".join(str(value) for value in (*call.args, *call.kwargs.values()))
        for call in mock_logger.error.call_args_list
    )
    assert mock_logger.error.call_count == 1
    assert "maintenance" in output.lower()
    assert "RuntimeError" in output
    assert "diagnostic_id" in output
    for sentinel in UNSAFE_OUTPUT_SENTINELS:
        assert sentinel not in output


@pytest.mark.asyncio
async def test_stop_maintenance_scheduler_without_scheduler_is_noop() -> None:  # lint: allow-no-assert - no-scheduler
    """Shutdown is a no-op before the scheduler is initialized."""
    app = MagicMock()
    app.state = MagicMock(spec=[])

    await stop_maintenance_scheduler(app)


class TestMaintenanceLifecycle:
    """Test cases for maintenance lifecycle startup and shutdown."""

    @pytest.mark.asyncio
    async def test_startup_initializes_and_starts_maintenance_scheduler(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Startup should wire maintenance scheduler and background task supervisor."""
        from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler
        from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch.object(InProcessMaintenanceScheduler, "start", autospec=True) as mock_scheduler_start,
        ):
            async with lifespan(app):
                assert isinstance(app.state.maintenance_scheduler, InProcessMaintenanceScheduler)
                assert isinstance(app.state.background_task_supervisor, BackgroundTaskSupervisor)
                assert app.state.maintenance_scheduler.shutdown_grace_seconds == 10.0
                assert app.state.background_task_supervisor.shutdown_grace_seconds == 10.0
                mock_scheduler_start.assert_called_once_with(app.state.maintenance_scheduler)

    @pytest.mark.asyncio
    async def test_startup_skips_maintenance_scheduler_when_disabled(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Disabled maintenance settings should skip job registration and scheduler start."""
        from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler

        app.state.settings.maintenance.enabled = False

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch("filomesa.infrastructure.server.maintenance_lifecycle.dispatch_maintenance_jobs") as mock_register,
            patch.object(InProcessMaintenanceScheduler, "start", autospec=True) as mock_scheduler_start,
        ):
            async with lifespan(app):
                mock_register.assert_not_called()
                mock_scheduler_start.assert_not_called()

    @pytest.mark.asyncio
    async def test_startup_continues_when_maintenance_start_fails(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Maintenance startup failures should be logged without aborting app startup."""
        mock_logger = MagicMock()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.maintenance_lifecycle.get_logger", return_value=mock_logger),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.maintenance_lifecycle.dispatch_maintenance_jobs",
                side_effect=RuntimeError("boom"),
            ),
        ):
            async with lifespan(app):
                assert hasattr(app.state, "chat_service")

        assert any("Maintenance scheduler failed to start" in str(call) for call in mock_logger.error.call_args_list)

    @pytest.mark.asyncio
    async def test_shutdown_stops_scheduler_before_background_supervisor(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Shutdown should stop scheduled jobs before short-lived provider cleanup tasks."""
        stop_order: list[str] = []
        scheduler = MagicMock()
        scheduler.start = MagicMock()
        scheduler.stop = AsyncMock(side_effect=lambda: stop_order.append("scheduler"))
        supervisor = MagicMock()
        supervisor.stop = AsyncMock(side_effect=lambda: stop_order.append("supervisor"))

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.maintenance.scheduler.InProcessMaintenanceScheduler",
                return_value=scheduler,
            ),
            patch(
                "filomesa.infrastructure.maintenance.supervisor.BackgroundTaskSupervisor",
                return_value=supervisor,
            ),
        ):
            async with lifespan(app):
                pass

        assert stop_order == ["scheduler", "supervisor"]
