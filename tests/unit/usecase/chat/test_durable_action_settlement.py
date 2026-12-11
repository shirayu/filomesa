"""Durable action terminal settlement product coverage."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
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
from filomesa.domain.value_objects.identifiers import SessionRevision
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.durable_action_settlement import (
    FALLBACK_SETTLEMENT_MISMATCH_CAUSE,
    _validate_terminal_selection,
    expire_action_with_fallback,
    settle_claimed_action_fallback,
    terminalize_claimed_action,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NOW = datetime(2035, 1, 1, tzinfo=UTC)


def _target(user_message_id: uuid.UUID, assistant_message_id: uuid.UUID) -> SendActionTarget:
    return SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )


async def _setup(
    *,
    effect: SettlementEffect,
    session_revision: SessionRevision,
    opened_revision: SessionRevision,
) -> tuple[StubUnitOfWork, DurableActionRecord, uuid.UUID, uuid.UUID]:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    durable.db_now = _NOW
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="settlement", revision=session_revision)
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
    action = DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=effect,
        target=_target(user_message_id, assistant_message_id),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=opened_revision,
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
        state=DurableActionState.CLAIMED,
        claim_deadline=_NOW + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        lease_deadline=_NOW + timedelta(seconds=30),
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
    return uow, action, user_message_id, assistant_message_id


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("effect", "opened_revision", "expected_revision"),
    [
        (SettlementEffect.HISTORY_BLOCKING, 2, 2),
        (SettlementEffect.TREE_STABLE, 1, 1),
    ],
)
async def test_fallback_settlement_uses_stored_fallback_without_revision_bump(
    effect: SettlementEffect,
    opened_revision: int,
    expected_revision: int,
) -> None:
    uow, action, user_message_id, _ = await _setup(
        effect=effect,
        session_revision=opened_revision,
        opened_revision=opened_revision,
    )

    await settle_claimed_action_fallback(
        uow=uow,
        action=action,
        result={"status": "provider-failed"},
    )

    settled = uow.durable_action.settlements[action.session_id]
    assert settled.status == RuntimeHistoryStatus.SETTLED
    assert settled.settled_revision == expected_revision
    assert settled.selection_kind == RuntimeSelectionKind.SELECTED_LEAF
    assert settled.selected_message_id == user_message_id
    assert settled.settlement_generation == 2
    uow.assert_committed()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("effect", "opened_revision", "expected_revision"),
    [
        (SettlementEffect.HISTORY_BLOCKING, 2, 2),
        (SettlementEffect.TREE_STABLE, 1, 1),
    ],
)
async def test_expiry_settlement_uses_product_and_stored_fallback_without_revision_bump(
    effect: SettlementEffect,
    opened_revision: int,
    expected_revision: int,
) -> None:
    uow, action, user_message_id, _ = await _setup(
        effect=effect,
        session_revision=opened_revision,
        opened_revision=opened_revision,
    )

    await expire_action_with_fallback(
        uow=uow,
        action=action.model_copy(update={"state": DurableActionState.OPEN}),
        result={"status": "expired"},
    )

    durable = uow.durable_action
    expired = durable.actions[action.action_id]
    settled = durable.settlements[action.session_id]
    assert expired.state == DurableActionState.EXPIRED
    assert expired.terminal_result == {"status": "expired"}
    assert settled.status == RuntimeHistoryStatus.SETTLED
    assert settled.settled_revision == expected_revision
    assert settled.selection_kind == RuntimeSelectionKind.SELECTED_LEAF
    assert settled.selected_message_id == user_message_id
    assert settled.settlement_generation == 2
    uow.assert_committed()


@pytest.mark.asyncio
async def test_assistant_persisted_settlement_requires_one_revision_bump() -> None:
    uow, action, _, assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(3),
        opened_revision=make_session_revision(2),
    )
    await uow.chat_message_command.add_session_message(
        action.session_id,
        ChatMessage(
            id=assistant_message_id,
            session_id=action.session_id,
            user_id=action.user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=action.fallback_message_id,
            created_at=_NOW + timedelta(seconds=1),
        ),
    )

    await terminalize_claimed_action(
        uow=uow,
        action=action,
        revision=make_session_revision(3),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=assistant_message_id,
        result={"status": "persisted", "partial": False},
    )

    settled = uow.durable_action.settlements[action.session_id]
    assert settled.settled_revision == 3
    assert settled.selected_message_id == assistant_message_id


@pytest.mark.asyncio
async def test_terminalize_rejects_missing_claim_proof() -> None:
    uow, action, _user_message_id, assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(3),
        opened_revision=make_session_revision(2),
    )

    with pytest.raises(AppException, match="no claim proof"):
        await terminalize_claimed_action(
            uow=uow,
            action=action.model_copy(update={"claim_owner_id": None}),
            revision=make_session_revision(3),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=assistant_message_id,
            result={"status": "persisted"},
        )


@pytest.mark.asyncio
async def test_terminalize_rejects_inactive_settlement_and_terminalize_failure() -> None:
    uow, action, _user_message_id, assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(3),
        opened_revision=make_session_revision(2),
    )
    await uow.chat_message_command.add_session_message(
        action.session_id,
        ChatMessage(
            id=assistant_message_id,
            session_id=action.session_id,
            user_id=action.user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=action.fallback_message_id,
            created_at=_NOW,
        ),
    )
    durable = uow.durable_action
    durable.settlements[action.session_id] = durable.settlements[action.session_id].model_copy(
        update={"status": RuntimeHistoryStatus.SETTLED}
    )
    with pytest.raises(AppException, match="not active"):
        await terminalize_claimed_action(
            uow=uow,
            action=action,
            revision=make_session_revision(3),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=assistant_message_id,
            result={"status": "persisted"},
        )

    durable.settlements[action.session_id] = durable.settlements[action.session_id].model_copy(
        update={"status": RuntimeHistoryStatus.UNSETTLED}
    )
    with pytest.raises(AppException, match="terminal proof was rejected"):
        await terminalize_claimed_action(
            uow=uow,
            action=action.model_copy(update={"fence": make_action_fence(999)}),
            revision=make_session_revision(3),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=assistant_message_id,
            result={"status": "persisted"},
        )


@pytest.mark.asyncio
async def test_fallback_settlement_rejects_missing_settlement_header() -> None:
    uow, action, _user_message_id, _assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    durable = uow.durable_action
    durable.settlements.pop(action.session_id)

    with pytest.raises(AppException, match="settlement is not active"):
        await settle_claimed_action_fallback(
            uow=uow,
            action=action,
            result={"status": "provider-failed"},
        )


@pytest.mark.asyncio
async def test_expiry_settlement_rejects_missing_header_and_failed_expiry_proof() -> None:
    uow, action, _user_message_id, _assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    durable = uow.durable_action
    durable.settlements.pop(action.session_id)

    with pytest.raises(AppException, match="settlement is not active"):
        await expire_action_with_fallback(
            uow=uow,
            action=action,
            result={"status": "expired"},
        )

    durable.settlements[action.session_id] = SessionSettlementRecord(
        session_id=action.session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=_NOW,
    )
    with pytest.raises(AppException, match="expiry proof was rejected"):
        await expire_action_with_fallback(
            uow=uow,
            action=action.model_copy(update={"action_id": uuid.uuid4()}),
            result={"status": "expired"},
        )


@pytest.mark.asyncio
async def test_terminal_selection_rejects_empty_missing_unknown_and_non_leaf_selection() -> None:
    uow, action, user_message_id, _assistant_message_id = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    child_id = uuid.uuid4()
    await uow.chat_message_command.add_session_message(
        action.session_id,
        ChatMessage(
            id=child_id,
            session_id=action.session_id,
            user_id=action.user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=user_message_id,
            created_at=_NOW,
        ),
    )

    cases = [
        (RuntimeSelectionKind.EMPTY, None, "Terminal empty selection is invalid"),
        (RuntimeSelectionKind.SELECTED_LEAF, None, "Terminal selection is missing"),
        (RuntimeSelectionKind.SELECTED_LEAF, uuid.uuid4(), "Terminal selection does not exist"),
        (RuntimeSelectionKind.SELECTED_LEAF, user_message_id, "Terminal selection is not a leaf"),
    ]
    for selection_kind, selected_message_id, message in cases:
        with pytest.raises(AppException, match=message):
            await _validate_terminal_selection(
                uow,
                action,
                make_session_revision(2),
                selection_kind,
                selected_message_id,
            )


@pytest.mark.asyncio
async def test_fallback_mismatch_is_payloadless_fatal_handoff_boundary() -> None:
    uow, action, user_message_id, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    await uow.chat_message_command.add_session_message(
        action.session_id,
        ChatMessage(
            id=uuid.uuid4(),
            session_id=action.session_id,
            user_id=action.user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=user_message_id,
            created_at=_NOW + timedelta(seconds=1),
        ),
    )

    resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)

    with pytest.raises(AppException) as exc_info:
        await settle_claimed_action_fallback(
            uow=uow,
            action=action,
            result={"status": "provider-failed", "secret": "must-not-leak"},
            resource_supervisor=resource_supervisor,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Durable fallback settlement mismatch"
    uow.assert_not_committed()
    resource_supervisor.emit_runtime_resource_fatal.assert_called_once_with(cause=FALLBACK_SETTLEMENT_MISMATCH_CAUSE)
    for call in resource_supervisor.emit_runtime_resource_fatal.call_args_list:
        assert "must-not-leak" not in str(call)
        assert "provider-failed" not in str(call)


@pytest.mark.asyncio
async def test_fallback_mismatch_without_supervisor_still_raises_and_does_not_commit() -> None:
    """Callers that pass no supervisor (e.g. the recovery sweep) keep the original
    fail-closed behavior; the fatal handoff is additive, not a replacement for raising."""
    uow, action, user_message_id, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    await uow.chat_message_command.add_session_message(
        action.session_id,
        ChatMessage(
            id=uuid.uuid4(),
            session_id=action.session_id,
            user_id=action.user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            parent_chat_message_id=user_message_id,
            created_at=_NOW + timedelta(seconds=1),
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await settle_claimed_action_fallback(
            uow=uow,
            action=action,
            result={"status": "provider-failed"},
        )

    assert exc_info.value.message == "Durable fallback settlement mismatch"
    uow.assert_not_committed()
