"""Unit tests for ProviderConfigRepositoryImpl uncovered branches."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.repositories.provider_config import ProviderConfigRepositoryImpl


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def repo(mock_session: AsyncMock) -> ProviderConfigRepositoryImpl:
    return ProviderConfigRepositoryImpl(mock_session)
