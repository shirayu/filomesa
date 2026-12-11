"""Matrix coverage for durable action lifecycle proof boundaries."""

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
    NewDurableAction,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionOwnerId,
    WriteEpochId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.integration.conftest import build_test_session, create_test_user

_TEST_DECISION_CLOCK_SETTING = "app.durable_action_test_clock"
_FIXED_CLOCK = datetime(2035, 1, 1, 12, 0, tzinfo=UTC)


def _action_record(value: DurableActionRecord | None) -> DurableActionRecord:
    if not isinstance(value, DurableActionRecord):
        raise AssertionError("expected a durable action record")
    return value


async def _set_lifecycle_clock(db_session: AsyncSession, value: datetime) -> None:
    await db_session.execute(
        text(f"SELECT set_config('{_TEST_DECISION_CLOCK_SETTING}', :clock_value, true)"),
        {"clock_value": value.isoformat()},
    )


async def _insert_inactive_epoch(owner_database_url: str) -> WriteEpochId:
    """Insert a scratch inactive epoch row as pure test-data setup.

    Uses the schema-owner connection, not the operator role: the operator role
    no longer has raw DML on `runtime_write_epochs` (operator-migration-entrypoint-security narrowed that grant
    to EXECUTE-only on `cutover_migrate_entrypoint`), and this helper was never
    exercising operator business behavior -- it only needed a privileged
    connection to seed one throwaway row.
    """
    epoch_id = uuid.uuid4()
    engine = create_async_engine(owner_database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    INSERT INTO runtime_write_epochs (
                        id, token_digest, release_identity, release_generation, active, created_at
                    )
                    VALUES (:id, :digest, 'test-runtime-inactive', 1, false, now())
                    """
                ),
                {
                    "id": epoch_id,
                    "digest": hashlib.sha256(f"inactive-{epoch_id}".encode()).hexdigest(),
                },
            )
    finally:
        await engine.dispose()
    return epoch_id


def _terminal_settlement(action_id: uuid.UUID, status: str = "closed") -> TerminalSettlement:
    return TerminalSettlement(
        action_id=action_id,
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"status": status},
    )


def _lifecycle_snapshot(action: DurableActionRecord) -> tuple[object, ...]:
    return (
        action.state,
        action.claim_owner_id,
        action.fence,
        action.lease_deadline,
        action.stop_requested_at,
        action.terminal_result,
        action.write_epoch_id,
    )


async def _create_open_action(
    db_session: AsyncSession,
    *,
    decision_clock: datetime = _FIXED_CLOCK,
) -> tuple[DurableActionRepositoryImpl, NewDurableAction, DurableActionRecord]:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(
            session_id,
            user_id,
            title="durable lifecycle matrix",
            created_at=now,
            last_activity=now,
        )
    )
    db_session.add(
        ChatMessage(
            id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            text_content="",
            created_at=now,
        )
    )
    await db_session.flush()
    await db_session.execute(
        text("UPDATE chat_sessions SET revision = 2 WHERE id = :session_id"),
        {"session_id": session_id},
    )
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    encoded_target = json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    action = NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest=hashlib.sha256(encoded_target).hexdigest(),
        assistant_message_id=assistant_message_id,
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )
    repository = DurableActionRepositoryImpl(db_session)
    await _set_lifecycle_clock(db_session, decision_clock)
    opened = await repository.open_action(action)
    assert opened is not None
    return repository, action, opened


async def _create_claimed_action(
    db_session: AsyncSession,
    *,
    decision_clock: datetime = _FIXED_CLOCK,
) -> tuple[DurableActionRepositoryImpl, NewDurableAction, DurableActionRecord, ActionOwnerId]:
    repository, action, _ = await _create_open_action(db_session, decision_clock=decision_clock)
    owner_id = uuid.uuid4()
    await _set_lifecycle_clock(db_session, decision_clock + timedelta(seconds=1))
    claimed = await repository.claim_action(action_id=action.action_id, owner_id=owner_id)
    assert claimed is not None
    assert claimed.state == DurableActionState.CLAIMED
    assert claimed.claim_owner_id == owner_id
    assert claimed.fence == 1
    return repository, action, claimed, owner_id


@pytest.mark.asyncio
async def test_lifecycle_deadline_equality_allows_only_expiry(db_session: AsyncSession) -> None:
    claim_repository, claim_action, claim_opened = await _create_open_action(db_session)
    await _set_lifecycle_clock(db_session, claim_opened.claim_deadline)

    assert await claim_repository.claim_action(action_id=claim_action.action_id, owner_id=uuid.uuid4()) is None
    assert await claim_repository.expire_action(
        action_id=claim_action.action_id,
        settlement=_terminal_settlement(claim_action.action_id, "claim-expired"),
    )
    expired_claim = await claim_repository.get_action(claim_action.action_id)
    assert expired_claim is not None and expired_claim.state == DurableActionState.EXPIRED

    renew_repository, renew_action, renew_claimed, renew_owner = await _create_claimed_action(db_session)
    assert renew_claimed.lease_deadline is not None
    await _set_lifecycle_clock(db_session, renew_claimed.lease_deadline)

    assert not await renew_repository.renew_action(
        action_id=renew_action.action_id,
        owner_id=renew_owner,
        fence=make_action_fence(1),
    )
    assert await renew_repository.expire_action(
        action_id=renew_action.action_id,
        settlement=_terminal_settlement(renew_action.action_id, "renew-expired"),
    )
    expired_renew = await renew_repository.get_action(renew_action.action_id)
    assert expired_renew is not None and expired_renew.state == DurableActionState.EXPIRED

    stop_repository, stop_action, stop_claimed, _ = await _create_claimed_action(db_session)
    assert stop_claimed.lease_deadline is not None
    await _set_lifecycle_clock(db_session, stop_claimed.lease_deadline)
    stop_before = _lifecycle_snapshot(stop_claimed)

    assert (
        await stop_repository.request_stop(
            action_id=stop_action.action_id,
            session_id=stop_action.session_id,
            user_id=stop_action.user_id,
            assistant_message_id=stop_action.assistant_message_id,
        )
        is None
    )
    assert _lifecycle_snapshot(_action_record(await stop_repository.get_action(stop_action.action_id))) == stop_before
    assert await stop_repository.expire_action(
        action_id=stop_action.action_id,
        settlement=_terminal_settlement(stop_action.action_id, "stop-expired"),
    )
    expired_stop = await stop_repository.get_action(stop_action.action_id)
    assert expired_stop is not None and expired_stop.state == DurableActionState.EXPIRED

    terminal_repository, terminal_action, terminal_claimed, terminal_owner = await _create_claimed_action(db_session)
    assert terminal_claimed.lease_deadline is not None
    await _set_lifecycle_clock(db_session, terminal_claimed.lease_deadline)

    assert not await terminal_repository.terminalize_action(
        action_id=terminal_action.action_id,
        owner_id=terminal_owner,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(terminal_action.action_id, "terminal-equality"),
    )
    assert await terminal_repository.expire_action(
        action_id=terminal_action.action_id,
        settlement=_terminal_settlement(terminal_action.action_id, "terminal-expired"),
    )
    expired_terminal = await terminal_repository.get_action(terminal_action.action_id)
    assert expired_terminal is not None and expired_terminal.state == DurableActionState.EXPIRED


@pytest.mark.asyncio
async def test_lifecycle_proof_field_mismatch_preserves_active_action(db_session: AsyncSession) -> None:
    repository, action, claimed, owner_id = await _create_claimed_action(db_session)
    assert claimed.lease_deadline is not None
    await _set_lifecycle_clock(db_session, claimed.lease_deadline - timedelta(seconds=1))
    before = _lifecycle_snapshot(claimed)

    assert not await repository.renew_action(
        action_id=action.action_id,
        owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert not await repository.renew_action(
        action_id=action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(2),
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert not await repository.terminalize_action(
        action_id=action.action_id,
        owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(action.action_id, "wrong-owner"),
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert not await repository.terminalize_action(
        action_id=action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(2),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(action.action_id, "wrong-fence"),
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert not await repository.terminalize_action(
        action_id=action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(3),
        settlement=_terminal_settlement(action.action_id, "wrong-revision"),
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert (
        await repository.request_stop(
            action_id=action.action_id,
            session_id=uuid.uuid4(),
            user_id=action.user_id,
            assistant_message_id=action.assistant_message_id,
        )
        is None
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert (
        await repository.request_stop(
            action_id=action.action_id,
            session_id=action.session_id,
            user_id=uuid.uuid4(),
            assistant_message_id=action.assistant_message_id,
        )
        is None
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before

    assert (
        await repository.request_stop(
            action_id=action.action_id,
            session_id=action.session_id,
            user_id=action.user_id,
            assistant_message_id=uuid.uuid4(),
        )
        is None
    )
    assert _lifecycle_snapshot(_action_record(await repository.get_action(action.action_id))) == before


@pytest.mark.asyncio
async def test_lifecycle_write_epoch_mismatch_rejects_commands_without_effect(
    db_session: AsyncSession,
    postgres_test_database_url: str,
) -> None:
    open_repository, open_action, open_record = await _create_open_action(db_session)
    wrong_epoch = await _insert_inactive_epoch(postgres_test_database_url)
    await db_session.execute(
        text("UPDATE durable_chat_actions SET write_epoch_id = :epoch_id WHERE id = :action_id"),
        {"epoch_id": wrong_epoch, "action_id": open_action.action_id},
    )
    open_before = _lifecycle_snapshot(_action_record(await open_repository.get_action(open_action.action_id)))
    await _set_lifecycle_clock(db_session, open_record.claim_deadline - timedelta(seconds=1))

    assert await open_repository.claim_action(action_id=open_action.action_id, owner_id=uuid.uuid4()) is None
    assert _lifecycle_snapshot(_action_record(await open_repository.get_action(open_action.action_id))) == open_before

    claimed_repository, claimed_action, claimed, owner_id = await _create_claimed_action(db_session)
    wrong_claimed_epoch = await _insert_inactive_epoch(postgres_test_database_url)
    await db_session.execute(
        text("UPDATE durable_chat_actions SET write_epoch_id = :epoch_id WHERE id = :action_id"),
        {"epoch_id": wrong_claimed_epoch, "action_id": claimed_action.action_id},
    )
    claimed_before = _lifecycle_snapshot(_action_record(await claimed_repository.get_action(claimed_action.action_id)))
    assert claimed.lease_deadline is not None
    await _set_lifecycle_clock(db_session, claimed.lease_deadline - timedelta(seconds=1))

    assert not await claimed_repository.renew_action(
        action_id=claimed_action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
    )
    assert not await claimed_repository.terminalize_action(
        action_id=claimed_action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(claimed_action.action_id, "wrong-epoch"),
    )
    assert (
        await claimed_repository.request_stop(
            action_id=claimed_action.action_id,
            session_id=claimed_action.session_id,
            user_id=claimed_action.user_id,
            assistant_message_id=claimed_action.assistant_message_id,
        )
        is None
    )
    assert (
        _lifecycle_snapshot(_action_record(await claimed_repository.get_action(claimed_action.action_id)))
        == claimed_before
    )


@pytest.mark.asyncio
async def test_delete_session_for_user_rejects_active_action_with_stale_epoch(
    db_session: AsyncSession,
    postgres_test_database_url: str,
) -> None:
    repository, action, _ = await _create_open_action(db_session)
    wrong_epoch = await _insert_inactive_epoch(postgres_test_database_url)
    await db_session.execute(
        text("UPDATE durable_chat_actions SET write_epoch_id = :epoch_id WHERE id = :action_id"),
        {"epoch_id": wrong_epoch, "action_id": action.action_id},
    )
    session_repository = ChatSessionRepositoryImpl(db_session)

    deleted = await session_repository.delete_session_for_user(action.user_id, action.session_id, expected_revision=2)

    assert deleted is False
    assert await session_repository.get_session_by_id_for_user(action.user_id, action.session_id) is not None
    assert await repository.get_action(action.action_id) is not None
    message_count = (
        await db_session.execute(
            text("SELECT count(*) FROM chat_messages WHERE session_id = :session_id"),
            {"session_id": action.session_id},
        )
    ).scalar_one()
    assert message_count == 1


@pytest.mark.asyncio
async def test_delete_session_for_user_accepts_active_action_with_current_epoch(db_session: AsyncSession) -> None:
    repository, action, _ = await _create_open_action(db_session)
    session_repository = ChatSessionRepositoryImpl(db_session)

    deleted = await session_repository.delete_session_for_user(action.user_id, action.session_id, expected_revision=2)

    assert deleted is True
    assert await session_repository.get_session_by_id_for_user(action.user_id, action.session_id) is None
    assert await repository.get_action(action.action_id) is None
