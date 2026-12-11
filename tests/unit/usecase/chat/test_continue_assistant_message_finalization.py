"""Finalization failure coverage for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import DoneEvent, ProviderChunkEvent
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    metadata_payloads,
    seed_branch,
    stream_delta_factory,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("delete_source_after_continue", [False, True])
async def test_continue_assistant_message_final_revision_miss_finishes_stream_without_metadata(
    delete_source_after_continue: bool,
) -> None:
    """A race after response creation must not raise a handled AppException after SSE starts."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    root_user, previous_assistant, parent_user, source_assistant = await seed_branch(
        uow, session_id=session_id, user_id=user_id
    )
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=delete_source_after_continue,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    bumped = await uow.chat_session_command.bump_session_revision_for_user(user_id, session_id, 1)
    assert bumped is not None

    chunks = await consume(response.completion)

    assert len(chunks) == 2
    assert isinstance(chunks[0], ProviderChunkEvent)
    assert chunks[0].choices[0].delta.content == " suffix"
    assert isinstance(chunks[1], DoneEvent)
    assert metadata_payloads(chunks) == []
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert {message.id for message in saved_messages} == {
        root_user.id,
        previous_assistant.id,
        parent_user.id,
        source_assistant.id,
    }
    assert assistant_message_id not in {message.id for message in saved_messages}
