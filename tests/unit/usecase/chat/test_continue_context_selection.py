from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import GenerationContextSelection
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.continue_assistant_message_contract import ProviderRequestPatch, ProviderRequestPatchMessage
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    seed_branch,
    stream_delta_factory,
)


@pytest.mark.asyncio
async def test_continuation_persists_backend_derived_context_selection_without_provider_metadata() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    _, _, parent_user, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None and parent_user.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=ChatPromptConfig(),
        )
    )
    await consume(response.completion)

    messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [message for message in messages if message.continuation_source_message_id == source_assistant.id]
    assert len(generated) == 1
    assert generated[0].generation_request is not None
    assert generated[0].generation_request.context_selection is not None
    assert generated[0].generation_request.context_selection.message_ids[-1] == parent_user.id
    assert generated[0].generation_request.context_selection.selected_message_count == 3


@pytest.mark.asyncio
async def test_replaced_continuation_history_has_empty_backend_provenance() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=ChatPromptConfig(),
            provider_request_patch=ProviderRequestPatch(
                request_messages=[
                    ProviderRequestPatchMessage(
                        role=MessageRole.USER,
                        parts=[TextPart(type=ContentPartType.TEXT, text="replacement")],
                    ),
                ],
                request_messages_mode=ProviderRequestPatchMode.REPLACE,
            ),
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert [message.text_content for message in provider_messages] == ["replacement"]
    messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [message for message in messages if message.continuation_source_message_id == source_assistant.id]
    assert len(generated) == 1
    assert generated[0].generation_request is not None
    assert generated[0].generation_request.context_selection == GenerationContextSelection(
        message_ids=[], selected_message_count=0
    )
