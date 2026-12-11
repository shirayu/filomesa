"""Tests for the durable action settlement cause surfaced on settled runtime history."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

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
from filomesa.usecase.chat.get_runtime_history import (
    GetRuntimeHistoryRequest,
    GetRuntimeHistorySettledResult,
    GetRuntimeHistoryUseCase,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.durable_action_repository import StubDurableActionRepository
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


async def _seed_session(
    uow: StubUnitOfWork,
    *,
    revision: int = 2,
) -> tuple[uuid.UUID, uuid.UUID]:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Runtime history",
            revision=revision,
        )
    )
    return session_id, user_id


def _durable(uow: StubUnitOfWork) -> StubDurableActionRepository:
    return uow.durable_action


@pytest.mark.asyncio
async def test_settled_payload_includes_stop_partial_action_proof() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    user_message = make_text_message(
        MessageRole.USER,
        "stop prompt",
        message_id=user_message_id,
        session_id=session_id,
        user_id=user_id,
    )
    assistant_message = make_text_message(
        MessageRole.ASSISTANT,
        "partial",
        message_id=assistant_message_id,
        session_id=session_id,
        user_id=user_id,
    )
    assistant_message.parent_chat_message_id = user_message_id
    await uow.chat_message_command.add_session_message(session_id, user_message)
    await uow.chat_message_command.add_session_message(session_id, assistant_message)
    durable = _durable(uow)
    action_id = uuid.uuid4()
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(3),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=assistant_message_id,
        settled_action_id=action_id,
        updated_at=datetime.now(UTC),
    )
    durable.actions[action_id] = DurableActionRecord(
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
        state=DurableActionState.CLOSED,
        claim_deadline=durable.db_now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(7),
        lease_deadline=durable.db_now + timedelta(seconds=30),
        stop_requested_at=durable.db_now,
        terminal_result={"status": "persisted", "partial": True},
        write_epoch_id=uuid.uuid4(),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, GetRuntimeHistorySettledResult)
    settled = result.history
    assert settled.action_settlement is not None
    assert settled.action_settlement.action_id == action_id
    assert settled.action_settlement.action_kind == DurableActionKind.SEND
    assert settled.action_settlement.selected_message_id == assistant_message_id
    assert settled.action_settlement.terminal_result == {"status": "persisted", "partial": True}


@pytest.mark.asyncio
async def test_settled_payload_includes_action_proof_for_non_partial_success() -> None:
    """Cause surfacing must not be limited to stop-partial results (widened contract)."""
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    assistant_message_id = uuid.uuid4()
    assistant_message = make_text_message(
        MessageRole.ASSISTANT,
        "full answer",
        message_id=assistant_message_id,
        session_id=session_id,
        user_id=user_id,
    )
    await uow.chat_message_command.add_session_message(session_id, assistant_message)
    durable = _durable(uow)
    action_id = uuid.uuid4()
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=assistant_message_id,
        settled_action_id=action_id,
        updated_at=datetime.now(UTC),
    )
    durable.actions[action_id] = DurableActionRecord(
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=uuid.uuid4(),
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
        state=DurableActionState.CLOSED,
        claim_deadline=durable.db_now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(7),
        lease_deadline=durable.db_now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result={"status": "persisted", "partial": False},
        write_epoch_id=uuid.uuid4(),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, GetRuntimeHistorySettledResult)
    settled = result.history
    assert settled.action_settlement is not None
    assert settled.action_settlement.terminal_result == {"status": "persisted", "partial": False}


@pytest.mark.asyncio
async def test_settled_payload_omits_action_proof_when_header_cause_is_null() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    message_id = uuid.uuid4()
    message = make_text_message(
        MessageRole.USER,
        "edited without a durable cause",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    await uow.chat_message_command.add_session_message(session_id, message)
    durable = _durable(uow)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )

    result = await GetRuntimeHistoryUseCase(uow).execute(
        GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id)
    )

    assert isinstance(result, GetRuntimeHistorySettledResult)
    settled = result.history
    assert settled.action_settlement is None


@pytest.mark.asyncio
async def test_settled_payload_rejects_action_without_terminal_result() -> None:
    """A settlement cause without its terminal result violates the runtime history contract."""
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    message_id = uuid.uuid4()
    message = make_text_message(
        MessageRole.ASSISTANT,
        "missing terminal result",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    await uow.chat_message_command.add_session_message(session_id, message)
    durable = _durable(uow)
    action_id = uuid.uuid4()
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=message_id,
        settled_action_id=action_id,
        updated_at=datetime.now(UTC),
    )
    durable.get_owner_scoped_terminal_action = AsyncMock(
        spec=durable.get_owner_scoped_terminal_action,
        return_value=SimpleNamespace(action_id=action_id, kind=DurableActionKind.SEND, terminal_result=None),
    )

    with pytest.raises(AppException, match="has no terminal result"):
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))
