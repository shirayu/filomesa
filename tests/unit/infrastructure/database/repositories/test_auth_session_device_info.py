"""Tests for the auth session device information repository."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.repositories.auth_session_device_info import AuthSessionDeviceInfoRepository


@pytest.mark.asyncio
async def test_list_by_token_family_ids_returns_empty_without_query() -> None:
    session = AsyncMock(spec=AsyncSession)
    repository = AuthSessionDeviceInfoRepository(session)

    result = await repository.list_by_token_family_ids([])

    assert result == []
    session.execute.assert_not_awaited()
