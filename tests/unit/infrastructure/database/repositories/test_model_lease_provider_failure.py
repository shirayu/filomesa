"""Tests for model-lease provider failure persistence branches."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseProviderFailureState
from filomesa.infrastructure.database.model_lease_models import ModelLeaseProviderFailureModel
from filomesa.infrastructure.database.repositories.model_lease_provider_failure import ModelLeaseProviderFailureMixin


class _Repository(ModelLeaseProviderFailureMixin):
    def __init__(self, session: MagicMock, now: datetime) -> None:
        self._session = session
        self._now = now

    async def get_db_now(self) -> datetime:
        return self._now


@pytest.mark.asyncio
async def test_set_failure_updates_an_existing_projection() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    model_identifier = ModelIdentifier.parse("provider/model")
    persisted = ModelLeaseProviderFailureModel(
        model_id=model_identifier.to_wire_value(),
        state=ModelLeaseProviderFailureState.LOAD_FAILED,
        updated_at=datetime(2026, 1, 1, 11, 59, tzinfo=UTC),
    )
    session = MagicMock()
    session.get = AsyncMock(return_value=persisted)
    repository = _Repository(session, now)

    result = await repository.set_failure(
        model_identifier=model_identifier,
        state=ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
    )

    assert persisted.state is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
    assert persisted.updated_at == now
    assert result.model_identifier == model_identifier
    assert result.state is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
    assert result.updated_at == now
    session.get.assert_awaited_once_with(ModelLeaseProviderFailureModel, "provider/model", with_for_update=True)
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_clear_keep_alive_failure_deletes_only_the_keep_alive_state_for_the_model() -> None:
    session = MagicMock()
    session.execute = AsyncMock()
    repository = _Repository(session, datetime(2026, 1, 1, tzinfo=UTC))

    await repository.clear_keep_alive_failure(ModelIdentifier.parse("provider/model"))

    statement = session.execute.await_args.args[0]
    compiled = statement.compile()
    assert str(statement).startswith("DELETE FROM model_lease_provider_failures")
    assert "model_id = :model_id_1" in str(statement)
    assert "state = :state_1" in str(statement)
    assert compiled.params == {
        "model_id_1": "provider/model",
        "state_1": ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
    }
