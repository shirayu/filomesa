"""Unit tests for the setup claim repository adapter."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.domain.value_objects.setup_claim import SetupClaimStatus
from filomesa.infrastructure.database.repositories.setup_claim import SetupClaimRepositoryImpl


def _installation(status: InstallationStatus) -> MagicMock:
    model = MagicMock()
    model.status = status.value
    return model


def _claim(generation: int = 2) -> MagicMock:
    model = MagicMock()
    model.generation = generation
    model.token_digest = "a" * 64
    model.status = SetupClaimStatus.CONSUMED
    model.failed_attempts = 3
    model.issued_at = datetime(2026, 1, 1, tzinfo=UTC)
    model.expires_at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=15)
    model.consumed_at = datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    return model


@pytest.mark.asyncio
@pytest.mark.parametrize("installation", [None, _installation(InstallationStatus.COMPLETED)])
async def test_issue_returns_none_when_installation_is_not_pending(installation: MagicMock | None) -> None:
    installation_result = MagicMock()
    installation_result.scalar_one_or_none.return_value = installation
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.return_value = installation_result

    result = await SetupClaimRepositoryImpl(session).issue(
        token_digest="b" * 64,
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    assert result is None
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_issue_inserts_first_generation_for_pending_installation() -> None:
    installation_result = MagicMock()
    installation_result.scalar_one_or_none.return_value = _installation(InstallationStatus.PENDING)
    claim_result = MagicMock()
    claim_result.scalar_one_or_none.return_value = None
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.side_effect = [installation_result, claim_result]

    generation = await SetupClaimRepositoryImpl(session).issue(
        token_digest="b" * 64,
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    assert generation == 1
    added = session.add.call_args.args[0]
    assert added.generation == 1
    assert added.status is SetupClaimStatus.ACTIVE


@pytest.mark.asyncio
async def test_issue_supersedes_existing_claim_and_increments_generation() -> None:
    installation_result = MagicMock()
    installation_result.scalar_one_or_none.return_value = _installation(InstallationStatus.PENDING)
    existing = _claim()
    claim_result = MagicMock()
    claim_result.scalar_one_or_none.return_value = existing
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.side_effect = [installation_result, claim_result]

    generation = await SetupClaimRepositoryImpl(session).issue(
        token_digest="b" * 64,
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    assert generation == 3
    assert existing.generation == 3
    assert existing.status is SetupClaimStatus.ACTIVE
    assert existing.failed_attempts == 0
    session.add.assert_called_once_with(existing)


@pytest.mark.asyncio
async def test_get_active_maps_missing_and_existing_rows() -> None:
    missing_result = MagicMock()
    missing_result.scalar_one_or_none.return_value = None
    existing_result = MagicMock()
    existing_result.scalar_one_or_none.return_value = _claim()
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.side_effect = [missing_result, existing_result]
    repository = SetupClaimRepositoryImpl(session)

    assert await repository.get_active() is None
    state = await repository.get_active()
    assert state is not None
    assert state.generation == 2
    assert state.status is SetupClaimStatus.CONSUMED
