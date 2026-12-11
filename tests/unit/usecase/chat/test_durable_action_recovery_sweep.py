"""Mandatory startup recovery sweep coverage."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.durable_action_recovery_sweep import run_mandatory_recovery_sweep
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.durable_action_repository import StubDurableActionRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NOW = datetime(2035, 1, 1, tzinfo=UTC)


def _target(user_message_id: uuid.UUID, assistant_message_id: uuid.UUID) -> SendActionTarget:
    return SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )


async def _seed_stale_action(
    durable: StubDurableActionRepository,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
    state: DurableActionState,
    claim_deadline: datetime,
    lease_deadline: datetime | None,
) -> DurableActionRecord:
    action = DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.TREE_STABLE,
        target=_target(user_message_id, assistant_message_id),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(1),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
        state=state,
        claim_deadline=claim_deadline,
        claim_owner_id=uuid.uuid4() if state != DurableActionState.OPEN else None,
        fence=make_action_fence(1) if state != DurableActionState.OPEN else None,
        lease_deadline=lease_deadline,
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )
    durable.actions[action.action_id] = action
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=_NOW,
    )
    return action


def _make_uow() -> tuple[StubUnitOfWork, StubDurableActionRepository]:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    durable.db_now = _NOW
    return uow, durable


async def _seed_session_and_user_message(uow: StubUnitOfWork) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="recovery", revision=make_session_revision(1))
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=user_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
            created_at=_NOW,
        ),
    )
    return session_id, user_id, user_message_id


@pytest.mark.asyncio
async def test_sweep_expires_open_action_past_claim_deadline() -> None:
    uow, durable = _make_uow()
    session_id, user_id, user_message_id = await _seed_session_and_user_message(uow)
    action = await _seed_stale_action(
        durable,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=uuid.uuid4(),
        state=DurableActionState.OPEN,
        claim_deadline=_NOW - timedelta(seconds=1),
        lease_deadline=None,
    )

    result = await run_mandatory_recovery_sweep(lambda: uow)

    assert result.recovered_action_ids == (action.action_id,)
    assert durable.actions[action.action_id].state == DurableActionState.EXPIRED
    assert durable.settlements[session_id].status == RuntimeHistoryStatus.SETTLED


@pytest.mark.asyncio
async def test_sweep_expires_claimed_action_past_lease_deadline() -> None:
    uow, durable = _make_uow()
    session_id, user_id, user_message_id = await _seed_session_and_user_message(uow)
    action = await _seed_stale_action(
        durable,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=uuid.uuid4(),
        state=DurableActionState.CLAIMED,
        claim_deadline=_NOW - timedelta(seconds=100),
        lease_deadline=_NOW - timedelta(seconds=1),
    )

    result = await run_mandatory_recovery_sweep(lambda: uow)

    assert result.recovered_action_ids == (action.action_id,)
    assert durable.actions[action.action_id].state == DurableActionState.EXPIRED


@pytest.mark.asyncio
async def test_sweep_ignores_actions_within_their_window() -> None:
    uow, durable = _make_uow()
    session_id, user_id, user_message_id = await _seed_session_and_user_message(uow)
    action = await _seed_stale_action(
        durable,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=uuid.uuid4(),
        state=DurableActionState.OPEN,
        claim_deadline=_NOW + timedelta(seconds=10),
        lease_deadline=None,
    )

    result = await run_mandatory_recovery_sweep(lambda: uow)

    assert result.recovered_action_ids == ()
    assert durable.actions[action.action_id].state == DurableActionState.OPEN


@pytest.mark.asyncio
async def test_sweep_ignores_terminal_actions() -> None:
    uow, durable = _make_uow()
    session_id, user_id, user_message_id = await _seed_session_and_user_message(uow)
    await _seed_stale_action(
        durable,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=uuid.uuid4(),
        state=DurableActionState.CLOSED,
        claim_deadline=_NOW - timedelta(seconds=100),
        lease_deadline=_NOW - timedelta(seconds=100),
    )

    result = await run_mandatory_recovery_sweep(lambda: uow)

    assert result.recovered_action_ids == ()


@pytest.mark.asyncio
async def test_sweep_propagates_fallback_mismatch_as_fatal() -> None:
    """A fallback mismatch must abort the sweep, not be swallowed as a partial result."""
    uow, durable = _make_uow()
    session_id, user_id, user_message_id = await _seed_session_and_user_message(uow)
    action = await _seed_stale_action(
        durable,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=uuid.uuid4(),
        state=DurableActionState.OPEN,
        claim_deadline=_NOW - timedelta(seconds=1),
        lease_deadline=None,
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=user_message_id,
            created_at=_NOW,
        ),
    )

    with pytest.raises(AppException):
        await run_mandatory_recovery_sweep(lambda: uow)

    assert durable.actions[action.action_id].state == DurableActionState.OPEN
