"""Tests for request provenance added to provider stream metadata."""

import uuid
from collections.abc import AsyncGenerator

import pytest

from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import StreamMetadataEvent
from filomesa.domain.value_objects.generation_record import (
    GenerationContextSelection,
    GenerationRequestSnapshot,
)
from filomesa.usecase.chat.send_chat_message_streaming import _stream_provider_chunks
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext
from filomesa.usecase.chat.stream_persistence import AssistantStreamState


@pytest.mark.asyncio
async def test_stream_path_attaches_request_context_selection_to_provider_metadata() -> None:
    selected = GenerationContextSelection(
        message_ids=[uuid.UUID("00000000-0000-0000-0000-000000000002")],
    )
    original = StreamMetadataEvent(generation_request=GenerationRequestSnapshot(model="provider/model"))

    async def provider_events() -> AsyncGenerator[StreamMetadataEvent]:
        yield original

    context = object.__new__(StreamContext)
    context.stream_registry = None
    context.session_id = uuid.uuid4()
    context.assistant_message_id = uuid.uuid4()
    context.heartbeat = None
    context.context_selection = selected
    context.chat_prompt_config = ChatPromptConfig(history_message_count=1)
    context.stop_was_requested = False
    state = AssistantStreamState()
    output = [chunk async for chunk in _stream_provider_chunks(context, provider_events(), state)]

    assert output == []
    assert state.metadata.generation_request is not None
    assert state.metadata.generation_request.model == "provider/model"
    assert state.metadata.generation_request.context_selection == selected
    assert state.metadata.generation_request.chat_prompt_config == context.chat_prompt_config
    assert original.generation_request is not None
    assert original.generation_request.context_selection is None
