"""Unit tests for the installation repository contract."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from warnings import catch_warnings, simplefilter

import pytest
from sqlalchemy.orm.attributes import set_committed_value

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.infrastructure.database.config_models import InstallationStateModel
from filomesa.infrastructure.database.repositories.installation import InstallationRepositoryImpl


@pytest.mark.asyncio
async def test_get_returns_domain_state_without_database_identity() -> None:
    model = InstallationStateModel(
        id=1,
        status=InstallationStatus.PENDING,
        completed_at=None,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = model
    session = AsyncMock()
    session.execute.return_value = result

    state = await InstallationRepositoryImpl(session).get()

    assert state is not None
    assert state.status is InstallationStatus.PENDING


@pytest.mark.asyncio
async def test_get_normalizes_string_status_without_pydantic_serializer_warning() -> None:
    model = InstallationStateModel(
        id=1,
        status=InstallationStatus.COMPLETED,
        completed_at=datetime(2026, 1, 1, tzinfo=UTC),
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    set_committed_value(model, "status", "COMPLETED")
    result = MagicMock()
    result.scalar_one_or_none.return_value = model
    session = AsyncMock()
    session.execute.return_value = result

    with catch_warnings():
        simplefilter("error", UserWarning)
        state = await InstallationRepositoryImpl(session).get()

    assert state is not None
    assert state.status is InstallationStatus.COMPLETED


@pytest.mark.asyncio
async def test_complete_rejects_second_completion_without_update() -> None:
    session = AsyncMock()

    completed = await InstallationRepositoryImpl(session).complete(
        expected_status=InstallationStatus.COMPLETED,
    )

    assert completed is False
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_returns_none_when_installation_row_is_missing() -> None:
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session = AsyncMock()
    session.execute.return_value = result

    assert await InstallationRepositoryImpl(session).get() is None


@pytest.mark.asyncio
async def test_get_maps_invalid_persisted_state_to_database_error() -> None:
    model = MagicMock()
    model.model_dump.return_value = {"status": "not-a-status", "completed_at": None, "created_at": datetime.now(UTC)}
    result = MagicMock()
    result.scalar_one_or_none.return_value = model
    session = AsyncMock()
    session.execute.return_value = result

    with pytest.raises(AppException) as exc_info:
        await InstallationRepositoryImpl(session).get()

    assert exc_info.value.error_code is DatabaseErrorCode.INSTALLATION_INCOMPLETE


@pytest.mark.asyncio
async def test_complete_advances_pending_row_when_database_updates_one_row() -> None:
    result = MagicMock(rowcount=1)
    session = AsyncMock()
    session.execute.return_value = result

    assert await InstallationRepositoryImpl(session).complete(expected_status=InstallationStatus.PENDING) is True
    session.execute.assert_awaited_once()
