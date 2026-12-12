"""SSE serialization for typed chat stream events."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator

from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    ControlEvent,
    DoneEvent,
    ModelLoadingEvent,
    ProviderChunkEvent,
    StreamErrorEvent,
    StreamMetadataEvent,
)


def serialize_chat_stream_event(event: ChatStreamEvent) -> str:
    """Serialize one internal event to the existing public SSE wire frame."""
    if isinstance(event, ProviderChunkEvent):
        return _serialize_json_payload(_provider_chunk_payload(event), compact=True)
    if isinstance(event, ModelLoadingEvent):
        return _serialize_json_payload(_model_loading_payload(event), compact=True)
    if isinstance(event, StreamErrorEvent):
        return f"data: {event.data.model_dump_json()}\n\n"
    if isinstance(event, DoneEvent):
        return "data: [DONE]\n\n"
    if isinstance(event, ControlEvent):
        return f"data: {event.data.model_dump_json()}\n\n"
    return _serialize_json_payload(_metadata_payload(event))


def _serialize_json_payload(payload: dict[str, object], *, compact: bool = False) -> str:
    separators = (",", ":") if compact else None
    return f"data: {json.dumps(payload, separators=separators)}\n\n"


def _model_loading_payload(event: ModelLoadingEvent) -> dict[str, object]:
    payload: dict[str, object] = {"type": "model_loading"}
    if event.queue_position is not None:
        payload["queue_position"] = event.queue_position
    return payload


def _metadata_payload(event: StreamMetadataEvent) -> dict[str, object]:
    payload: dict[str, object] = {"type": "metadata"}
    for field_name in ("generation_request", "generation_result", "generation_telemetry"):
        field_value = getattr(event, field_name)
        if field_value is not None:
            payload[field_name] = field_value.model_dump(mode="json", exclude_none=True)
    if event.persisted_chat_message is not None:
        payload["persisted_chat_message"] = event.persisted_chat_message.model_dump(mode="json")
    if event.persisted_message is not None:
        payload["persisted_message"] = event.persisted_message.model_dump(mode="json")
    if event.session_revision is not None:
        payload["session_revision"] = event.session_revision
    # Preserve the legacy metadata key order: the evidence map preceded the
    # optional compatibility field in the original usecase serializer.
    if event.evidence_by_step is not None:
        payload["evidence_by_step"] = event.evidence_by_step
    if event.persistence_evidence is not None:
        payload["persistence_evidence"] = event.persistence_evidence
    return payload


def _provider_chunk_payload(event: ProviderChunkEvent) -> dict[str, object]:
    choices: list[dict[str, object]] = []
    for choice in event.choices:
        delta = choice.delta
        delta_payload: dict[str, object] = {
            "audio": delta.audio,
            "content": delta.content,
            "function_call": delta.function_call,
            "refusal": delta.refusal,
            "role": delta.role,
            "tool_calls": delta.tool_calls,
        }
        for field_name in ("reasoning_content", "reasoning_details", "reasoning"):
            if field_name in delta.model_fields_set:
                delta_payload[field_name] = getattr(delta, field_name)
        choices.append(
            {
                "delta": delta_payload,
                "index": choice.index,
                "finish_reason": choice.finish_reason,
                "logprobs": choice.logprobs,
            }
        )
    return {
        "id": event.upstream_id,
        "choices": choices,
        "created": event.created,
        "model": event.model,
        "object": event.object,
        "moderation": event.moderation,
        "obfuscation": event.obfuscation,
        "service_tier": event.service_tier,
        "system_fingerprint": event.system_fingerprint,
        "usage": event.usage.model_dump(mode="json") if event.usage is not None else None,
    }


async def serialize_chat_stream(completion: AsyncGenerator[ChatStreamEvent]) -> AsyncGenerator[str]:
    """Serialize a typed internal stream at the HTTP presentation boundary."""
    async for event in completion:
        yield serialize_chat_stream_event(event)
