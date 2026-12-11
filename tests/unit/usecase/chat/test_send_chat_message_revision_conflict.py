"""Revision-conflict tests for SendChatMessageUseCase persistence."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.send_chat_message_persistence import (
    persist_assistant_message,
    persist_user_message_if_not_exists,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session


@pytest.mark.asyncio
async def test_persist_user_message_classifies_lost_revision_bump_as_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A concurrent session mutation between user insert and revision bump is a conflict."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    session = await uow.chat_session_command.create_session(make_session(session_id, user_id))
    assert user_message.id is not None

    async def lose_bump_after_concurrent_update(*args: object, **kwargs: object) -> None:
        await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    monkeypatch.setattr(uow.chat_session_command, "bump_session_revision_for_user", lose_bump_after_concurrent_update)

    with pytest.raises(AppException) as exc_info:
        await persist_user_message_if_not_exists(
            uow=uow,
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            message_id=user_message.id,
            expected_revision=1,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    uow.assert_not_committed()
    uow.assert_rolled_back()


@pytest.mark.asyncio
async def test_persist_assistant_message_classifies_lost_revision_bump_as_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Assistant finalization must not succeed when its conditional revision bump loses."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    session = await uow.chat_session_command.create_session(make_session(session_id, user_id))

    async def lose_bump_after_concurrent_update(*args: object, **kwargs: object) -> None:
        await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    monkeypatch.setattr(uow.chat_session_command, "bump_session_revision_for_user", lose_bump_after_concurrent_update)

    with pytest.raises(AppException) as exc_info:
        await persist_assistant_message(
            uow=uow,
            session_id=session_id,
            user_id=user_id,
            message_id=uuid.uuid4(),
            parent_message_id=uuid.uuid4(),
            full_content="assistant",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            expected_revision=1,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    uow.assert_not_committed()
    uow.assert_rolled_back()
