"""Helpers for ContinueAssistantMessageUseCase tests."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator, Callable, Sequence
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamMetadataEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.identifiers import (
    DurationMilliseconds,
    DurationSeconds,
    MessageId,
    PartId,
    SessionId,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCase
from tests.factories import validate_json_object
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def make_session(session_id: SessionId, user_id: UserId) -> ChatSession:
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )


def text_message(
    *,
    message_id: MessageId,
    session_id: SessionId,
    user_id: UserId,
    role: MessageRole,
    text: str,
    parent_id: MessageId | None,
) -> ChatMessage:
    return ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text=text)],
        parent_chat_message_id=parent_id,
        created_at=datetime.now(UTC),
    )


def make_usecase(
    uow: StubUnitOfWork,
    provider: LLMProviderInterface,
    *,
    abort_persist_timeout_seconds: DurationSeconds = 5,
    stream_registry: ChatStreamRegistryInterface | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> ContinueAssistantMessageUseCase:
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    storage = AsyncMock(spec=MediaStorageInterface)
    return ContinueAssistantMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=abort_persist_timeout_seconds,
        stream_registry=stream_registry,
        resource_supervisor=resource_supervisor,
    )


async def consume(stream: AsyncGenerator[ChatStreamEvent]) -> list[ChatStreamEvent]:
    return [chunk async for chunk in stream]


def stream_with_deltas(*deltas: str, include_done: bool = True) -> AsyncGenerator[ChatStreamEvent]:
    async def sse_stream(*a: Any, **kw: Any) -> AsyncGenerator[ChatStreamEvent]:
        for delta in deltas:
            yield event_from_sse_fixture(f'data: {{"choices":[{{"delta":{{"content":{json.dumps(delta)}}}}}]}}\n\n')
        if include_done:
            yield event_from_sse_fixture("data: [DONE]\n\n")

    return sse_stream()


def stream_delta_factory(*deltas: str) -> Callable[..., AsyncGenerator[ChatStreamEvent]]:
    def create_stream(*args: object, **kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        return stream_with_deltas(*deltas)

    return create_stream


def provider_generation_telemetry_payload(
    *,
    answer_part_id: PartId | None = None,
    reasoning_part_id: PartId | None = None,
    include_answer_part: bool = True,
    include_reasoning_part: bool = False,
    include_reasoning_transition: bool = False,
    time_to_first_token_ms: DurationMilliseconds | None = 42,
) -> dict[str, Any]:
    telemetry: dict[str, Any] = {}
    if time_to_first_token_ms is not None:
        telemetry["time_to_first_token_ms"] = time_to_first_token_ms

    part_telemetry: dict[str, dict[str, str]] = {}
    if include_reasoning_part and reasoning_part_id is not None:
        part_telemetry[str(reasoning_part_id)] = {"source": "reasoning"}
    if include_answer_part and answer_part_id is not None:
        part_telemetry[str(answer_part_id)] = {"source": "answer"}
    if part_telemetry:
        telemetry["part_telemetry"] = part_telemetry

    if include_reasoning_transition and reasoning_part_id is not None and answer_part_id is not None:
        telemetry["transition_telemetry"] = [
            {
                "from_part_id": str(reasoning_part_id),
                "to_part_id": str(answer_part_id),
                "kind": "reasoning_to_answer",
            }
        ]

    return telemetry


def stream_with_metadata_payload(
    *,
    telemetry: dict[str, Any] | None,
    delta: str = " suffix",
    include_done: bool = True,
) -> Callable[..., AsyncGenerator[ChatStreamEvent]]:
    async def sse_stream(*a: Any, **kw: Any) -> AsyncGenerator[ChatStreamEvent]:
        yield event_from_sse_fixture(f'data: {{"choices":[{{"delta":{{"content":{json.dumps(delta)}}}}}]}}\n\n')
        if telemetry is not None:
            yield StreamMetadataEvent.model_validate({"generation_telemetry": telemetry})
        if include_done:
            yield event_from_sse_fixture("data: [DONE]\n\n")

    return sse_stream


async def seed_branch(
    uow: StubUnitOfWork,
    *,
    session_id: SessionId,
    user_id: UserId,
) -> tuple[ChatMessage, ChatMessage, ChatMessage, ChatMessage]:
    root_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Q1",
        parent_id=None,
    )
    previous_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="A1",
        parent_id=root_user.id,
    )
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Q2",
        parent_id=previous_assistant.id,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Original prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    for message in (root_user, previous_assistant, parent_user, source_assistant):
        await uow.chat_message_command.add_session_message(session_id, message)
    return root_user, previous_assistant, parent_user, source_assistant


def metadata_payloads(chunks: Sequence[str | ChatStreamEvent]) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for chunk in chunks:
        wire_chunk = serialize_chat_stream_event(chunk) if not isinstance(chunk, str) else chunk
        for line in wire_chunk.splitlines():
            if not line.startswith("data:"):
                continue
            raw_payload = line.removeprefix("data:").strip()
            if raw_payload == "[DONE]":
                continue
            decoded: object = json.loads(raw_payload)
            decoded_payload = validate_json_object(decoded)
            if decoded_payload.get("type") == "metadata":
                payloads.append(decoded_payload)
    return payloads
