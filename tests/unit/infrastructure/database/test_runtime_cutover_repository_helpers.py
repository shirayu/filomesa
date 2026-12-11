"""Runtime cutover repository helper tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Result

from filomesa.domain.value_objects.durable_runtime_contract import CutoverState
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.infrastructure.database.repositories.runtime_cutover import RuntimeCutoverRepositoryImpl
from tests.factories import make_validated_async_session


def _result_with_scalar_one(value: bool) -> Result[Any]:
    result = Mock(spec=Result)
    result.scalar_one.return_value = value
    return result


def _cutover() -> RuntimeCutoverRecord:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return RuntimeCutoverRecord(
        cutover_id=uuid.uuid4(),
        state=CutoverState.PREFLIGHT_SEALED,
        environment_identity="production",
        deployment_identity="deployment-a",
        migration_identity="migration-a",
        schema_identity="schema-a",
        release_identity="release-a",
        release_generation=1,
        transition_generation=1,
        proof={"ticket": "change-1"},
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(("database_result", "expected"), [(True, True), (False, False)])
async def test_migrate_durable_runtime_state_returns_database_entrypoint_result(
    database_result: bool,
    expected: bool,
) -> None:
    captured_parameters: dict[str, object] = {}

    class EntrypointSession:
        async def execute(self, statement: object, parameters: dict[str, object]) -> Result[Any]:
            assert "cutover_migrate_entrypoint" in str(statement)
            captured_parameters.update(parameters)
            return _result_with_scalar_one(database_result)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of runtime cutover")

    cutover = _cutover()
    write_epoch_id = uuid.uuid4()

    assert (
        await RuntimeCutoverRepositoryImpl(
            make_validated_async_session(EntrypointSession())
        ).migrate_durable_runtime_state(
            nonce="preflight-1",
            cutover=cutover,
            artifact_digest="a" * 64,
            db_now=datetime(2026, 1, 1, tzinfo=UTC),
            write_epoch_id=write_epoch_id,
            token_digest="b" * 64,
            release_identity="release-b",
            release_generation=2,
        )
        is expected
    )
    assert captured_parameters["cutover_id"] == cutover.cutover_id
    assert captured_parameters["write_epoch_id"] == write_epoch_id
    assert captured_parameters["token_digest"] == "b" * 64
