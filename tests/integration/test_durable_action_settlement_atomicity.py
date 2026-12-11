"""Atomic settlement regression coverage for durable actions."""

import hashlib
import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
    NewDurableAction,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage
from filomesa.infrastructure.database.durable_runtime_models import DurableChatActionModel
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from tests.factories import (
    make_action_fence,
    make_session_revision,
)
from tests.integration.conftest import build_test_session, create_test_user


def _action_record(value: DurableActionRecord | None) -> DurableActionRecord:
    if not isinstance(value, DurableActionRecord):
        raise AssertionError("expected a durable action record")
    return value


def _terminal_settlement(action_id: uuid.UUID, generation: int = 2) -> TerminalSettlement:
    return TerminalSettlement(
        action_id=action_id,
        revision=make_session_revision(2),
        generation=generation,
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"status": "terminal"},
    )


def _action_snapshot(action: DurableActionRecord) -> tuple[object, ...]:
    return (
        action.state,
        action.claim_owner_id,
        action.fence,
        action.lease_deadline,
        action.terminal_result,
        action.write_epoch_id,
    )


async def _settlement_snapshot(db_session: AsyncSession, session_id: uuid.UUID) -> tuple[object, ...]:
    row = (
        await db_session.execute(
            text(
                "SELECT status, settled_revision, settlement_generation, selection_kind, selected_message_id, "
                "settled_action_id "
                "FROM chat_session_settlements WHERE session_id = :session_id"
            ),
            {"session_id": session_id},
        )
    ).one()
    return tuple(row)


async def _add_terminal_sibling_action(
    db_session: AsyncSession,
    action: NewDurableAction,
    claimed: DurableActionRecord,
) -> uuid.UUID:
    sibling_id = uuid.uuid4()
    write_epoch_id = claimed.write_epoch_id
    assert write_epoch_id is not None
    db_session.add(
        DurableChatActionModel(
            id=sibling_id,
            request_correlation_id=uuid.uuid4(),
            session_id=action.session_id,
            user_id=action.user_id,
            kind=action.kind,
            settlement_effect=action.effect,
            target=action.target.model_dump(mode="json"),
            target_digest=action.target_digest,
            assistant_message_id=action.assistant_message_id,
            base_revision=action.base_revision,
            opened_revision=action.opened_revision,
            fallback_selection_kind=action.fallback_selection_kind,
            fallback_message_id=action.fallback_message_id,
            state=DurableActionState.CLOSED,
            claim_deadline=claimed.claim_deadline,
            terminal_result={"status": "sibling-terminal"},
            write_epoch_id=write_epoch_id,
        )
    )
    await db_session.flush()
    return sibling_id


async def _create_claimed_action(
    db_session: AsyncSession,
) -> tuple[DurableActionRepositoryImpl, NewDurableAction, DurableActionRecord, uuid.UUID]:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(session_id, user_id, title="settlement atomicity", created_at=now, last_activity=now)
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
    action = NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest=hashlib.sha256(
            json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        assistant_message_id=assistant_message_id,
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )
    repository = DurableActionRepositoryImpl(db_session)
    opened = await repository.open_action(action)
    assert opened is not None
    owner_id = uuid.uuid4()
    claimed = await repository.claim_action(action_id=action.action_id, owner_id=owner_id)
    assert claimed is not None
    return repository, action, claimed, owner_id


@pytest.mark.asyncio
async def test_terminalize_rejects_settlement_generation_mismatch_without_partial_state(
    db_session: AsyncSession,
) -> None:
    repository, action, claimed, owner_id = await _create_claimed_action(db_session)
    action_before = _action_snapshot(claimed)
    settlement_before = await _settlement_snapshot(db_session, action.session_id)

    assert not await repository.terminalize_action(
        action_id=action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(action.action_id, generation=3),
    )

    current = _action_record(await repository.get_action(action.action_id))
    assert _action_snapshot(current) == action_before
    assert await _settlement_snapshot(db_session, action.session_id) == settlement_before


@pytest.mark.asyncio
async def test_terminalize_rejects_inactive_settlement_header_without_closing_action(
    db_session: AsyncSession,
) -> None:
    repository, action, claimed, owner_id = await _create_claimed_action(db_session)
    await db_session.execute(
        text(
            "UPDATE chat_session_settlements "
            "SET status = :status, settled_revision = 2, selection_kind = :selection_kind "
            "WHERE session_id = :session_id"
        ),
        {
            "status": RuntimeHistoryStatus.SETTLED,
            "selection_kind": RuntimeSelectionKind.EMPTY,
            "session_id": action.session_id,
        },
    )
    action_before = _action_snapshot(claimed)
    settlement_before = await _settlement_snapshot(db_session, action.session_id)

    assert not await repository.terminalize_action(
        action_id=action.action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=_terminal_settlement(action.action_id),
    )

    current = _action_record(await repository.get_action(action.action_id))
    assert _action_snapshot(current) == action_before
    assert await _settlement_snapshot(db_session, action.session_id) == settlement_before


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["terminalize", "expire"])
async def test_terminal_write_rejects_same_session_sibling_cause_without_partial_state(
    db_session: AsyncSession,
    operation: str,
) -> None:
    repository, action, claimed, owner_id = await _create_claimed_action(db_session)
    sibling_id = await _add_terminal_sibling_action(db_session, action, claimed)
    action_before = _action_snapshot(claimed)
    settlement_before = await _settlement_snapshot(db_session, action.session_id)
    settlement = _terminal_settlement(sibling_id)

    with pytest.raises(AppException, match="action ID does not match"):
        if operation == "terminalize":
            await repository.terminalize_action(
                action_id=action.action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                settlement=settlement,
            )
        else:
            await repository.expire_action(action_id=action.action_id, settlement=settlement)

    current = _action_record(await repository.get_action(action.action_id))
    assert _action_snapshot(current) == action_before
    assert await _settlement_snapshot(db_session, action.session_id) == settlement_before
