"""Failure-sensitive atomicity coverage for the cutover MIGRATE entrypoint."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.runtime_cutover.traffic_gateway import TrafficGatewayAdapter
from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverRequest, AdvanceRuntimeCutoverUseCase
from tests.integration.conftest import TEST_RUNTIME_WRITE_TOKEN, DatabaseIdentityTestCredentials
from tests.integration.test_cutover_migration_entrypoint import (
    _NONCE,
    _create_and_seal,
    create_operator_uow,
)

_MIGRATION_ATOMIC_PHASES = frozenset(
    {
        "nonce-consume",
        "legacy-backfill",
        "trigger-install",
        "epoch-activation",
    }
)


class _EntrypointSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    consumed_at: object
    active_epoch_id: object
    active_epoch_digest: str
    settlement_count: int
    trigger_count: int
    cutover_state: str


async def _entrypoint_snapshot(
    database_url: str,
    *,
    cutover_id: uuid.UUID,
    nonce: str,
) -> _EntrypointSnapshot:
    owner_engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with owner_engine.connect() as connection:
            active_epoch = (
                await connection.execute(text("SELECT id, token_digest FROM runtime_write_epochs WHERE active"))
            ).one()
            return _EntrypointSnapshot(
                consumed_at=(
                    await connection.execute(
                        text("SELECT consumed_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                        {"nonce": nonce},
                    )
                ).scalar_one(),
                active_epoch_id=active_epoch[0],
                active_epoch_digest=str(active_epoch[1]),
                settlement_count=int(
                    (await connection.execute(text("SELECT count(*) FROM chat_session_settlements"))).scalar_one()
                ),
                trigger_count=int(
                    (
                        await connection.execute(
                            text(
                                """
                                SELECT count(*) FROM pg_trigger
                                WHERE NOT tgisinternal AND tgname LIKE 'trg_runtime_epoch_%'
                                """
                            )
                        )
                    ).scalar_one()
                ),
                cutover_state=str(
                    (
                        await connection.execute(
                            text("SELECT state FROM runtime_cutovers WHERE id = :cutover_id"),
                            {"cutover_id": cutover_id},
                        )
                    ).scalar_one()
                ),
            )
    finally:
        await owner_engine.dispose()


async def _insert_cross_session_parent_graph(database_url: str) -> None:
    owner_engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with owner_engine.begin() as connection:
            await connection.execute(
                text("SELECT set_config('app.runtime_write_epoch_token', :epoch_token, true)"),
                {"epoch_token": TEST_RUNTIME_WRITE_TOKEN},
            )
            user_id = uuid.uuid4()
            first_session_id = uuid.uuid4()
            second_session_id = uuid.uuid4()
            parent_id = uuid.uuid4()
            await connection.execute(
                text(
                    """
                    INSERT INTO users (id, username, email, role, is_active, token_version, created_at)
                    VALUES (:user_id, :username, :email, 'USER', true, 0, now())
                    """
                ),
                {
                    "user_id": user_id,
                    "username": f"cutover-atomic-{user_id.hex}",
                    "email": f"cutover-atomic-{user_id.hex}@example.com",
                },
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO chat_sessions (id, user_id, title, created_at, last_activity, revision)
                    VALUES
                        (:first_session_id, :user_id, 'first', now(), now(), 1),
                        (:second_session_id, :user_id, 'second', now(), now(), 1)
                    """
                ),
                {
                    "first_session_id": first_session_id,
                    "second_session_id": second_session_id,
                    "user_id": user_id,
                },
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO chat_messages (
                        id, session_id, user_id, role, parts, text_content, parent_chat_message_id, created_at
                    )
                    VALUES
                        (:parent_id, :first_session_id, :user_id, 'USER', '[]'::jsonb, '', NULL, now()),
                        (gen_random_uuid(), :second_session_id, :user_id, 'USER', '[]'::jsonb, '', :parent_id, now())
                    """
                ),
                {
                    "parent_id": parent_id,
                    "first_session_id": first_session_id,
                    "second_session_id": second_session_id,
                    "user_id": user_id,
                },
            )
    finally:
        await owner_engine.dispose()


async def _drop_epoch_trigger_function(database_url: str) -> None:
    owner_engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with owner_engine.begin() as connection:
            await connection.execute(text("DROP FUNCTION enforce_runtime_write_epoch() CASCADE"))
    finally:
        await owner_engine.dispose()


async def _attempt_migrate(
    db_manager: DatabaseManager,
    cutover: RuntimeCutoverRecord,
    *,
    token_digest: str,
) -> None:
    use_case = AdvanceRuntimeCutoverUseCase(create_operator_uow(db_manager), TrafficGatewayAdapter())
    await use_case.execute(
        AdvanceRuntimeCutoverRequest(
            cutover_id=cutover.cutover_id,
            command=CutoverCommand.MIGRATE,
            proof={"command": "migrate"},
            preflight_nonce=_NONCE,
            artifact_digest="a" * 64,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest=token_digest,
            epoch_release_identity="release-migrated",
            epoch_release_generation=7,
        )
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("phase_id", "prepare_failure", "token_digest_source"),
    (
        ("legacy-backfill", _insert_cross_session_parent_graph, "fresh"),
        ("trigger-install", _drop_epoch_trigger_function, "fresh"),
        ("epoch-activation", None, "active"),
    ),
)
async def test_migration_entrypoint_rolls_back_without_partial_effect_for_phase_failures(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    phase_id: str,
    prepare_failure: Callable[[str], Awaitable[None]] | None,
    token_digest_source: str,
) -> None:
    assert phase_id in _MIGRATION_ATOMIC_PHASES
    assert _MIGRATION_ATOMIC_PHASES == frozenset(
        {
            "nonce-consume",
            "legacy-backfill",
            "trigger-install",
            "epoch-activation",
        }
    )
    operator_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        cutover = await _create_and_seal(operator_manager, migration_identity=f"migration-entrypoint-{phase_id}")
        if prepare_failure is not None:
            await prepare_failure(isolated_database_url)
        before = await _entrypoint_snapshot(
            isolated_database_url,
            cutover_id=cutover.cutover_id,
            nonce=_NONCE,
        )
        token_digest = before.active_epoch_digest if token_digest_source == "active" else "f" * 64

        with pytest.raises(DBAPIError):
            await _attempt_migrate(operator_manager, cutover, token_digest=token_digest)

        after = await _entrypoint_snapshot(
            isolated_database_url,
            cutover_id=cutover.cutover_id,
            nonce=_NONCE,
        )
        assert after == before
        assert after.consumed_at is None
        assert after.cutover_state == CutoverState.PREFLIGHT_SEALED.value
    finally:
        await operator_manager.close()
