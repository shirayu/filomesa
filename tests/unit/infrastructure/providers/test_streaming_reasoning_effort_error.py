"""Streaming response-start rejection tests for reasoning effort."""

import json
from typing import Any
from unittest.mock import MagicMock

import httpx2
import pytest
from openai import BadRequestError

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import build_api_payload, decode_sse_json


@pytest.mark.asyncio
async def test_stream_start_reasoning_rejection_uses_validation_contract(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
) -> None:
    request = ChatStreamRequest(
        model="gpt-error",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="test")],
    )
    payload: dict[str, Any] = build_api_payload(request)
    payload["reasoning_effort"] = "max"
    response = httpx2.Response(
        400,
        request=httpx2.Request("POST", "https://example.com/v1/chat/completions"),
    )
    rejection = {
        "error": {
            "code": 400,
            "type": "invalid_request_error",
            "message": (
                'reasoning_effort "max" is not supported by the chat template, supported levels: low, medium, high'
            ),
        }
    }
    mock_openai_client.chat.completions.create.side_effect = BadRequestError(
        "provider fallback", response=response, body=rejection
    )

    chunks = [serialize_chat_stream_event(chunk) async for chunk in streaming_handler.stream_chat(request, payload)]

    error = decode_sse_json(chunks[0])["error"]
    assert error["error_code"] == "error.validation.fieldInvalid"
    assert error["type"] == "validation_error"
    assert (
        error["detail"] == 'Reasoning effort "max" is not supported by this model. Supported levels: low, medium, high.'
    )
    assert error["context"] is None
    assert "provider fallback" not in json.dumps(error)
    assert chunks[1] == "data: [DONE]\n\n"
