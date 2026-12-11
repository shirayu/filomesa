"""Tests for lifecycle logging."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.infrastructure.server.lifecycle import _safe_startup_message, lifespan
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupFailureKind,
    StartupMessageKey,
    build_expected_startup_report,
)


def test_safe_startup_message_omits_detail_suffix_when_report_has_no_details() -> None:
    report = build_expected_startup_report(
        kind=StartupFailureKind.DATABASE_CONNECTION,
        error_code=DatabaseErrorCode.CONNECTION_ERROR,
        message_key=StartupMessageKey.DATABASE_CONNECTION,
        check_id=StartupCheckId.DATABASE_CONNECTION,
    )

    assert _safe_startup_message(report) == "Backend startup failed (database_connection)."


class TestLogging:
    """Test cases for logging during lifecycle."""

    @pytest.mark.asyncio
    async def test_startup_logs_startup_message(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup logs startup message."""
        mock_logger = MagicMock()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=mock_logger),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            async with lifespan(app):
                pass
            assert any("Starting filomesa" in str(call) for call in mock_logger.info.call_args_list)

    @pytest.mark.asyncio
    async def test_startup_logs_database_check(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup logs database connection check."""
        mock_logger = MagicMock()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=mock_logger),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            async with lifespan(app):
                pass
            assert any("Checking database connection" in str(call) for call in mock_logger.info.call_args_list)

    @pytest.mark.asyncio
    async def test_startup_logs_database_success(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup logs schema verification success."""
        mock_logger = MagicMock()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=mock_logger),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            async with lifespan(app):
                pass
            assert any("Database schema verified successfully" in str(call) for call in mock_logger.info.call_args_list)

    @pytest.mark.asyncio
    async def test_database_failure_logs_error(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that database failure logs error message."""
        mock_database_provisioning_manager.check_database_connection.return_value = False
        mock_logger = MagicMock()

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=mock_logger),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
        ):
            with pytest.raises(RuntimeError):
                async with lifespan(app):
                    pass
            assert any("Starting filomesa" in str(call) for call in mock_logger.info.call_args_list)
