"""Startup readiness and mandatory-recovery/maintenance independence coverage."""

from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorState
from filomesa.infrastructure.server.lifecycle import lifespan
from tests.unit.infrastructure.server.lifecycle_test_utils import apply_lifespan_patches


class TestStartupReadinessDuringSweep:
    """`recovery.startup-readiness`: readiness stays false until the sweep succeeds."""

    @pytest.mark.asyncio
    async def test_readiness_is_false_while_sweep_runs_and_true_only_after(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        readiness_samples: list[bool] = []

        async def sampling_sweep_runner(sweeping_app: FastAPI) -> None:
            readiness_samples.append(sweeping_app.state.runtime_ready)

        app.state.recovery_sweep_runner = sampling_sweep_runner

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            async with lifespan(app):
                readiness_samples.append(app.state.runtime_ready)
                assert app.state.runtime_ready is True

        assert readiness_samples == [False, True]

    @pytest.mark.asyncio
    async def test_sweep_failure_keeps_readiness_false_and_enters_fatal_cleanup(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        async def failing_sweep_runner(sweeping_app: FastAPI) -> None:
            del sweeping_app
            raise RuntimeError("sweep failed")

        app.state.recovery_sweep_runner = failing_sweep_runner

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            with pytest.raises(RuntimeError, match="Backend startup failed"):
                async with lifespan(app):
                    pass

        assert app.state.runtime_ready is False
        assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_START
        assert app.state.runtime_supervisor_state.exit_code == 1
        mock_db_manager.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_missing_sweep_runner_keeps_readiness_false_and_enters_fatal_cleanup(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        app.state.recovery_sweep_runner = None

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            with pytest.raises(AppException, match="Mandatory recovery sweep runner is not configured"):
                async with lifespan(app):
                    pass

        assert app.state.runtime_ready is False
        assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_START
        assert app.state.runtime_supervisor_state.exit_code == 1
        mock_db_manager.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_sweep_never_runs_after_startup_already_failed(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """The sweep must not run once earlier startup work has already failed."""
        mock_database_provisioning_manager.check_database_connection.return_value = False
        sweep_runner = AsyncMock()
        app.state.recovery_sweep_runner = sweep_runner

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            with pytest.raises(RuntimeError, match="Database connection is not available"):
                async with lifespan(app):
                    pass

        sweep_runner.assert_not_awaited()


class TestMandatoryRecoveryIndependentOfMaintenance:
    """`recovery.maintenance-independent`: maintenance settings never gate the sweep."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("maintenance_enabled", [True, False])
    async def test_sweep_runs_regardless_of_maintenance_enabled(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
        maintenance_enabled: bool,
    ) -> None:
        app.state.settings = app.state.settings.model_copy(
            update={"maintenance": app.state.settings.maintenance.model_copy(update={"enabled": maintenance_enabled})}
        )
        sweep_runner = AsyncMock()
        app.state.recovery_sweep_runner = sweep_runner

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            async with lifespan(app):
                pass

        sweep_runner.assert_awaited_once_with(app)

    @pytest.mark.asyncio
    async def test_sweep_runs_before_and_independent_of_maintenance_scheduler_start(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """The sweep must already have run by the time the optional scheduler starts."""
        call_order: list[str] = []

        async def recording_sweep_runner(sweeping_app: FastAPI) -> None:
            del sweeping_app
            call_order.append("sweep")

        app.state.recovery_sweep_runner = recording_sweep_runner

        def _record_maintenance_scheduler_start(_app: FastAPI) -> None:
            call_order.append("maintenance_scheduler_start")

        with ExitStack() as stack:
            apply_lifespan_patches(stack, mock_db_manager, mock_database_provisioning_manager, mock_openai_client)
            stack.enter_context(
                patch(
                    "filomesa.infrastructure.server.lifecycle.start_maintenance_scheduler",
                    side_effect=_record_maintenance_scheduler_start,
                )
            )
            async with lifespan(app):
                pass

        assert call_order == ["sweep", "maintenance_scheduler_start"]
