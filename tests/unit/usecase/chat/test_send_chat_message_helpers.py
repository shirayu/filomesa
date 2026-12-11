"""Tests for SendChatMessageUseCase helper functions."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.save_chat_messages_runtime_selection import initialize_new_session_runtime_selection
from filomesa.usecase.chat.send_chat_message import _target_matches_message
from filomesa.usecase.chat.send_chat_message_helpers import (
    build_ordered_history,
    ensure_assistant_message_id_available,
    ensure_assistant_message_id_not_used_by_another_session,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import make_session, text_message


def test_build_ordered_history_returns_full_history_when_requested_message_is_missing() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    existing_message = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="existing",
        parent_id=None,
    )
    history = [existing_message]

    ordered_history = build_ordered_history(history, uuid.uuid4())

    assert ordered_history is history


@pytest.mark.asyncio
async def test_ensure_assistant_message_id_available_rejects_id_used_by_another_session() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_session_command.create_session(make_session(other_session_id, user_id))
    await uow.chat_message_command.add_session_message(
        other_session_id,
        text_message(
            message_id=assistant_message_id,
            session_id=other_session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="already saved",
            parent_id=None,
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await ensure_assistant_message_id_not_used_by_another_session(
            uow,
            session_id=session_id,
            user_id=user_id,
            assistant_message_id=assistant_message_id,
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND


@pytest.mark.asyncio
async def test_ensure_assistant_message_id_available_allows_same_session_retry_candidate() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(
        session_id,
        text_message(
            message_id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="already saved",
            parent_id=None,
        ),
    )

    await ensure_assistant_message_id_available(
        uow,
        session_id=session_id,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
    )


def test_send_target_match_helper_rejects_continue_target() -> None:
    message = text_message(
        message_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=MessageRole.USER,
        text="message",
        parent_id=None,
    )
    target = ContinueActionTarget(
        action_kind=DurableActionKind.CONTINUE,
        source_assistant_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=uuid.uuid4(),
        delete_source=False,
        edited_content_digest=edited_content_digest(None),
    )

    assert _target_matches_message(target, message) is False


@pytest.mark.asyncio
async def test_initialize_new_session_runtime_selection_is_noop_without_persisted_messages() -> None:
    uow = StubUnitOfWork()

    await initialize_new_session_runtime_selection(uow, uuid.uuid4(), [])

    chat_session_command = uow.chat_session_command
    assert chat_session_command.initialize_session_runtime_selection_calls.calls == []
