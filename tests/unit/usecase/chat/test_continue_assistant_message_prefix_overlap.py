"""Prefix-overlap tests for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ReasoningPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continuation_content import merge_continuation_prefix_parts
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_session,
    make_usecase,
    metadata_payloads,
    stream_delta_factory,
    text_message,
)

CONTINUATION_OVERLAP_FIXTURES_PATH = (
    Path(__file__).parents[3] / "fixtures" / "chat_boundary" / "continuation_overlap.json"
)


def _load_continuation_overlap_fixtures() -> list[dict[str, Any]]:
    with CONTINUATION_OVERLAP_FIXTURES_PATH.open(encoding="utf-8") as fixture_file:
        return json.load(fixture_file)


@pytest.mark.parametrize("fixture", _load_continuation_overlap_fixtures(), ids=lambda fixture: fixture["case"])
def test_merge_continuation_prefix_matches_shared_boundary_fixture(fixture: dict[str, Any]) -> None:
    result = merge_continuation_prefix_parts(
        fixture["input"]["prefix"],
        fixture["input"]["provider_content"],
    )

    assert result.content == fixture["expected"]["content"]
    assert result.reasoning == fixture["expected"].get("reasoning", "")

    provider_chunks = fixture["input"].get("provider_chunks")
    if provider_chunks is not None:
        chunked_result = merge_continuation_prefix_parts(fixture["input"]["prefix"], "".join(provider_chunks))
        assert chunked_result.content == fixture["expected"]["content"]
        assert chunked_result.reasoning == fixture["expected"].get("reasoning", "")


@pytest.mark.asyncio
async def test_continue_assistant_message_folds_provider_prefix_repeat_before_persisting() -> None:
    """Provider content may repeat the prefix; saved text and metadata fold the overlap once."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory("Info is meaningful")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Info is",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content=None,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [
        message
        for message in saved_messages
        if message.id != source_assistant.id and message.role == MessageRole.ASSISTANT
    ]
    assert generated[-1].text_content == "Info is meaningful"
    persisted_chat_message = metadata_payloads(chunks)[-1]["persisted_chat_message"]
    assert persisted_chat_message["parts"] == [
        {"id": str(generated[-1].parts[0].id), "type": "text", "text": "Info is meaningful"}
    ]


@pytest.mark.asyncio
async def test_continue_assistant_message_extracts_content_level_think_reasoning_before_persisting() -> None:
    """Content-level think envelopes are stripped before prefix overlap and saved as reasoning."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory("<think>plan</think>Info is meaningful")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Info is",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content=None,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [
        message
        for message in saved_messages
        if message.id != source_assistant.id and message.role == MessageRole.ASSISTANT
    ][0]
    assert generated.text_content == "Info is meaningful"
    assert [part.type for part in generated.parts] == [ContentPartType.REASONING, ContentPartType.TEXT]
    reasoning = generated.parts[0]
    assert isinstance(reasoning, ReasoningPart)
    assert reasoning.thinking == "plan"
    persisted_chat_message = metadata_payloads(chunks)[-1]["persisted_chat_message"]
    assert persisted_chat_message["parts"][0]["type"] == "reasoning"
    assert persisted_chat_message["parts"][0]["thinking"] == "plan"
    assert persisted_chat_message["parts"][1]["text"] == "Info is meaningful"


@pytest.mark.asyncio
async def test_continue_assistant_message_folds_prefix_repeat_for_aborted_partial() -> None:
    """Cancellation persists normalized partial content when provider repeats the prefix."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"Info is meaningful"}}]}\n\n')
        await release_stream.wait()

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Info is",
        parent_id=parent_user.id,
    )
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            assistant_message_id=assistant_message_id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )
    assert await anext(response.completion)
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [message for message in saved_messages if message.id == assistant_message_id][0]
    assert generated.text_content == "Info is meaningful"
    assert generated.generation_result is not None
    assert generated.generation_result.finish_reason == "aborted"
