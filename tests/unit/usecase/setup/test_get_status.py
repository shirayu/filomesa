"""Unit coverage for the setup status use case."""

from __future__ import annotations

import pytest

from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.usecase.setup.get_status import GetSetupStatusUseCase, GetSetupStatusUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _FakeInstallationRepository:
    def __init__(self, state: InstallationState | None) -> None:
        self._state = state

    async def get(self) -> InstallationState | None:
        return self._state

    async def complete(self, *, expected_status: InstallationStatus) -> bool:  # pragma: no cover - unused
        raise NotImplementedError


@pytest.mark.asyncio
async def test_returns_pending_when_no_row_exists() -> None:
    uow = StubUnitOfWork(installation=_FakeInstallationRepository(None))

    response = await GetSetupStatusUseCase(uow).execute(GetSetupStatusUseCaseRequest())

    assert response.installation_status == InstallationStatus.PENDING
    uow.assert_committed()


@pytest.mark.asyncio
async def test_returns_completed_when_installation_is_complete() -> None:
    from datetime import UTC, datetime

    completed_state = InstallationState(
        status=InstallationStatus.COMPLETED,
        completed_at=datetime.now(UTC),
        created_at=datetime.now(UTC),
    )
    uow = StubUnitOfWork(installation=_FakeInstallationRepository(completed_state))

    response = await GetSetupStatusUseCase(uow).execute(GetSetupStatusUseCaseRequest())

    assert response.installation_status == InstallationStatus.COMPLETED
