"""Tests for startup prerequisite ordering."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.server.lifecycle import lifespan


@pytest.mark.asyncio
async def test_startup_reports_migration_before_querying_active_admin(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """An old schema must produce migration remediation before model queries run."""
    old_database = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head="current_head",
        current_revisions=("old_head",),
    )
    mock_database_provisioning_manager.check_active_admin_user.side_effect = RuntimeError("users.expires_at is missing")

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
            "filomesa.infrastructure.server.lifecycle.check_runtime_database_migration_head",
            new=AsyncMock(return_value=old_database),
        ),
    ):
        with pytest.raises(RuntimeError):
            async with lifespan(app):
                pass

    report = app.state.startup_report_transport_state.primary
    assert report is not None
    assert report.kind.value == "database_migration"
    mock_database_provisioning_manager.check_active_admin_user.assert_not_awaited()


@pytest.mark.asyncio
async def test_startup_rejects_pending_installation_without_querying_admin(
    app: FastAPI,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """Startup must stop with an installation report before administrator checks."""
    mock_database_provisioning_manager.check_installation_state.return_value = InstallationState(
        status=InstallationStatus.PENDING,
        created_at=datetime.now(),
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
        patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        patch(
            "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
            new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
        ),
    ):
        with pytest.raises(RuntimeError, match="finish setup"):
            async with lifespan(app):
                pass

    report = app.state.startup_report_transport_state.primary
    assert report is not None
    assert report.kind.value == "database_installation"
    assert report.message_key.value == "database_installation"
    mock_database_provisioning_manager.check_active_admin_user.assert_not_awaited()
