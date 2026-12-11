from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_lifespan_shutdown_registry_error() -> None:
    """Verify that lifespan shutdown handles background task supervisor shutdown cleanly."""
    app = MagicMock()
    app.state = MagicMock()
    app.state.image_transformer = None
    app.state.retired_image_transformers = []

    mock_supervisor = AsyncMock()
    app.state.background_task_supervisor = mock_supervisor

    app.state.httpx_client = AsyncMock()
    app.state.settings = MagicMock()
    app.state.settings.logging.level = "INFO"
    app.state.settings.logging.format = "JSON"
    app.state.settings.storage.backend = "local"
    app.state.database_provisioning_manager = MagicMock()
    app.state.database_provisioning_manager.check_database_health.return_value = True
    app.state.database_provisioning_manager.check_database_connection = AsyncMock(return_value=True)
    app.state.database_provisioning_manager.check_active_admin_user = AsyncMock(return_value=True)
    drift = MagicMock()
    drift.has_drift = False
    app.state.database_provisioning_manager.check_schema.return_value = drift

    import filomesa.infrastructure.server.lifecycle as lifecycle_module
    from filomesa.infrastructure.server.lifecycle import lifespan

    with (
        patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=MagicMock()),
        patch(
            "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
            return_value=MagicMock(),
        ),
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch(
            "filomesa.infrastructure.workflow_presets.file_repository.FileWorkflowPresetRepository",
            return_value=MagicMock(),
        ),
        patch.object(lifecycle_module, "_initialize_services", new_callable=AsyncMock),
        patch.object(lifecycle_module, "run_mandatory_recovery_sweep", new_callable=AsyncMock),
        patch.object(lifecycle_module, "_load_provider_configs", return_value=[]),
        patch.object(lifecycle_module, "_register_providers", return_value=None),
        patch.dict("os.environ", {"FILOMESA_WORKFLOW_PRESETS_DIR": "/nonexistent"}),
    ):
        async with lifespan(app):
            pass

        # Should exit cleanly and call supervisor stop
        mock_supervisor.stop.assert_called_once()


@pytest.mark.asyncio
async def test_lifespan_shutdown_timeout_and_gather_error() -> None:
    """Verify that lifespan shutdown handles supervisor stop failure safely."""
    app = MagicMock()
    app.state = MagicMock()
    app.state.image_transformer = None
    app.state.retired_image_transformers = []

    mock_supervisor = AsyncMock()
    mock_supervisor.stop.side_effect = Exception("Supervisor stop failure simulated")
    app.state.background_task_supervisor = mock_supervisor

    app.state.httpx_client = AsyncMock()
    app.state.settings = MagicMock()
    app.state.settings.logging.level = "INFO"
    app.state.settings.logging.format = "JSON"
    app.state.settings.storage.backend = "local"
    app.state.database_provisioning_manager = MagicMock()
    app.state.database_provisioning_manager.check_database_health.return_value = True
    app.state.database_provisioning_manager.check_database_connection = AsyncMock(return_value=True)
    app.state.database_provisioning_manager.check_active_admin_user = AsyncMock(return_value=True)
    drift = MagicMock()
    drift.has_drift = False
    app.state.database_provisioning_manager.check_schema.return_value = drift

    import filomesa.infrastructure.server.lifecycle as lifecycle_module
    from filomesa.infrastructure.server.lifecycle import lifespan

    with (
        patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=MagicMock()),
        patch(
            "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
            return_value=MagicMock(),
        ),
        patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
        patch(
            "filomesa.infrastructure.workflow_presets.file_repository.FileWorkflowPresetRepository",
            return_value=MagicMock(),
        ),
        patch.object(lifecycle_module, "_initialize_services", new_callable=AsyncMock),
        patch.object(lifecycle_module, "run_mandatory_recovery_sweep", new_callable=AsyncMock),
        patch.object(lifecycle_module, "_load_provider_configs", return_value=[]),
        patch.object(lifecycle_module, "_register_providers", return_value=None),
        patch.dict("os.environ", {"FILOMESA_WORKFLOW_PRESETS_DIR": "/nonexistent"}),
    ):
        async with lifespan(app):
            app.state.background_task_supervisor = mock_supervisor

    # Should exit cleanly without raising Exception
    mock_supervisor.stop.assert_called_once()
