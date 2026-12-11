"""Additional focused coverage split from the sibling contract test module."""

import uuid
from datetime import timedelta
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.durable_action_settlement import (
    FALLBACK_SETTLEMENT_MISMATCH_CAUSE,
    expire_action_with_fallback,
    settle_claimed_action_fallback,
    terminalize_claimed_action,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
)
from tests.unit.usecase.chat.test_durable_action_settlement import _NOW, _setup


@pytest.mark.asyncio
async def test_expiry_fallback_mismatch_is_payloadless_fatal_handoff_boundary() -> None:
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
        await expire_action_with_fallback(
            uow=uow,
            action=action.model_copy(update={"state": DurableActionState.OPEN}),
            result={"status": "expired", "secret": "must-not-leak"},
            resource_supervisor=resource_supervisor,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Durable fallback settlement mismatch"
    uow.assert_not_committed()
    resource_supervisor.emit_runtime_resource_fatal.assert_called_once_with(cause=FALLBACK_SETTLEMENT_MISMATCH_CAUSE)
    for call in resource_supervisor.emit_runtime_resource_fatal.call_args_list:
        assert "must-not-leak" not in str(call)
        assert "expired" not in str(call)


@pytest.mark.asyncio
async def test_expiry_of_deleted_session_is_a_revision_conflict() -> None:
    uow, action, _, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    assert await uow.chat_session_command.delete_session(action.session_id)
    resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)

    with pytest.raises(AppException) as exc_info:
        await expire_action_with_fallback(
            uow=uow,
            action=action.model_copy(update={"state": DurableActionState.OPEN}),
            result={"status": "expired"},
            resource_supervisor=resource_supervisor,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    resource_supervisor.emit_runtime_resource_fatal.assert_not_called()


@pytest.mark.asyncio
async def test_non_fatal_settlement_rejection_does_not_reach_supervisor() -> None:
    """Only the fallback-mismatch classification reaches the supervisor; the ordinary
    (non-fatal) `SESSION_REVISION_CONFLICT` settlement rejection must not be forwarded,
    since `settle_claimed_action_fallback`'s revision always matches `opened_revision`
    and cannot itself raise this closed-row rejection."""
    uow, action, _, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )
    resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)

    with pytest.raises(AppException) as exc_info:
        await terminalize_claimed_action(
            uow=uow,
            action=action,
            revision=make_session_revision(3),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=uuid.uuid4(),
            result={"status": "persisted", "partial": False},
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    resource_supervisor.emit_runtime_resource_fatal.assert_not_called()


@pytest.mark.asyncio
async def test_fallback_requires_claim_proof_before_it_can_change_settlement() -> None:
    uow, action, _, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )

    with pytest.raises(AppException, match="has no claim proof") as exc_info:
        await settle_claimed_action_fallback(
            uow=uow,
            action=action.model_copy(update={"claim_owner_id": None}),
            result={"status": "provider-failed"},
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_fallback_rejects_a_terminal_proof_that_no_longer_matches_claim() -> None:
    uow, action, _, _ = await _setup(
        effect=SettlementEffect.HISTORY_BLOCKING,
        session_revision=make_session_revision(2),
        opened_revision=make_session_revision(2),
    )

    with pytest.raises(AppException, match="terminal proof was rejected") as exc_info:
        await settle_claimed_action_fallback(
            uow=uow,
            action=action.model_copy(update={"fence": make_action_fence(2)}),
            result={"status": "provider-failed"},
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    uow.assert_not_committed()
