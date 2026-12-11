"""Tests for startup database prerequisite mapping."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.infrastructure.server.startup_database_readiness import get_database_startup_failure


@pytest.mark.asyncio
async def test_database_startup_maps_installation_query_failure_to_unexpected_report() -> None:
    manager = MagicMock()
    manager.check_database_connection = AsyncMock(return_value=True)
    manager.check_installation_state = AsyncMock(side_effect=RuntimeError("driver detail"))

    result = await get_database_startup_failure(manager)

    assert result is not None
    report, message = result
    assert report.kind.value == "database_installation"
    assert report.origin.value == "unexpected"
    assert report.exception_type == "RuntimeError"
    assert message is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "state",
    [None, InstallationState(status=InstallationStatus.PENDING, created_at=datetime.now())],
)
async def test_database_startup_rejects_missing_or_pending_installation(state: InstallationState | None) -> None:
    manager = MagicMock()
    manager.check_database_connection = AsyncMock(return_value=True)
    manager.check_installation_state = AsyncMock(return_value=state)

    result = await get_database_startup_failure(manager)

    assert result is not None
    report, message = result
    assert report.error_code.value == "error.database.installationIncomplete"
    assert report.message_key.value == "database_installation"
    assert message is not None


@pytest.mark.asyncio
async def test_database_startup_admits_completed_installation_without_admin_query() -> None:
    manager = MagicMock()
    manager.check_database_connection = AsyncMock(return_value=True)
    manager.check_installation_state = AsyncMock(
        return_value=InstallationState(
            status=InstallationStatus.COMPLETED,
            created_at=datetime.now(),
            completed_at=datetime.now(),
        )
    )

    assert await get_database_startup_failure(manager) is None
    manager.check_active_admin_user.assert_not_called()


@pytest.mark.asyncio
async def test_database_startup_maps_installation_app_exception_to_expected_report() -> None:
    manager = MagicMock()
    manager.check_database_connection = AsyncMock(return_value=True)
    manager.check_installation_state = AsyncMock(
        side_effect=AppException(DatabaseErrorCode.INSTALLATION_INCOMPLETE, "invalid persisted state")
    )

    result = await get_database_startup_failure(manager)

    assert result is not None
    report, message = result
    assert report.error_code is DatabaseErrorCode.INSTALLATION_INCOMPLETE
    assert message is None
