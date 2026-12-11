"""Provider input tests for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig, HistoryMessageSelection
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCaseRequest,
)
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ProviderRequestPatch,
    ProviderRequestPatchMessage,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    seed_branch,
    stream_delta_factory,
)


@pytest.mark.asyncio
async def test_continue_assistant_message_sends_parent_history_and_edited_prefix_to_provider() -> None:
    """Provider input ends at the source parent plus the edited assistant prefix."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")

    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    root_user, previous_assistant, parent_user, source_assistant = await seed_branch(
        uow,
        session_id=session_id,
        user_id=user_id,
    )
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert [message.parts for message in provider_messages[:3]] == [
        root_user.parts,
        previous_assistant.parts,
        parent_user.parts,
    ]
    assert [message.role for message in provider_messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
        MessageRole.USER,
        MessageRole.ASSISTANT,
    ]
    assert provider_messages[-1].parts != source_assistant.parts
    assert provider_messages[-1].text_content == "Edited prefix"


@pytest.mark.asyncio
async def test_continue_assistant_message_preserves_completed_pairs_and_parent_user_for_pair_selection() -> None:
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    root_user, previous_assistant, parent_user, source_assistant = await seed_branch(
        uow,
        session_id=session_id,
        user_id=user_id,
    )
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            provider_request_patch=ProviderRequestPatch(),
            chat_prompt_config=ChatPromptConfig(
                history_message_count=0,
                history_message_selection=HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS,
            ),
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert [message.text_content for message in provider_messages] == [
        root_user.text_content,
        previous_assistant.text_content,
        parent_user.text_content,
        "Edited prefix",
    ]
    assert [message.role for message in provider_messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
        MessageRole.USER,
        MessageRole.ASSISTANT,
    ]


@pytest.mark.asyncio
async def test_continue_assistant_message_applies_provider_patch_without_persisting_patch_messages() -> None:
    """Workflow patches alter provider input and params without becoming saved chat messages."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" generated")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, parent_user, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(temperature=0.2, max_tokens=64),
            assistant_message_id=uuid.uuid4(),
            provider_request_patch=ProviderRequestPatch(
                params=ChatParams(temperature=0.9, top_p=0.5),
                request_messages=[
                    ProviderRequestPatchMessage(
                        role=MessageRole.USER,
                        parts=[TextPart(type=ContentPartType.TEXT, text="workflow-only user")],
                    ),
                    ProviderRequestPatchMessage(
                        role=MessageRole.ASSISTANT,
                        parts=[TextPart(type=ContentPartType.TEXT, text="workflow-only assistant")],
                    ),
                ],
                request_messages_mode=ProviderRequestPatchMode.APPEND,
            ),
            chat_prompt_config=ChatPromptConfig(history_message_count=1),
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert [message.text_content for message in provider_messages] == [
        "Q2",
        "Edited prefix",
        "workflow-only user",
        "workflow-only assistant",
    ]
    provider_params = provider.stream_chat_from_messages.call_args.kwargs["params"]
    assert provider_params.temperature == 0.9
    assert provider_params.max_tokens == 64
    assert provider_params.top_p == 0.5

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    saved_texts = [message.text_content for message in saved_messages]
    assert "workflow-only user" not in saved_texts
    assert "workflow-only assistant" not in saved_texts
    generated = [
        message
        for message in saved_messages
        if message.role == MessageRole.ASSISTANT and message.id not in {source_assistant.id}
    ]
    assert generated[-1].text_content == "Edited prefix generated"
    assert generated[-1].parent_chat_message_id == parent_user.id
