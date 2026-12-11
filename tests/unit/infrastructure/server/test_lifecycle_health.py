"""Tests for lifecycle database health checks."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorState
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.runtime_database_permissions import (
    RuntimeDatabasePermissionIssue,
    RuntimeDatabasePermissionReport,
)
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from filomesa.infrastructure.server.lifecycle import lifespan


class TestDatabaseHealthCheck:
    """Test cases for database health check."""

    @pytest.mark.asyncio
    async def test_database_health_check_failure_raises_error(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that database health check failure raises RuntimeError."""
        mock_database_provisioning_manager.check_database_connection.return_value = False

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            with pytest.raises(RuntimeError, match="Database connection is not available"):
                async with lifespan(app):
                    pass
            assert not app.state.runtime_ready
            assert app.state.runtime_supervisor_state.state == SupervisorState.FAILED_START
            assert app.state.runtime_supervisor_state.exit_code == 1
            mock_db_manager.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_schema_drift_raises_error(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that schema drift detected during startup raises RuntimeError."""
        from filomesa.infrastructure.database.schema_verification import SchemaDrift

        drift_with_issues = SchemaDrift(extra_tables=["some_table"])
        mock_database_provisioning_manager.check_schema = AsyncMock(return_value=drift_with_issues)

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            with pytest.raises(
                RuntimeError,
                match="Expected database baseline: current SQLModel metadata and current database artifacts.",
            ):
                async with lifespan(app):
                    pass

    @pytest.mark.asyncio
    async def test_runtime_permission_drift_raises_error(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        permission_report = RuntimeDatabasePermissionReport(
            issues=(
                RuntimeDatabasePermissionIssue(
                    object_name="litellm_catalog_cache",
                    missing_privileges=("SELECT",),
                ),
            )
        )

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger"),
            patch(
                "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
                new=AsyncMock(return_value=permission_report),
            ),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock()) as load_configs,
        ):
            with pytest.raises(AppException, match="litellm_catalog_cache"):
                async with lifespan(app):
                    pass

        load_configs.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_migration_mismatch_stops_startup_without_mutation(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
        mock_database_migration_head: AsyncMock,
    ) -> None:
        mock_database_migration_head.return_value = DatabaseMigrationState(
            status=MigrationHeadStatus.KNOWN_OLDER,
            expected_head="f2a6c9d1e4b7",
            current_revisions=("20260801_0001",),
        )

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock()) as load_configs,
            patch("filomesa.infrastructure.database.migrations.command.stamp") as stamp,
            patch("filomesa.infrastructure.database.migrations.command.upgrade") as upgrade,
        ):
            with pytest.raises(RuntimeError, match="Status: known_older"):
                async with lifespan(app):
                    pass

        load_configs.assert_not_awaited()
        stamp.assert_not_called()
        upgrade.assert_not_called()

    @pytest.mark.asyncio
    async def test_startup_cleanup_failure_does_not_replace_primary_failure(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """The startup error remains primary when closing a partial resource fails."""
        mock_database_provisioning_manager.check_database_connection.return_value = False
        mock_db_manager.close.side_effect = RuntimeError("close failed")

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            with pytest.raises(RuntimeError, match="Database connection is not available"):
                async with lifespan(app):
                    pass

        supervisor = app.state.runtime_supervisor_state
        assert supervisor.primary_cause == "RuntimeError"
        assert supervisor.secondary_causes == ("database:RuntimeError",)

    @pytest.mark.asyncio
    async def test_database_health_check_uses_database_provisioning_manager(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that database health check uses the provisioning manager."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ) as mock_create_provisioning_manager,
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            async with lifespan(app):
                mock_create_provisioning_manager.assert_called_once_with(mock_db_manager, app.state.settings)

    @pytest.mark.asyncio
    async def test_runtime_write_epoch_mismatch_fails_startup_before_recovery_or_storage(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
        mock_runtime_write_epoch_readiness: AsyncMock,
    ) -> None:
        """Runtime write epoch mismatch must fail before protected startup writes can run."""
        mock_runtime_write_epoch_readiness.return_value = RuntimeWriteEpochReadiness(
            status=RuntimeWriteEpochReadinessStatus.MISMATCH,
            active_epoch_id=UUID("00000000-0000-0000-0000-000000000123"),
            release_identity="release-a",
            release_generation=4,
        )
        token = app.state.settings.runtime_write.epoch_token.get_secret_value()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_provider_configs",
                new=AsyncMock(return_value=[]),
            ) as load_provider_configs,
            patch(
                "filomesa.infrastructure.server.lifecycle.run_mandatory_recovery_sweep",
                new=AsyncMock(),
            ) as recovery_sweep,
        ):
            with pytest.raises(RuntimeError) as exc_info:
                async with lifespan(app):
                    pass

        message = str(exc_info.value)
        assert "status=mismatch" in message
        assert "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN" in message
        assert token not in message
        assert "00000000-0000-0000-0000-000000000123" in message
        assert app.state.runtime_ready is False
        load_provider_configs.assert_not_awaited()
        recovery_sweep.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_runtime_write_epoch_unavailable_fails_startup_without_database_details(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
        mock_runtime_write_epoch_readiness: AsyncMock,
    ) -> None:
        """Missing readiness migration must fail closed without surfacing DB credentials."""
        mock_runtime_write_epoch_readiness.side_effect = AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Restore the current database artifacts with the provisioning owner, then rerun "
            "`task db:check:runtime-write`.",
        )

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_provider_configs",
                new=AsyncMock(return_value=[]),
            ) as load_provider_configs,
        ):
            with pytest.raises(RuntimeError) as exc_info:
                async with lifespan(app):
                    pass

        message = str(exc_info.value)
        assert "current database artifacts" in message
        assert "`task db:check:runtime-write`" in message
        assert "postgresql" not in message
        assert "secret" not in message
        assert app.state.runtime_ready is False
        load_provider_configs.assert_not_awaited()
