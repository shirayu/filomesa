"""Regression tests for projecting OpenAI SDK chunks to the closed event contract."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamChoice, StreamErrorEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_chunk_projection import (
    UnknownProviderChunkFields,
    _nested_model_type,
    project_provider_chunk,
)
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import build_api_payload
from tests.unit.stubs.openai import StubAsyncStream


class TestStreamingChunkProjection:
    """Adapter boundary behavior for upstream chunk fields."""

    def test_projection_preserves_none_for_optional_nested_model(self) -> None:
        unknown_fields = UnknownProviderChunkFields()

        projected = project_provider_chunk({"created": 1, "usage": None}, unknown_fields)

        assert projected == {"created": 1, "usage": None}

    def test_nested_model_type_resolves_through_nested_containers(self) -> None:
        """Exercise recursive annotation handling, which current event fields do not expose publicly."""
        assert _nested_model_type(list[list[StreamChoice]]) is StreamChoice

    @pytest.mark.asyncio
    async def test_stream_projects_known_fields_and_ignores_unknown_sdk_fields(
        self,
        mock_openai_client: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        # llama.cpp emits the provider-specific `timings` object on completion chunks.
        raw_chunk = {
            "id": "chunk-known",
            "object": "chat.completion.chunk",
            "created": 1_729_000_000,
            "model": "gpt-4o",
            "choices": [
                {
                    "index": 0,
                    "delta": {
                        "content": "answer",
                        "reasoning_details": [{"type": "text", "text": "reason", "provider_extra": "nested-json"}],
                        "unknown_delta": "delta-secret",
                        "kind": "error",
                        "pending_content": "internal-secret",
                        "upstream_id": "internal-id-secret",
                    },
                    "finish_reason": "stop",
                    "unknown_choice": "choice-secret",
                }
            ],
            "usage": {
                "prompt_tokens": 2,
                "completion_tokens": 1,
                "total_tokens": 3,
                "completion_tokens_details": {"reasoning_tokens": 1, "unknown_detail": "details-secret"},
                "unknown_usage": "usage-secret",
            },
            "timings": {"prompt_n": 4, "predicted_n": 1},
            "unknown_top": "top-secret",
        }
        chunk = ChatCompletionChunk.model_validate(raw_chunk)
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])
        handler = StreamingChatHandler(mock_openai_client)

        events = [event async for event in handler.stream_chat(request, build_api_payload(request))]
        provider_event = next(event for event in events if isinstance(event, ProviderChunkEvent))
        wire_events = [serialize_chat_stream_event(event) for event in events]

        assert provider_event.upstream_id == "chunk-known"
        assert provider_event.choices[0].delta.content == "answer"
        assert provider_event.choices[0].finish_reason == "stop"
        assert provider_event.usage is not None
        assert provider_event.usage.prompt_tokens == 2
        assert provider_event.usage.completion_tokens_details is not None
        assert provider_event.usage.completion_tokens_details.reasoning_tokens == 1
        assert provider_event.choices[0].delta.reasoning_details == [
            {"type": "text", "text": "reason", "provider_extra": "nested-json"}
        ]
        assert events[-1].kind.value == "done"
        assert wire_events[-1] == "data: [DONE]\n\n"
        assert not any("secret" in wire_event for wire_event in wire_events)
        assert not any("secret" in record.getMessage() for record in caplog.records)

        warnings = [
            record.getMessage() for record in caplog.records if "unknown provider chunk fields" in record.getMessage()
        ]
        assert warnings == [
            "Ignoring unknown provider chunk fields: choices[].delta.kind, "
            "choices[].delta.pending_content, choices[].delta.unknown_delta, "
            "choices[].delta.upstream_id, choices[].unknown_choice, timings, unknown_top, "
            "usage.completion_tokens_details.unknown_detail, usage.unknown_usage"
        ]

    @pytest.mark.asyncio
    async def test_unknown_field_log_is_unique_and_bounded_per_stream(
        self,
        mock_openai_client: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        raw_chunk = {
            "id": "chunk-known",
            "object": "chat.completion.chunk",
            "created": 1_729_000_000,
            "model": "gpt-4o",
            "choices": [{"index": 0, "delta": {"content": "answer"}, "finish_reason": "stop"}],
            **{f"unknown_{index:02d}": f"private-{index}" for index in range(25)},
        }
        chunk = ChatCompletionChunk.model_validate(raw_chunk)
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk, chunk])
        handler = StreamingChatHandler(mock_openai_client)

        _ = [event async for event in handler.stream_chat(request, build_api_payload(request))]

        warnings = [
            record.getMessage() for record in caplog.records if "unknown provider chunk fields" in record.getMessage()
        ]
        assert len(warnings) == 1
        paths = warnings[0].removeprefix("Ignoring unknown provider chunk fields: ").split(", ")
        assert len(paths) == 20
        assert len(set(paths)) == 20
        assert paths == [f"unknown_{index:02d}" for index in range(20)]
        assert not any("private-" in record.getMessage() for record in caplog.records)

    @pytest.mark.asyncio
    async def test_unknown_fields_do_not_hide_invalid_known_values(
        self,
        mock_openai_client: MagicMock,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        chunk = ChatCompletionChunk.model_validate(
            {
                "id": "chunk-known",
                "object": "chat.completion.chunk",
                "created": 1_729_000_000,
                "model": "gpt-4o",
                "choices": [{"index": 0, "delta": {"content": "answer"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": -1, "completion_tokens": 1, "total_tokens": 0},
                "unknown_top": "ignored",
            }
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])
        handler = StreamingChatHandler(mock_openai_client)

        events = [event async for event in handler.stream_chat(request, build_api_payload(request))]

        assert not any(isinstance(event, ProviderChunkEvent) for event in events)
        assert any(isinstance(event, StreamErrorEvent) for event in events)
