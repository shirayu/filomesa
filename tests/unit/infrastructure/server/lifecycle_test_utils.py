"""Shared external-resource patches for lifespan behavior tests."""

from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch


def apply_lifespan_patches(
    stack: ExitStack,
    mock_db_manager: MagicMock,
    mock_database_provisioning_manager: MagicMock,
    mock_openai_client: MagicMock,
) -> None:
    """Patch database, provider, logging, and provider-loading resources."""
    stack.enter_context(
        patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager)
    )
    stack.enter_context(
        patch(
            "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
            return_value=mock_database_provisioning_manager,
        )
    )
    stack.enter_context(patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client))
    stack.enter_context(patch("filomesa.infrastructure.logging.setup_logging"))
    stack.enter_context(patch("filomesa.infrastructure.logging.get_logger"))
    stack.enter_context(
        patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[]))
    )
