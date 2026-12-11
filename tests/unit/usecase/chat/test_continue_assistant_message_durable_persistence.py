"""Durable persistence regressions for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.durable_action_repository import StubDurableActionRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    metadata_payloads,
    seed_branch,
    stream_delta_factory,
)


@pytest.mark.asyncio
async def test_continue_assistant_message_uses_durable_action_revision_bump_for_terminal_persist() -> None:
    """Production Continue streams persist under the admitted durable action owner."""
    durable = StubDurableActionRepository()
    uow = StubUnitOfWork(durable_action=durable)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, parent_user, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None
    assert parent_user.id is not None
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(1),
        settlement_generation=make_settlement_generation(1),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=source_assistant.id,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    assistant_message_id = uuid.uuid4()
    action_id = uuid.uuid4()
    target = ContinueActionTarget(
        action_kind=DurableActionKind.CONTINUE,
        source_assistant_message_id=source_assistant.id,
        parent_message_id=parent_user.id,
        assistant_message_id=assistant_message_id,
        delete_source=False,
    )

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=make_session_revision(1),
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            action_id=action_id,
            request_correlation_id=uuid.uuid4(),
            target=target,
            chat_prompt_config=None,
        )
    )
    durable.settlements[session_id] = durable.settlements[session_id].model_copy(
        update={
            "status": RuntimeHistoryStatus.UNSETTLED,
            "settled_revision": None,
            "selection_kind": None,
            "selected_message_id": None,
        }
    )
    chunks = await consume(response.completion)

    metadata = metadata_payloads(chunks)[-1]
    command = uow.chat_session_command
    assert metadata["session_revision"] == 2
    assert durable.actions[action_id].terminal_result == {"status": "persisted", "partial": False}
    command.bump_session_revision_for_durable_action_calls.assert_called_once_with(
        user_id,
        session_id,
        make_session_revision(1),
        action_id,
    )


@pytest.mark.asyncio
async def test_persist_continuation_rejects_false_source_delete_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, parent_user, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert parent_user.id is not None
    assert source_assistant.id is not None
    assistant_message_id = uuid.uuid4()
    action_id = uuid.uuid4()
    target = ContinueActionTarget(
        action_kind=DurableActionKind.CONTINUE,
        source_assistant_message_id=source_assistant.id,
        parent_message_id=parent_user.id,
        assistant_message_id=assistant_message_id,
        delete_source=True,
    )
    now = datetime.now(UTC)
    action = DurableActionRecord(
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.CONTINUE,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest="digest",
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=source_assistant.id,
        state=DurableActionState.CLAIMED,
        claim_deadline=now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        lease_deadline=now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )
    uow.durable_action.actions[action_id] = action

    async def reject_source_delete(*args: object, **kwargs: object) -> bool:
        uow.chat_message_command.remove_session_message_calls.record(*args, **kwargs)
        return False

    monkeypatch.setattr(uow.chat_message_command, "remove_session_message", reject_source_delete)

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_assistant.id,
                user_id=user_id,
                expected_revision=make_session_revision(1),
                delete_source_after_continue=True,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=assistant_message_id,
                action_id=action_id,
                request_correlation_id=action.request_correlation_id,
                target=target,
                chat_prompt_config=None,
            ),
            source_message=source_assistant,
            full_content=f"{source_assistant.text_content} suffix",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=True,
            durable_action=action,
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED
    assert exc_info.value.message == "Failed to delete continuation source message"
    uow.chat_message_command.remove_session_message_calls.assert_called_once_with(
        session_id,
        source_assistant.id,
    )
    uow.chat_message_command.remove_settled_session_message_graph_calls.assert_not_called()
    uow.chat_session_command.bump_session_revision_for_durable_action_calls.assert_not_called()
    assert uow.durable_action.actions[action_id].terminal_result is None
    uow.assert_not_committed()
    uow.assert_rolled_back()
