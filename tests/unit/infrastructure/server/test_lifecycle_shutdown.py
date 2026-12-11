"""Tests for lifecycle shutdown."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.value_objects.durable_runtime_contract import SupervisorState
from filomesa.infrastructure.server.lifecycle import lifespan


class TestShutdown:
    """Test cases for application shutdown."""

    @pytest.mark.asyncio
    async def test_shutdown_logs_message(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that shutdown logs a message."""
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
                openai_http_client = app.state.openai_http_client
                close_spy = AsyncMock(wraps=openai_http_client.aclose)
                openai_http_client.aclose = close_spy
                assert app.state.runtime_ready
                assert app.state.runtime_supervisor_state.state == SupervisorState.RUNNING
            assert not app.state.runtime_ready
            assert app.state.runtime_supervisor_state.state == SupervisorState.STOPPED
            assert app.state.runtime_supervisor_state.exit_code == 0
            mock_db_manager.close.assert_awaited_once()
            assert openai_http_client.is_closed
            close_spy.assert_awaited_once()
            assert any("Shutting down" in str(call) for call in mock_logger.info.call_args_list)
