"""Revision-conflict tests for ContinueAssistantMessageUseCase persistence."""

import uuid

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import make_session, seed_branch


@pytest.mark.asyncio
@pytest.mark.parametrize("delete_source_after_continue", [False, True])
async def test_persist_continuation_message_classifies_lost_revision_bump_as_conflict(
    monkeypatch: pytest.MonkeyPatch,
    delete_source_after_continue: bool,
) -> None:
    """Continuation finalization cannot silently win after another tab advances revision."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    session = await uow.chat_session_command.create_session(make_session(session_id, user_id))
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    async def lose_bump_after_concurrent_update(*args: object, **kwargs: object) -> None:
        await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    monkeypatch.setattr(uow.chat_session_command, "bump_session_revision_for_user", lose_bump_after_concurrent_update)

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_assistant.id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                delete_source_after_continue=delete_source_after_continue,
                chat_prompt_config=None,
            ),
            source_message=source_assistant,
            full_content=f"{source_assistant.text_content} new",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=delete_source_after_continue,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    uow.assert_not_committed()
    uow.assert_rolled_back()
