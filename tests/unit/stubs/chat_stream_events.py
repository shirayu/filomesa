"""Adapters for fixed SSE fixtures used by internal stream tests."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Iterable
from typing import Any, cast

from pydantic import ValidationError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    ControlEvent,
    DoneEvent,
    ModelLoadingEvent,
    ProviderChunkEvent,
    StreamChoice,
    StreamDelta,
    StreamErrorEvent,
    StreamMetadataEvent,
)
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.streaming_error import StreamingErrorData, StreamingErrorType
from filomesa.infrastructure.providers.streaming_error_serializer import format_stream_error


def event_from_sse_fixture(frame: str) -> ChatStreamEvent:
    """Convert a fixed public fixture frame to the corresponding internal event."""
    lines = [line.removeprefix("data:").strip() for line in frame.splitlines() if line.startswith("data:")]
    if lines == ["[DONE]"]:
        return DoneEvent()
    if not lines:
        return ProviderChunkEvent(
            choices=[StreamChoice(index=0, delta=StreamDelta(content=frame))],
            id="fixture",
            created=0,
            model="fixture",
            object="chat.completion.chunk",
        )
    try:
        payload = cast(dict[str, Any], json.loads(lines[0]))
    except json.JSONDecodeError:
        return ProviderChunkEvent(
            choices=[StreamChoice(index=0, delta=StreamDelta(content=lines[0]))],
            id="fixture",
            created=0,
            model="fixture",
            object="chat.completion.chunk",
        )
    if payload.get("type") == "metadata":
        return StreamMetadataEvent.model_validate({key: value for key, value in payload.items() if key != "type"})
    if payload.get("type") == "model_loading":
        return ModelLoadingEvent(message=str(payload.get("message", "")), queue_position=payload.get("queue_position"))
    if "error" in payload:
        try:
            return StreamErrorEvent(data=StreamingErrorData.model_validate(payload))
        except ValidationError:
            pass
        error_payload = payload["error"]
        message = (
            cast(dict[str, Any], error_payload).get("message", "stream failed")
            if isinstance(error_payload, dict)
            else "stream failed"
        )
        return format_stream_error(
            AppException(ServerErrorCode.INTERNAL_ERROR, str(message)),
            StreamingErrorType.STREAMING_ERROR,
        )
    if "action_id" in payload:
        return ControlEvent(data=DurableControlFrame.model_validate(payload))
    return ProviderChunkEvent.model_validate(
        {
            "id": payload.get("id"),
            "choices": payload.get("choices", []),
            "created": payload.get("created"),
            "model": payload.get("model"),
            "object": payload.get("object"),
            "service_tier": payload.get("service_tier"),
            "system_fingerprint": payload.get("system_fingerprint"),
            "usage": payload.get("usage"),
            "moderation": payload.get("moderation"),
            "obfuscation": payload.get("obfuscation"),
        }
    )


async def events_from_sse_fixtures(frames: Iterable[str]) -> AsyncGenerator[ChatStreamEvent]:
    """Yield typed events for legacy wire fixtures in provider-facing test doubles."""
    for frame in frames:
        yield event_from_sse_fixture(frame)


def event_from_json_payload(payload: dict[str, object]) -> ChatStreamEvent:
    """Build one typed event from an independently-owned expected JSON payload."""
    if payload.get("type") == "metadata":
        return StreamMetadataEvent.model_validate(payload)
    return ProviderChunkEvent.model_validate(payload)
